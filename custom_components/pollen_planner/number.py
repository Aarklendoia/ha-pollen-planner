"""The symptoms of the day, from 0 to 5. Unknown until they are noted."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import MAX_SYMPTOMS
from .coordinator import PollenConfigEntry
from .entity import PollenEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PollenConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([Symptoms(entry.runtime_data, "symptoms")])


class Symptoms(PollenEntity, NumberEntity):
    _attr_native_min_value = 0
    _attr_native_max_value = MAX_SYMPTOMS
    _attr_native_step = 1
    _attr_mode = NumberMode.SLIDER

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        # Also noted from the evening message: show it at once.
        self.async_on_remove(self.coordinator.journal.async_add_listener(self.async_write_ha_state))

    @property
    def available(self) -> bool:
        """They can be noted even when no source answers."""
        return True

    @property
    def native_value(self) -> int | None:
        return self.coordinator.journal.score(dt_util.now().date())

    async def async_set_native_value(self, value: float) -> None:
        today = dt_util.now().date()
        await self.coordinator.journal.async_note(
            today, int(value), self.coordinator.risk(), self.coordinator.day_pollens(today)
        )
