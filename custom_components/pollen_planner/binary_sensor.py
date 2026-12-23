"""Is tomorrow at risk? For the automations."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CONF_THRESHOLD, DEFAULT_THRESHOLD
from .coordinator import PollenConfigEntry
from .entity import PollenEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PollenConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([RiskTomorrow(entry.runtime_data, "risk_tomorrow")])


class RiskTomorrow(PollenEntity, BinarySensorEntity):
    @property
    def is_on(self) -> bool | None:
        risk = self.coordinator.risk(1)
        if risk is None:
            return None
        options = self.coordinator.config_entry.options
        return risk.level >= options.get(CONF_THRESHOLD, DEFAULT_THRESHOLD)
