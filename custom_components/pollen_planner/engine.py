"""The rules: read both sources, merge them, find when to air, decide when to alert.

Nothing here imports Home Assistant: it is tested, and used by scripts/probe.py, alone.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta, tzinfo
from enum import StrEnum
from typing import Any

MIN_LEVEL, MAX_LEVEL = 1, 6

# Grains/m³ (daily mean) from which each level starts, for Open-Meteo, which gives no level.
# PROVISIONAL. Only 50 for level 4 comes from Atmo France's method note; the others are
# estimates, to be replaced with its full table (figure 5 of the note is an image).
GRASS_THRESHOLDS = ((200.0, 6), (100.0, 5), (50.0, 4), (10.0, 3), (3.0, 2), (0.0, 1))

# Fewer known hours than this, and a day's mean would say little.
MIN_HOURS = 18

# Hours at which airing may start.
AIRING_FROM, AIRING_LAST = 7, 21


class Source(StrEnum):
    ATMO = "atmo_france"
    OPEN_METEO = "open_meteo"


@dataclass(frozen=True)
class DayRisk:
    """The grass pollen of a day. A day without data has no DayRisk at all."""

    level: int
    grains: float | None
    source: Source


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        return None
    return float(value)


def level_from_grains(grains: float) -> int:
    return next(level for start, level in GRASS_THRESHOLDS if grains >= start)


def parse_atmo(payload: Any) -> dict[date, DayRisk]:
    """The days of an Atmo Data answer. Its level 0 means "unavailable": left out."""
    features = payload.get("features") if isinstance(payload, dict) else None
    if not isinstance(features, list):
        raise ValueError("Atmo France: no list of features in the answer")
    found: dict[date, tuple[str, DayRisk]] = {}
    for feature in features:
        properties = feature.get("properties") if isinstance(feature, dict) else None
        if not isinstance(properties, dict):
            continue
        try:
            day = date.fromisoformat(str(properties["date_ech"])[:10])
            level = int(properties["code_gram"])
        except (KeyError, TypeError, ValueError):
            continue
        if not MIN_LEVEL <= level <= MAX_LEVEL:
            continue
        # A day can be published several times: the last publication wins.
        published = str(properties.get("date_dif") or "")
        if day not in found or published >= found[day][0]:
            risk = DayRisk(level, _number(properties.get("conc_gram")), Source.ATMO)
            found[day] = (published, risk)
    return {day: risk for day, (_, risk) in found.items()}


def parse_open_meteo(payload: Any, tz: tzinfo) -> dict[datetime, float]:
    """The known hours of an Open-Meteo answer asked with `timeformat=unixtime`."""
    hourly = payload.get("hourly") if isinstance(payload, dict) else None
    if not isinstance(hourly, dict):
        raise ValueError("Open-Meteo: no hourly values in the answer")
    times, values = hourly.get("time"), hourly.get("grass_pollen")
    if not isinstance(times, list) or not isinstance(values, list):
        raise ValueError("Open-Meteo: no grass pollen in the answer")
    return {
        datetime.fromtimestamp(time, tz): grains
        for time, value in zip(times, values, strict=False)
        if (grains := _number(value)) is not None
    }


def days_from_hours(hours: Mapping[datetime, float]) -> dict[date, DayRisk]:
    by_day: dict[date, list[float]] = {}
    for hour, grains in hours.items():
        by_day.setdefault(hour.date(), []).append(grains)
    return {
        day: DayRisk(level_from_grains(mean), round(mean, 1), Source.OPEN_METEO)
        for day, values in by_day.items()
        if len(values) >= MIN_HOURS
        for mean in [sum(values) / len(values)]
    }


def merge(atmo: Mapping[date, DayRisk], fallback: Mapping[date, DayRisk]) -> dict[date, DayRisk]:
    """Atmo France is the reference; Open-Meteo fills the days it does not give."""
    return {**fallback, **atmo}


def best_airing(hours: Mapping[datetime, float], now: datetime) -> datetime | None:
    """The hour with the least pollen in the next 24 hours, by day; the earliest if equal."""
    candidates = [
        (grains, hour)
        for hour, grains in hours.items()
        if now <= hour < now + timedelta(hours=24) and AIRING_FROM <= hour.hour <= AIRING_LAST
    ]
    return min(candidates)[1] if candidates else None


def should_alert(risk: DayRisk | None, threshold: int, announced: int | None) -> bool:
    """Alert from the threshold on, then again only if the day gets worse."""
    return risk is not None and risk.level >= threshold and risk.level > (announced or 0)
