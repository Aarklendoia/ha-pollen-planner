"""What the entities share."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import PollenCoordinator


class PollenEntity(CoordinatorEntity[PollenCoordinator]):
    _attr_has_entity_name = True
    _attr_attribution = "Atmo France/AASQA (ODbL) ; CAMS ENSEMBLE via Open-Meteo"

    def __init__(self, coordinator: PollenCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            entry_type=DeviceEntryType.SERVICE,
        )
