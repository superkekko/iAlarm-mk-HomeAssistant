"""Esclusione (bypass) delle zone. SPERIMENTALE: disabilitato di default."""

from __future__ import annotations

import logging

from homeassistant.components.switch import SwitchEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import slugify

from . import iAlarmMkDataUpdateCoordinator
from .binary_sensor import sensor_device_info
from .const import DOMAIN
from .events import tr

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        iAlarmMkBypassSwitch(coordinator, s)
        for sid, s in coordinator.sensors.items()
        if sid
    )


class iAlarmMkBypassSwitch(CoordinatorEntity[iAlarmMkDataUpdateCoordinator], SwitchEntity):
    """On = zona esclusa. Lo stato mostrato è quello reale letto dalla centrale."""

    _attr_icon = "mdi:shield-off-outline"
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator, sensor) -> None:
        super().__init__(coordinator)
        self._sensor = sensor
        self._attr_device_info = sensor_device_info(coordinator)
        suffix = "esclusa" if coordinator.language == "it" else "bypass"
        self._attr_name = f"{sensor['zone']['Name']} {suffix}"
        self._attr_unique_id = f"{sensor['id']}_bypass"
        self.entity_id = f"switch.ialarmmk_{slugify(sensor['zone']['Name'])}_{slugify(sensor['id'])}_bypass"

    @property
    def available(self) -> bool:
        return self.coordinator.ialarmmk.available

    @property
    def is_on(self) -> bool:
        return self.coordinator.ialarmmk.get_sensor_flags(self._sensor["id"])["bypassed"]

    async def _set(self, enabled: bool) -> None:
        await self.hass.async_add_executor_job(
            self.coordinator.ialarmmk.set_bypass, self._sensor["id"], enabled
        )
        await self.coordinator.async_request_refresh()

    async def async_turn_on(self, **kwargs) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs) -> None:
        await self._set(False)
