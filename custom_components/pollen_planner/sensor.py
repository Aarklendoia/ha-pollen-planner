"""Sensors: the pollen level of three days, when to air, and where it all comes from."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import PollenConfigEntry, PollenCoordinator
from .engine import Source, best_airing
from .entity import PollenEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PollenConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        [
            LevelSensor(coordinator, "level_today", 0),
            LevelSensor(coordinator, "level_tomorrow", 1),
            LevelSensor(coordinator, "level_day_after", 2),
            AiringSensor(coordinator, "airing"),
            SourceSensor(coordinator, "source"),
            LastReadSensor(coordinator, "last_read"),
        ]
    )


class LevelSensor(PollenEntity, SensorEntity):
    """From 1 (very low) to 6 (extremely high); unknown without data, never 0."""

    def __init__(self, coordinator: PollenCoordinator, key: str, ahead: int) -> None:
        super().__init__(coordinator, key)
        self._ahead = ahead
        if ahead == 0:
            self._attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self) -> int | None:
        risk = self.coordinator.risk(self._ahead)
        return risk.level if risk else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        risk = self.coordinator.risk(self._ahead)
        if risk is None:
            return {}
        attributes: dict[str, Any] = {"grains_m3": risk.grains, "source": risk.source.value}
        pollens = self.coordinator.pollens
        # With several pollens followed: the one that sets the level, and each one's level.
        if len(pollens) > 1:
            day = dt_util.now().date() + timedelta(days=self._ahead)
            attributes["pollen"] = risk.pollen.value
            for pollen in pollens:
                found = self.coordinator.data.by_pollen.get(pollen, {}).get(day)
                attributes[f"level_{pollen}"] = found.level if found else None
        return attributes


class AiringSensor(PollenEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    @property
    def native_value(self) -> datetime | None:
        return best_airing(self.coordinator.data.index, dt_util.now())


class SourceSensor(PollenEntity, SensorEntity):
    """The source of today's level."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_options = [source.value for source in Source]

    @property
    def native_value(self) -> str | None:
        risk = self.coordinator.risk()
        return risk.source.value if risk else None


class LastReadSensor(PollenEntity, SensorEntity):
    """When a source last gave data: it stops moving when all of them are down."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self) -> datetime | None:
        return max(self.coordinator.data.read.values(), default=None)
