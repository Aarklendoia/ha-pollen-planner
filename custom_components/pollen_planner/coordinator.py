"""Asks both sources, and keeps the last answer of the one that is down."""

from __future__ import annotations

from collections.abc import Awaitable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from . import api
from .const import CONF_INSEE, CONF_POLLENS, DEFAULT_POLLENS, DOMAIN
from .engine import DayRisk, Pollen, Source, combined_hours, days_from_hours, merge, worst
from .journal import Journal

_LOGGER = logging.getLogger(__name__)

# Both sources publish once or twice a day.
UPDATE_INTERVAL = timedelta(hours=3)
# Beyond this, the forecasts kept from a source that is down are not used any more.
MAX_AGE = timedelta(hours=36)


@dataclass
class PollenData:
    # As the sources gave them, for all six pollens.
    atmo: dict[Pollen, dict[date, DayRisk]] = field(default_factory=dict)
    hours: dict[Pollen, dict[datetime, float]] = field(default_factory=dict)
    # When each source last gave something.
    read: dict[Source, datetime] = field(default_factory=dict)
    # Each pollen by day, Atmo France first: the journal keeps them all.
    by_pollen: dict[Pollen, dict[date, DayRisk]] = field(default_factory=dict)
    # The worst of the pollens followed, by day; and by hour, in grains of grass.
    days: dict[date, DayRisk] = field(default_factory=dict)
    index: dict[datetime, float] = field(default_factory=dict)


type PollenConfigEntry = ConfigEntry[PollenCoordinator]


class PollenCoordinator(DataUpdateCoordinator[PollenData]):
    config_entry: PollenConfigEntry

    def __init__(self, hass: HomeAssistant, entry: PollenConfigEntry, journal: Journal) -> None:
        super().__init__(
            hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=UPDATE_INTERVAL
        )
        self.journal = journal
        self._session = async_get_clientsession(hass)
        self._failing: set[Source] = set()

    @callback
    def async_start(self) -> None:
        """At midnight, tomorrow becomes today without waiting for the next answer."""

        @callback
        def _new_day(_: datetime) -> None:
            self.async_update_listeners()

        self.config_entry.async_on_unload(
            async_track_time_change(self.hass, _new_day, hour=0, minute=0, second=0)
        )

    @property
    def pollens(self) -> list[Pollen]:
        """The pollens followed, in the order of Pollen."""
        chosen = self.config_entry.options.get(CONF_POLLENS, DEFAULT_POLLENS)
        return [pollen for pollen in Pollen if pollen.value in chosen] or [Pollen.GRASS]

    def day_pollens(self, day: date) -> dict[Pollen, DayRisk]:
        """Every pollen known on that day, followed or not."""
        return {
            pollen: risk
            for pollen, days in self.data.by_pollen.items()
            if (risk := days.get(day)) is not None
        }

    def risk(self, ahead: int = 0) -> DayRisk | None:
        """The pollen `ahead` days from today; None when it is not known."""
        return self.data.days.get(dt_util.now().date() + timedelta(days=ahead))

    async def _async_read[T](self, source: Source, call: Awaitable[T]) -> T | None:
        """The answer of a source; None when it is down, logged once an outage."""
        try:
            answer = await call
        except api.InvalidAuth:
            self.config_entry.async_start_reauth(self.hass)
            return None
        except api.ERRORS as err:
            if source not in self._failing:
                _LOGGER.warning("Cannot read the pollen from %s: %s", source, err or type(err))
            self._failing.add(source)
            return None
        if source in self._failing:
            _LOGGER.info("The pollen from %s is back", source)
        self._failing.discard(source)
        return answer

    async def _async_update_data(self) -> PollenData:
        settings, now = self.config_entry.data, dt_util.now()
        known = self.data or PollenData()
        atmo, hours, read = known.atmo, known.hours, dict(known.read)
        answers = []

        found_hours = await self._async_read(
            Source.OPEN_METEO,
            api.async_open_meteo(
                self._session,
                settings[CONF_LATITUDE],
                settings[CONF_LONGITUDE],
                dt_util.get_default_time_zone(),
            ),
        )
        answers.append(found_hours)
        if found_hours and any(found_hours.values()):
            hours, read[Source.OPEN_METEO] = found_hours, now

        if settings.get(CONF_USERNAME) and settings.get(CONF_INSEE):
            found_days = await self._async_read(
                Source.ATMO,
                api.async_atmo(
                    self._session,
                    settings[CONF_USERNAME],
                    settings[CONF_PASSWORD],
                    settings[CONF_INSEE],
                    now.date(),
                ),
            )
            answers.append(found_days)
            if found_days and any(found_days.values()):
                atmo, read[Source.ATMO] = found_days, now

        if not self._fresh(read, Source.OPEN_METEO, now):
            hours = {}
        if not self._fresh(read, Source.ATMO, now):
            atmo = {}
        by_pollen = {
            pollen: merge(atmo.get(pollen, {}), days_from_hours(hours.get(pollen, {}), pollen))
            for pollen in Pollen
        }
        days = worst(by_pollen, self.pollens)
        # An empty answer is not a failure: out of season, there may be nothing to say.
        if not days and all(answer is None for answer in answers):
            raise UpdateFailed("No pollen source answers")
        return PollenData(atmo, hours, read, by_pollen, days, combined_hours(hours, self.pollens))

    @staticmethod
    def _fresh(read: dict[Source, datetime], source: Source, now: datetime) -> bool:
        return source in read and now - read[source] <= MAX_AGE
