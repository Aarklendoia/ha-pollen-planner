"""Pollen Planner: foresee the grass pollen, warn in time, and learn from the symptoms."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .announcer import Announcer
from .coordinator import PollenConfigEntry, PollenCoordinator
from .journal import Journal, store

PLATFORMS = [Platform.BINARY_SENSOR, Platform.NUMBER, Platform.SENSOR]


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
    return True


async def _async_reload(hass: HomeAssistant, entry: PollenConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: PollenConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: PollenConfigEntry) -> None:
    """Removing the entry removes its journal: nothing about anyone is left behind."""
    await store(hass, entry.entry_id).async_remove()
