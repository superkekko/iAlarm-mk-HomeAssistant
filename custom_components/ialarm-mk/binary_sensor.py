"""Binary sensors (apertura e batteria) per le zone della centrale iAlarm-MK."""

from __future__ import annotations

import logging

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import EntityCategory
from homeassistant.helpers import device_registry
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import iAlarmMkDataUpdateCoordinator
from .const import DOMAIN
from .events import STATUS_ICONS, tr
from .utils import zone_attributes

_LOGGER = logging.getLogger(__name__)


def sensor_device_info(coordinator: iAlarmMkDataUpdateCoordinator) -> DeviceInfo:
    info = coordinator.ialarmmk.dev_info or {}
    return DeviceInfo(
        manufacturer="iAlarm-MK",
        model=str(info["type"]) if info.get("type") else None,
        sw_version=str(info["version"]) if info.get("version") else None,
        name=tr(coordinator.language, "devices_sensors"),
        connections={(device_registry.CONNECTION_NETWORK_MAC, coordinator.mac)},
    )


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]

    entities = []
    for sensor_id, sensor in coordinator.sensors.items():
        if len(sensor_id) == 0:
            continue
        entities.append(iAlarmMkBinarySensor(coordinator, sensor))
        entities.append(iAlarmMkBatterySensor(coordinator, sensor))

    async_add_entities(entities)

    # La pulizia delle entità orfane (sensori rimossi dalla centrale) viene fatta una
    # sola volta dalla piattaforma "sensor", che conosce tutti gli unique_id validi.


class _ZoneEntity(CoordinatorEntity[iAlarmMkDataUpdateCoordinator]):
    """Base comune per le entità legate a una zona."""

    def __init__(self, coordinator: iAlarmMkDataUpdateCoordinator, sensor) -> None:
        super().__init__(coordinator)
        self._sensor = sensor
        self._attr_device_info = sensor_device_info(coordinator)

    @property
    def flags(self) -> dict:
        return self.coordinator.ialarmmk.get_sensor_flags(self._sensor["id"])

    @property
    def available(self):
        return self.coordinator.ialarmmk.available


class iAlarmMkBinarySensor(_ZoneEntity, BinarySensorEntity):
    """Aperto / chiuso di una zona. Mantiene unique_id ed entity_id storici."""

    def __init__(self, coordinator: iAlarmMkDataUpdateCoordinator, sensor):
        super().__init__(coordinator, sensor)
        self._attr_name = f"{sensor['zone']['Name']}"
        self._attr_unique_id = f"{sensor['id']}"
        self._attr_device_class = sensor.get("class", "door")
        self.entity_id = f"binary_sensor.ialarmmk_{sensor['zone']['Name'].lower().replace(' ', '_')}_{sensor['id'].lower().replace(' ', '_')}"

    @property
    def is_on(self):
        return self.coordinator.ialarmmk.is_sensor_open(self._sensor["id"])

    @property
    def extra_state_attributes(self):
        flags = self.flags
        attrs = zone_attributes(self._sensor, flags, self.coordinator.language)
        # Retrocompatibilità con la versione precedente
        attrs["battery_warning"] = flags["low_battery"]
        attrs["battery_level"] = "low" if flags["low_battery"] else "normal"
        return attrs

    @property
    def icon(self):
        status = self.flags["status"]
        if status in ("alarm", "low_battery", "lost", "bypassed"):
            return STATUS_ICONS[status]
        return super().icon


class iAlarmMkBatterySensor(_ZoneEntity, BinarySensorEntity):
    """Batteria scarica del sensore (diagnostica)."""

    _attr_device_class = BinarySensorDeviceClass.BATTERY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: iAlarmMkDataUpdateCoordinator, sensor):
        super().__init__(coordinator, sensor)
        suffix = tr(coordinator.language, "battery_suffix")
        self._attr_name = f"{sensor['zone']['Name']} {suffix}"
        self._attr_unique_id = f"{sensor['id']}_battery"

    @property
    def is_on(self):
        return self.flags["low_battery"]
