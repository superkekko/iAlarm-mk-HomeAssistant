"""iAlarmMK utils."""
import logging

from . import libpyialarmmk as ipyialarmmk

from homeassistant import core
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import format_mac

from .events import tr, zone_notes

_LOGGER = logging.getLogger(__name__)


async def async_get_ialarmmk_mac(
    hass: core.HomeAssistant, ialarmmk: ipyialarmmk.iAlarmMkInterface
) -> str:
    """Retrieve iAlarm-MK MAC address."""
    _LOGGER.debug("Retrieving ialarm-MK mac address")

    mac = await hass.async_add_executor_job(ialarmmk.get_mac)

    return format_mac(mac)


def zone_attributes(sensor: dict, flags: dict, lang: str) -> dict:
    """Attributi comuni (stato decodificato) esposti per ogni zona."""
    attrs = {
        "status": flags["status"],
        "status_text": tr(lang, flags["status"]),
        "notes": zone_notes(flags, lang),
        "raw_state": flags["raw"],
        "in_use": flags["in_use"],
        "alarm": flags["alarm"],
        "open": flags["open"],
        "bypassed": flags["bypassed"],
        "low_battery": flags["low_battery"],
        "lost": flags["lost"],
        "zone_number": sensor.get("index", 0) + 1,
        "sensor_id": sensor.get("id"),
    }
    if sensor.get("zone_type"):
        attrs["zone_type"] = sensor["zone_type"]
    return attrs


async def async_cleanup_orphans(hass, entry, valid_unique_ids: set[str]) -> None:
    """Rimuove le entità di questa integrazione non più presenti sulla centrale."""
    registry = er.async_get(hass)
    for entity_entry in er.async_entries_for_config_entry(registry, entry.entry_id):
        if entity_entry.domain not in ("binary_sensor", "sensor"):
            continue
        if entity_entry.unique_id not in valid_unique_ids:
            _LOGGER.info("Removing iAlarm-MK entity no longer present: %s", entity_entry.entity_id)
            registry.async_remove(entity_entry.entity_id)


def probe_local_panel(host: str, ports: list[int], uid: str, pwd: str) -> dict:
    """Controllo in sola lettura di una centrale in rete locale (bloccante).

    Per ogni porta verifica se è raggiungibile; sulle porte aperte tenta UN accesso con le
    credenziali dell'integrazione e legge modello/firmware e stato. Non modifica nulla.
    """
    import socket

    from .libpyialarmmk.pyialarmmk import iAlarmMkClient

    results = []
    for port in ports:
        item: dict = {"port": port, "open": False}
        try:
            with socket.create_connection((host, port), timeout=2.0):
                item["open"] = True
        except OSError as err:
            item["error"] = f"{type(err).__name__}: {err}"
            results.append(item)
            continue

        client = iAlarmMkClient(host, port, uid, pwd)
        try:
            client.timeout = 5.0
            client.login()
            info = getattr(client, "client", None) or {}
            item["login"] = "ok"
            item["dev_type"] = info.get("DevType")
            item["dev_version"] = info.get("DevVersion")
            try:
                item["status"] = client.GetAlarmStatus().get("DevStatus")
            except Exception as err:  # noqa: BLE001
                item["status_error"] = f"{type(err).__name__}: {err}"
        except Exception as err:  # noqa: BLE001
            item["login"] = f"{type(err).__name__}: {err}"
        finally:
            try:
                client.logout()
            except Exception:  # noqa: BLE001
                pass
        results.append(item)
    return {"host": host, "results": results}
