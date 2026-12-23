"""What is kept between restarts: the symptoms noted, and the alerts already sent.

It stays in Home Assistant's own storage (.storage), and is never sent anywhere.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import date, timedelta
from typing import Any

from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .engine import DayRisk, Pollen

STORAGE_VERSION = 1


def store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    return Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}", private=True)


class Journal:
    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self._store = store(hass, entry_id)
        # By ISO day: {"score", "level", "grains", "source"}.
        self.symptoms: dict[str, dict[str, Any]] = {}
        # By ISO day: the level last announced for it.
        self.announced: dict[str, int] = {}
        self._listeners: list[Callable[[], None]] = []

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> CALLBACK_TYPE:
        """Called after each change of the symptoms."""
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.symptoms = data.get("symptoms", {})
        self.announced = data.get("announced", {})

    async def _async_save(self) -> None:
        await self._store.async_save({"symptoms": self.symptoms, "announced": self.announced})

    def score(self, day: date) -> int | None:
        return self.symptoms.get(day.isoformat(), {}).get("score")

    async def async_note(
        self,
        day: date,
        score: int,
        risk: DayRisk | None,
        pollens: Mapping[Pollen, DayRisk] | None = None,
    ) -> None:
        """Note the symptoms beside the pollen of that day: the learning needs both.

        `risk` is the worst of the pollens followed; `pollens`, every pollen known that day,
        followed or not, to find out later which one matters.
        """
        self.symptoms[day.isoformat()] = {
            "score": score,
            "level": risk.level if risk else None,
            "grains": risk.grains if risk else None,
            "source": risk.source.value if risk else None,
            "pollen": risk.pollen.value if risk else None,
            "pollens": {pollen.value: found.level for pollen, found in (pollens or {}).items()},
        }
        await self._async_save()
        for listener in list(self._listeners):
            listener()

    async def async_announced(self, day: date, level: int) -> None:
        oldest = (day - timedelta(days=7)).isoformat()
        self.announced = {d: v for d, v in self.announced.items() if d >= oldest}
        self.announced[day.isoformat()] = level
        await self._async_save()
