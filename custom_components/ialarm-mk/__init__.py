"""iAlarm-MK integration."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from collections import deque
from datetime import timedelta
from functools import partial

from . import libpyialarmmk as ipyialarmmk


from homeassistant.components.alarm_control_panel import SCAN_INTERVAL
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_USERNAME,
    Platform,
)
import voluptuous as vol

from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.helpers import config_validation as cv
from homeassistant.exceptions import ConfigEntryNotReady, HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .const import (
    DOMAIN,
    ATTR_SENSOR_INSTALL_ENABLED,
    EVENT_IALARM,
    SERVICE_DOMAIN,
    ISSUE_MIN_LOSS_DAYS,
    ICON_URL,
    EVENT_HISTORY_SIZE,
)
from .events import analyze_log, lang_of, normalize_log_entry
from .utils import async_get_ialarmmk_mac, probe_local_panel

PLATFORMS = [
    Platform.ALARM_CONTROL_PANEL,
    Platform.BINARY_SENSOR,
    Platform.SENSOR,
    Platform.SWITCH,
]
_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up iAlarm-MK config."""
    host = None  # entry.data[CONF_HOST]
    port = None  # entry.data[CONF_PORT]
    username = entry.data[CONF_USERNAME]
    password = entry.data[CONF_PASSWORD]

    await _async_register_static_icon(hass)

    sensors_enabled = entry.options.get(
        ATTR_SENSOR_INSTALL_ENABLED, entry.data.get(ATTR_SENSOR_INSTALL_ENABLED, False)
    )

    # Il costruttore apre connessioni di rete (stato + sensori): va fatto in un executor,
    # non nell'event loop di Home Assistant.
    ialarmmk = await hass.async_add_executor_job(
        partial(
            ipyialarmmk.iAlarmMkInterface,
            username,
            password,
            host,
            port,
            sensors_enabled,
            hass,
            _LOGGER,
        )
    )
    ialarmmk.set_language(lang_of(hass.config.language))

    try:
        async with asyncio.timeout(10):
            ialarmmk_mac = await async_get_ialarmmk_mac(hass, ialarmmk)
    except (asyncio.TimeoutError, ConnectionError) as ex:
        raise ConfigEntryNotReady from ex

    if sensors_enabled and not ialarmmk.sensors_loaded:
        # Elenco sensori non letto: riprova più tardi invece di partire senza sensori
        # (e rischiare di rimuovere le entità esistenti).
        raise ConfigEntryNotReady("Unable to read the sensors list from the alarm panel")

    coordinator = iAlarmMkDataUpdateCoordinator(
        hass, ialarmmk, ialarmmk_mac, sensors_enabled
    )
    coordinator.initialize_sensors()

    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    async def _handle_get_log(call: ServiceCall) -> dict:
        """Restituisce il registro eventi della centrale, decodificato."""
        try:
            entries = await coordinator.async_refresh_log()
        except Exception as err:  # noqa: BLE001
            _LOGGER.exception("iAlarm-MK get_log failed")
            debug = coordinator.ialarmmk.log_debug
            raise HomeAssistantError(
                f"get_log: {type(err).__name__}: {err} (fase: {debug.get('stage')}, "
                f"pagine lette: {debug.get('pages')})"
            ) from err
        return {
            "count": len(entries),
            "debug": coordinator.ialarmmk.log_debug,
            "entries": entries,
        }

    # Il dominio "ialarm-mk" contiene un trattino e non è valido come dominio di azione
    # (<domain>.<name>): l'azione viene quindi registrata come "ialarm_mk.get_log".
    if not hass.services.has_service(SERVICE_DOMAIN, "get_log"):
        hass.services.async_register(
            SERVICE_DOMAIN,
            "get_log",
            _handle_get_log,
            supports_response=SupportsResponse.ONLY,
        )

    async def _handle_local_probe(call: ServiceCall) -> dict:
        """Controlla se la centrale risponde in rete locale (sola lettura)."""
        host = call.data["host"]
        ports = call.data.get("ports") or [8000, 18034, 80, 6668]
        try:
            async with asyncio.timeout(60):
                return await hass.async_add_executor_job(
                    probe_local_panel,
                    host,
                    list(ports),
                    call.data.get("username") or username,
                    call.data.get("password") or password,
                )
        except Exception as err:  # noqa: BLE001
            raise HomeAssistantError(f"local_probe: {type(err).__name__}: {err}") from err

    if not hass.services.has_service(SERVICE_DOMAIN, "local_probe"):
        hass.services.async_register(
            SERVICE_DOMAIN,
            "local_probe",
            _handle_local_probe,
            schema=vol.Schema(
                {
                    vol.Required("host"): cv.string,
                    vol.Optional("ports"): [cv.port],
                    vol.Optional("username"): cv.string,
                    vol.Optional("password"): cv.string,
                }
            ),
            supports_response=SupportsResponse.ONLY,
        )

    entry.async_create_background_task(
        hass, _initial_log(coordinator), "ialarm-mk initial log"
    )

    return True


async def _initial_log(coordinator) -> None:
    """Prima lettura del registro, in background (non blocca l'avvio)."""
    try:
        await coordinator.async_refresh_log()
    except Exception:  # noqa: BLE001
        pass


async def _async_register_static_icon(hass: HomeAssistant) -> None:
    """Rende disponibile il logo come immagine delle entità (una sola volta)."""
    if hass.data.setdefault(DOMAIN, {}).get("_static_registered"):
        return
    try:
        from homeassistant.components.http import StaticPathConfig

        await hass.http.async_register_static_paths(
            [
                StaticPathConfig(
                    ICON_URL, str(Path(__file__).parent / "brand" / "icon@2x.png"), True
                )
            ]
        )
        hass.data[DOMAIN]["_static_registered"] = True
    except Exception:  # noqa: BLE001
        _LOGGER.debug("iAlarm-MK unable to register static icon", exc_info=True)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload iAlarm-MK config."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        coordinator: iAlarmMkDataUpdateCoordinator = hass.data[DOMAIN].pop(
            entry.entry_id, None
        )
        if coordinator:
            await coordinator.shutdown()
            coordinator.sensors.clear()  # cleanup custom data
    return unload_ok


class iAlarmMkDataUpdateCoordinator(DataUpdateCoordinator):
    """Class to manage fetching iAlarm-MK data."""

    def __init__(
        self,
        hass: HomeAssistant,
        ialarmmk: ipyialarmmk.iAlarmMkInterface,
        mac: str,
        sensors_enabled: bool = False,
    ) -> None:
        """Initialize global a iAlarm-MK data updater."""
        self.ialarmmk: ipyialarmmk.iAlarmMkInterface = ialarmmk
        self.state: int = ialarmmk.get_status()
        self.host: str = ialarmmk.host
        self.mac: str = mac
        self.hass = hass
        self.sensors = {}
        self.sensors_enabled = sensors_enabled
        self.language: str = lang_of(hass.config.language)
        self.events: deque = deque(maxlen=EVENT_HISTORY_SIZE)
        self.last_event: dict | None = None
        self.log_entries: list[dict] = []
        self._log_refresh_scheduled = False
        self._issue_ids: set[str] = set()

        self.ialarmmk.set_callback(self.callback)
        self.ialarmmk.set_polling_callback(self.polling_callback)
        self.ialarmmk.set_event_callback(self.event_callback)

        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=5),
        )

        self._subscribe_task = asyncio.create_task(self.ialarmmk.subscribe())
        # self._polling_task = asyncio.create_task(self.ialarmmk.polling())

    def callback(self, status):
        _LOGGER.debug("iAlarm-MK status: %s", status)
        self.state = status
        self.async_set_updated_data(status)
        if self.sensors_enabled:
            # Cambio stato/evento appena arrivato: rileggi subito lo stato dei sensori
            self.hass.async_create_task(self.async_request_refresh())

    def event_callback(self, event: dict) -> None:
        """Registra un evento push decodificato e lo pubblica sul bus eventi di HA."""
        event = {**event, "time": dt_util.now().isoformat()}
        zone_name = self._zone_name_for_event(event)
        if zone_name:
            event["zone_name"] = zone_name
        self.last_event = event
        self.events.appendleft(event)
        self._schedule_log_refresh()
        _LOGGER.debug("iAlarm-MK event: %s", event)
        self.hass.bus.async_fire(EVENT_IALARM, {**event, "mac": self.mac})

    def _schedule_log_refresh(self) -> None:
        """Rilegge il registro della centrale poco dopo un nuovo evento (senza sovrapposizioni)."""
        if self._log_refresh_scheduled:
            return
        self._log_refresh_scheduled = True

        async def _later() -> None:
            try:
                await asyncio.sleep(5)
                await self.async_refresh_log()
            finally:
                self._log_refresh_scheduled = False

        self.hass.async_create_background_task(_later(), "ialarm-mk log refresh")

    async def async_refresh_log(self) -> list[dict]:
        """Legge e normalizza il registro eventi della centrale."""
        try:
            async with asyncio.timeout(90):
                raw = await self.hass.async_add_executor_job(self.ialarmmk.get_log)
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("iAlarm-MK unable to read log: %r", err, exc_info=True)
            self.ialarmmk.last_error = f"log: {type(err).__name__}: {err}"
            raise
        zone_names = {
            s["index"] + 1: s["zone"].get("Name") for s in self.sensors.values()
        }
        entries = [normalize_log_entry(e, self.language, zone_names) for e in (raw or [])]
        # ordine: più recente per primo (se le date sono presenti)
        if entries and all("time" in e for e in entries):
            entries.sort(key=lambda e: str(e["time"]), reverse=True)
        self.log_entries = entries
        self._sync_issues()
        self.async_update_listeners()
        return entries

    @property
    def sensor_health(self) -> list[dict]:
        """Salute sensori (perdita comunicazione / batteria) dedotta dal registro e dallo stato live."""
        health = analyze_log(self.log_entries, dt_util.now().replace(tzinfo=None))
        by_zone = {h["zone"]: h for h in health}
        for sensor in self.sensors.values():
            zone = sensor["index"] + 1
            flags = self.ialarmmk.get_sensor_flags(sensor["id"])
            item = by_zone.get(zone)
            if item is None:
                item = {
                    "zone": zone,
                    "name": sensor["zone"].get("Name") or f"Zona {zone}",
                    "active_loss": False,
                    "consecutive_loss_days": 0,
                    "last_loss": None,
                    "last_restore": None,
                    "battery_low_reported": False,
                    "last_battery_low": None,
                }
                by_zone[zone] = item
                health.append(item)
            item["name"] = sensor["zone"].get("Name") or item["name"]
            item["battery_low_now"] = flags["low_battery"]
            item["lost_now"] = flags["lost"]
        for h in health:
            # Con il controllo sensori attivo vale lo stato reale; altrimenti il registro
            h["battery_low"] = h.get("battery_low_now", h["battery_low_reported"])
        return [
            h
            for h in health
            if h["active_loss"] or h["battery_low"] or h.get("lost_now")
        ]

    def _sync_issues(self) -> None:
        """Apre/chiude le segnalazioni in Impostazioni > Riparazioni."""
        wanted: dict[str, tuple[str, dict]] = {}
        for h in self.sensor_health:
            base = {"name": str(h["name"]), "zone": str(h["zone"])}
            if h["active_loss"] and h["consecutive_loss_days"] >= ISSUE_MIN_LOSS_DAYS:
                wanted[f"sensor_lost_{h['zone']}"] = (
                    "sensor_lost",
                    {**base, "days": str(h["consecutive_loss_days"]), "last": str(h["last_loss"])},
                )
            if h["battery_low"]:
                wanted[f"sensor_low_battery_{h['zone']}"] = ("sensor_low_battery", base)
        for issue_id, (key, placeholders) in wanted.items():
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                issue_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=key,
                translation_placeholders=placeholders,
            )
        for stale in self._issue_ids - set(wanted):
            ir.async_delete_issue(self.hass, DOMAIN, stale)
        self._issue_ids = set(wanted)

    def _zone_name_for_event(self, event: dict) -> str | None:
        """Prova a ricavare il nome zona dal numero zona del messaggio (se presente)."""
        zone = event.get("raw_zone") if event.get("raw_zone") is not None else event.get("raw_area")
        try:
            index = int(zone) - 1
        except (TypeError, ValueError):
            name = event.get("raw_name")
            return name if isinstance(name, str) and not name.lower().startswith("user") else None
        for sensor in self.sensors.values():
            if sensor.get("index") == index:
                return sensor["zone"].get("Name")
        return None

    def polling_callback(self):
        self.async_set_updated_data(self.state)

    def _update_data(self) -> None:
        """Fetch data from iAlarm-MK via sync functions."""
        # status: int = self.ialarmmk.get_status()
        # for sensor_id in self.sensors:
        #    self.sensors[sensor_id]["state"] = self.ialarmmk.get_sensor_status(sensor_id)
        # self.state = status

    def initialize_sensors(self):
        """Query the alarm for sensors and initialize them."""
        self.sensors = (
            self.ialarmmk.get_sensors()
        )  # returns list of dicts with id and zone

    async def _async_update_data(self) -> None:
        """Fetch data from iAlarm-MK."""
        await self.ialarmmk.polling_once()
        self._sync_issues()
        # try:
        #    async with timeout(10):
        #        await self.hass.async_add_executor_job(self._update_data)
        # except ConnectionError as error:
        #    raise UpdateFailed(error) from error

    async def shutdown(self):
        """Cleanly stop background tasks when integration unloads."""
        self.ialarmmk.query_sensor = False
        for issue_id in self._issue_ids:
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)
        self._issue_ids = set()

        if self._subscribe_task:
            self._subscribe_task.cancel()
            try:
                await self._subscribe_task
            except asyncio.CancelledError:
                pass

        # Optionally tell your library to disconnect
        if hasattr(self.ialarmmk, "disconnect"):
            await self.hass.async_add_executor_job(self.ialarmmk.disconnect)
