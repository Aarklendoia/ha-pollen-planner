"""Pollen Planner: foresee the grass pollen, warn in time, and learn from the symptoms."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from . import websocket
from .announcer import Announcer
from .const import DOMAIN
from .coordinator import PollenConfigEntry, PollenCoordinator
from .journal import Journal, store

PLATFORMS = [Platform.BINARY_SENSOR, Platform.NUMBER, Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    websocket.async_register(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: PollenConfigEntry) -> bool:
    journal = Journal(hass, entry.entry_id)
    await journal.async_load()
    coordinator = PollenCoordinator(hass, entry, journal)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    coordinator.async_start()
    Announcer(hass, entry).async_start()
    entry.async_on_unload(entry.add_update_listener(_async_reload))

    @callback
    def _changed() -> None:
        websocket.async_changed(hass, entry.entry_id)

    entry.async_on_unload(coordinator.async_add_listener(_changed))
    entry.async_on_unload(journal.async_add_listener(_changed))
    # A card that followed the entry through a reload sees the new one.
    _changed()
    return True


async def _async_reload(hass: HomeAssistant, entry: PollenConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: PollenConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: PollenConfigEntry) -> None:
    """Removing the entry removes its journal: nothing about anyone is left behind."""
    await store(hass, entry.entry_id).async_remove()
