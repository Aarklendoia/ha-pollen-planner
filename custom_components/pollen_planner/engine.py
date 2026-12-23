"""The rules: read both sources, merge them, find when to air, decide when to alert.

Nothing here imports Home Assistant: it is tested, and used by scripts/probe.py, alone.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta, tzinfo
from enum import StrEnum
from typing import Any

MIN_LEVEL, MAX_LEVEL = 1, 6


class Pollen(StrEnum):
    """The six pollens of Atmo France's index, which Open-Meteo (CAMS) also forecasts."""

    GRASS = "grass"
    BIRCH = "birch"
    ALDER = "alder"
    OLIVE = "olive"
    RAGWEED = "ragweed"
    MUGWORT = "mugwort"


# Atmo Data's suffix of each pollen: code_gram, conc_gram…
ATMO_KEYS = {
    Pollen.GRASS: "gram",
    Pollen.BIRCH: "boul",
    Pollen.ALDER: "aul",
    Pollen.OLIVE: "oliv",
    Pollen.RAGWEED: "ambr",
    Pollen.MUGWORT: "arm",
}

# Grains/m³ (daily mean) from which each level starts, for Open-Meteo, which gives no level.
# PROVISIONAL. Only 50 for grass at level 4 comes from Atmo France's method note; the
# others are estimates, to be replaced with its full table (figure 5 of the note is an
# image). Tree pollens come in far larger numbers than ragweed or mugwort.
THRESHOLDS: dict[Pollen, tuple[tuple[float, int], ...]] = {
    Pollen.GRASS: ((200.0, 6), (100.0, 5), (50.0, 4), (10.0, 3), (3.0, 2), (0.0, 1)),
    Pollen.BIRCH: ((400.0, 6), (200.0, 5), (100.0, 4), (30.0, 3), (5.0, 2), (0.0, 1)),
    Pollen.ALDER: ((400.0, 6), (200.0, 5), (100.0, 4), (30.0, 3), (5.0, 2), (0.0, 1)),
    Pollen.OLIVE: ((400.0, 6), (200.0, 5), (100.0, 4), (30.0, 3), (5.0, 2), (0.0, 1)),
    Pollen.RAGWEED: ((40.0, 6), (20.0, 5), (10.0, 4), (5.0, 3), (1.0, 2), (0.0, 1)),
    Pollen.MUGWORT: ((40.0, 6), (20.0, 5), (10.0, 4), (5.0, 3), (1.0, 2), (0.0, 1)),
}
GRASS_THRESHOLDS = THRESHOLDS[Pollen.GRASS]
# Where each pollen turns high (level 4).
HIGH = {pollen: next(s for s, level in table if level == 4) for pollen, table in THRESHOLDS.items()}

# Fewer known hours than this, and a day's mean would say little.
MIN_HOURS = 18

# Hours at which airing may start.
AIRING_FROM, AIRING_LAST = 7, 21


class Source(StrEnum):
    ATMO = "atmo_france"
    OPEN_METEO = "open_meteo"


@dataclass(frozen=True)
class DayRisk:
    """One pollen on a day. A day without data has no DayRisk at all."""

    level: int
    grains: float | None
    source: Source
    pollen: Pollen = Pollen.GRASS


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        return None
    return float(value)


def level_from_grains(grains: float, pollen: Pollen = Pollen.GRASS) -> int:
    return next(level for start, level in THRESHOLDS[pollen] if grains >= start)


def grass_equivalent(grains: float, pollen: Pollen) -> float:
    """Grains of another pollen as so many of grass, by where each turns high (level 4)."""
    return grains * HIGH[Pollen.GRASS] / HIGH[pollen]


def parse_atmo(payload: Any) -> dict[Pollen, dict[date, DayRisk]]:
    """The days of an Atmo Data answer, by pollen. Its level 0 means "unavailable": left out."""
    features = payload.get("features") if isinstance(payload, dict) else None
    if not isinstance(features, list):
        raise ValueError("Atmo France: no list of features in the answer")
    found: dict[Pollen, dict[date, tuple[str, DayRisk]]] = {pollen: {} for pollen in Pollen}
    for feature in features:
        properties = feature.get("properties") if isinstance(feature, dict) else None
        if not isinstance(properties, dict):
            continue
        try:
            day = date.fromisoformat(str(properties["date_ech"])[:10])
        except (KeyError, TypeError, ValueError):
            continue
        # A day can be published several times: the last publication wins.
        published = str(properties.get("date_dif") or "")
        for pollen, key in ATMO_KEYS.items():
            try:
                level = int(properties[f"code_{key}"])
            except (KeyError, TypeError, ValueError):
                continue
            if not MIN_LEVEL <= level <= MAX_LEVEL:
                continue
            days = found[pollen]
            if day not in days or published >= days[day][0]:
                grains = _number(properties.get(f"conc_{key}"))
                days[day] = (published, DayRisk(level, grains, Source.ATMO, pollen))
    return {
        pollen: {day: risk for day, (_, risk) in days.items()} for pollen, days in found.items()
    }


def parse_open_meteo(payload: Any, tz: tzinfo) -> dict[Pollen, dict[datetime, float]]:
    """The known hours of an Open-Meteo answer asked with `timeformat=unixtime`, by pollen."""
    hourly = payload.get("hourly") if isinstance(payload, dict) else None
    if not isinstance(hourly, dict):
        raise ValueError("Open-Meteo: no hourly values in the answer")
    times = hourly.get("time")
    if not isinstance(times, list):
        raise ValueError("Open-Meteo: no hours in the answer")
    found: dict[Pollen, dict[datetime, float]] = {}
    for pollen in Pollen:
        values = hourly.get(f"{pollen}_pollen")
        if not isinstance(values, list):
            continue
        found[pollen] = {
            datetime.fromtimestamp(time, tz): grains
            for time, value in zip(times, values, strict=False)
            if (grains := _number(value)) is not None
        }
    if not found:
        raise ValueError("Open-Meteo: no pollen in the answer")
    return found


def days_from_hours(
    hours: Mapping[datetime, float], pollen: Pollen = Pollen.GRASS
) -> dict[date, DayRisk]:
    by_day: dict[date, list[float]] = {}
    for hour, grains in hours.items():
        by_day.setdefault(hour.date(), []).append(grains)
    return {
        day: DayRisk(level_from_grains(mean, pollen), round(mean, 1), Source.OPEN_METEO, pollen)
        for day, values in by_day.items()
        if len(values) >= MIN_HOURS
        for mean in [sum(values) / len(values)]
    }


def worst(
    by_pollen: Mapping[Pollen, Mapping[date, DayRisk]], pollens: Sequence[Pollen]
) -> dict[date, DayRisk]:
    """Each day, the highest level among the pollens followed; the first one followed if equal."""
    days: dict[date, DayRisk] = {}
    for pollen in pollens:
        for day, risk in by_pollen.get(pollen, {}).items():
            if day not in days or risk.level > days[day].level:
                days[day] = risk
    return days


def combined_hours(
    by_pollen: Mapping[Pollen, Mapping[datetime, float]], pollens: Sequence[Pollen]
) -> dict[datetime, float]:
    """Each hour, the heaviest of the pollens followed, in grains of grass."""
    hours: dict[datetime, float] = {}
    for pollen in pollens:
        for hour, grains in by_pollen.get(pollen, {}).items():
            hours[hour] = max(hours.get(hour, 0.0), grass_equivalent(grains, pollen))
    return hours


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
