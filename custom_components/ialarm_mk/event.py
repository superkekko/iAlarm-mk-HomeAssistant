"""Entità evento: ogni messaggio ricevuto dalla centrale (visibile in elenco e cronologia)."""

from __future__ import annotations

from homeassistant.components.event import EventEntity
from homeassistant.core import callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from . import iAlarmMkDataUpdateCoordinator
from .binary_sensor import sensor_device_info
from .const import DOMAIN, SIGNAL_PANEL_EVENT
from .events import CATEGORIES, _plain


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([iAlarmMkPanelEvent(coordinator)])


class iAlarmMkPanelEvent(EventEntity):
    """Un evento per ogni messaggio della centrale; il tipo è la categoria (alarm, tamper, arm, …)."""

    _attr_should_poll = False
    _attr_event_types = CATEGORIES
    _attr_icon = "mdi:message-flash-outline"

    def __init__(self, coordinator: iAlarmMkDataUpdateCoordinator) -> None:
        self.coordinator = coordinator
        self._attr_name = "Eventi centrale" if coordinator.language == "it" else "Panel events"
        self._attr_unique_id = f"{coordinator.mac}_panel_events"
        self._attr_device_info = sensor_device_info(coordinator)
        self.entity_id = "event.ialarmmk_panel_events"

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, SIGNAL_PANEL_EVENT.format(self.coordinator.mac), self._handle_event
            )
        )

    @callback
    def _handle_event(self, event: dict) -> None:
        category = event.get("category")
        if category not in CATEGORIES:
            category = "other"
        attrs = _plain({k: v for k, v in event.items() if k != "category"})
        self._trigger_event(category, attrs)
        self.async_write_ha_state()
