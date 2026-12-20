"""Sensori di stato per iAlarm-MK: riepilogo zone, stato per zona, ultimo evento, diagnostica."""

from __future__ import annotations

from datetime import datetime, timezone
import logging

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import EntityCategory
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import iAlarmMkDataUpdateCoordinator
from .binary_sensor import sensor_device_info
from .const import DOMAIN
from .events import summarize_zones, tr
from .utils import async_cleanup_orphans, zone_attributes

_LOGGER = logging.getLogger(__name__)

DIAG_OPTIONS = ["ok", "degraded", "down"]


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator: iAlarmMkDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]

    entities: list[SensorEntity] = [
        iAlarmMkSummarySensor(coordinator),
        iAlarmMkLastEventSensor(coordinator),
        iAlarmMkDiagnosticSensor(coordinator),
        iAlarmMkEventLogSensor(coordinator),
        iAlarmMkSensorHealthSensor(coordinator),
    ]
    async_add_entities(entities)

    # Pulizia delle entità non più presenti sulla centrale. Si fa solo se l'elenco sensori
    # è stato letto correttamente (o se il controllo sensori è disattivato), per non
    # cancellare le entità a causa di un errore di rete temporaneo.
    if coordinator.ialarmmk.sensors_loaded or not coordinator.sensors_enabled:
        valid = {e.unique_id for e in entities}
        # Le entità "<zona> stato" della prima 1.1.0 non esistono più: vengono rimosse.
        for sensor_id in coordinator.sensors:
            valid.add(sensor_id)  # binary_sensor apertura (unique_id storico)
            valid.add(f"{sensor_id}_battery")
        await async_cleanup_orphans(hass, entry, valid)


def _zones(coordinator: iAlarmMkDataUpdateCoordinator) -> list[dict]:
    """Lista zone con stato decodificato."""
    zones = []
    for sensor_id, sensor in coordinator.sensors.items():
        zones.append(
            {
                "name": sensor["zone"]["Name"],
                "sensor": sensor,
                "flags": coordinator.ialarmmk.get_sensor_flags(sensor_id),
            }
        )
    return zones


class _BaseEntity(CoordinatorEntity[iAlarmMkDataUpdateCoordinator], SensorEntity):
    def __init__(self, coordinator: iAlarmMkDataUpdateCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_device_info = sensor_device_info(coordinator)


class iAlarmMkSummarySensor(_BaseEntity):
    """Colpo d'occhio su tutti i sensori: stato testuale + elenco completo negli attributi."""

    _attr_icon = "mdi:shield-home"

    def __init__(self, coordinator: iAlarmMkDataUpdateCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_name = tr(coordinator.language, "summary_name")
        self._attr_unique_id = f"{coordinator.mac}_sensors_summary"
        self.entity_id = "sensor.ialarmmk_sensors_summary"

    def _summary(self) -> dict:
        return summarize_zones(_zones(self.coordinator), self.coordinator.language)

    @property
    def native_value(self) -> str:
        if not self.coordinator.sensors_enabled:
            return tr(self.coordinator.language, "sensors_disabled")
        return self._summary()["state"]

    @property
    def icon(self) -> str:
        if not self.coordinator.sensors_enabled:
            return "mdi:shield-off-outline"
        counts = self._summary()["counts"]
        if counts["alarm"]:
            return "mdi:shield-alert"
        if counts["open"]:
            return "mdi:shield-half-full"
        if counts["lost"] or counts["low_battery"]:
            return "mdi:shield-alert-outline"
        return "mdi:shield-check"

    @property
    def extra_state_attributes(self) -> dict:
        if not self.coordinator.sensors_enabled:
            return {}
        summary = self._summary()
        zones = _zones(self.coordinator)
        return {
            **{f"{k}_count": v for k, v in summary["counts"].items()},
            "open_zones": summary["names"]["open"],
            "alarm_zones": summary["names"]["alarm"],
            "lost_zones": summary["names"]["lost"],
            "bypassed_zones": summary["names"]["bypassed"],
            "low_battery_zones": summary["names"]["low_battery"],
            # Tabella markdown pronta per una card "Markdown" di Lovelace
            "markdown": summary["markdown"],
            "sensors": [
                zone_attributes(z["sensor"], z["flags"], self.coordinator.language)
                | {"name": z["name"]}
                for z in zones
            ],
        }


class iAlarmMkLastEventSensor(_BaseEntity):
    """Ultimo messaggio ricevuto dalla centrale, decodificato."""

    _attr_icon = "mdi:message-text-outline"

    def __init__(self, coordinator: iAlarmMkDataUpdateCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_name = tr(coordinator.language, "last_event_name")
        self._attr_unique_id = f"{coordinator.mac}_last_event"
        self.entity_id = "sensor.ialarmmk_last_event"

    @property
    def native_value(self) -> str:
        event = self.coordinator.last_event
        if not event:
            return tr(self.coordinator.language, "no_events")
        zone = event.get("zone_name")
        text = event["description"]
        return f"{text} - {zone}" if zone else text

    @property
    def extra_state_attributes(self) -> dict:
        event = self.coordinator.last_event
        if not event:
            return {}
        return {
            **event,
            "history": [
                {
                    k: e.get(k)
                    for k in ("time", "cid", "category", "description", "zone_name")
                    if e.get(k) is not None
                }
                for e in self.coordinator.events
            ],
        }


class iAlarmMkDiagnosticSensor(_BaseEntity):
    """Diagnostica collegamento con la centrale (cloud push + polling sensori)."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = DIAG_OPTIONS
    _attr_translation_key = "diagnostics"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: iAlarmMkDataUpdateCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_name = tr(coordinator.language, "diag_name")
        self._attr_unique_id = f"{coordinator.mac}_diagnostics"
        self.entity_id = "sensor.ialarmmk_diagnostics"

    @property
    def native_value(self) -> str:
        api = self.coordinator.ialarmmk
        if not api.available:
            return "down"
        if not api.push_connected:
            return "degraded"
        return "ok"

    @property
    def icon(self) -> str:
        return {
            "ok": "mdi:lan-check",
            "degraded": "mdi:lan-pending",
            "down": "mdi:lan-disconnect",
        }[self.native_value]

    @staticmethod
    def _iso(ts: float | None) -> str | None:
        if ts is None:
            return None
        return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()

    @property
    def extra_state_attributes(self) -> dict:
        api = self.coordinator.ialarmmk
        return {
            "push_connected": api.push_connected,
            "last_push": self._iso(api.last_push),
            "last_poll": self._iso(api.last_poll),
            "consecutive_failures": api.consecutive_failures,
            "last_error": api.last_error,
            "sensors_monitoring": self.coordinator.sensors_enabled,
            "sensors_count": len(self.coordinator.sensors),
            "mac": self.coordinator.mac,
            "panel_version": api.dev_info.get("version"),
            "panel_type": api.dev_info.get("type"),
            "panel_config": api.sys_config,
        }


class iAlarmMkEventLogSensor(_BaseEntity):
    """Registro eventi memorizzato nella centrale (stesso elenco dell'app)."""

    _attr_icon = "mdi:format-list-bulleted"

    def __init__(self, coordinator: iAlarmMkDataUpdateCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_name = "Registro centrale" if coordinator.language == "it" else "Panel event log"
        self._attr_unique_id = f"{coordinator.mac}_event_log"
        self.entity_id = "sensor.ialarmmk_event_log"

    @property
    def native_value(self) -> str:
        entries = self.coordinator.log_entries
        if not entries:
            return tr(self.coordinator.language, "no_events")
        e = entries[0]
        who = e.get("zone_name") or (f"utente {e['user']}" if e.get("user") is not None else "")
        text = e["description"] + (f" - {who}" if who else "")
        return text[:250]

    @property
    def extra_state_attributes(self) -> dict:
        entries = self.coordinator.log_entries
        return {
            "count": len(entries),
            "last_time": entries[0].get("time") if entries else None,
            "debug": self.coordinator.ialarmmk.log_debug,
            "entries": [
                {k: v for k, v in e.items() if k != "raw"} for e in entries[:30]
            ],
        }


class iAlarmMkSensorHealthSensor(_BaseEntity):
    """Sensori con problemi (perdita comunicazione ripetuta, batteria scarica)."""

    _attr_icon = "mdi:heart-pulse"

    def __init__(self, coordinator: iAlarmMkDataUpdateCoordinator) -> None:
        super().__init__(coordinator)
        it = coordinator.language == "it"
        self._attr_name = "Sensori con problemi" if it else "Sensors with problems"
        self._attr_unique_id = f"{coordinator.mac}_sensor_health"
        self.entity_id = "sensor.ialarmmk_sensor_health"

    @property
    def native_value(self) -> int:
        return len(self.coordinator.sensor_health)

    @property
    def extra_state_attributes(self) -> dict:
        health = self.coordinator.sensor_health
        it = self.coordinator.language == "it"
        lines = []
        for h in health:
            parts = []
            if h["active_loss"]:
                parts.append(
                    f"{h['consecutive_loss_days']} giorni senza comunicazione" if it
                    else f"{h['consecutive_loss_days']} days without communication"
                )
            if h["battery_low"]:
                parts.append("batteria scarica" if it else "low battery")
            lines.append(f"{h['name']}: " + ", ".join(parts))
        return {"summary": "; ".join(lines), "sensors": health}
