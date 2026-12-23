"""The rules alone."""

from datetime import timedelta

import pytest

from custom_components.pollen_planner.engine import (
    DayRisk,
    Source,
    best_airing,
    days_from_hours,
    level_from_grains,
    merge,
    parse_atmo,
    parse_open_meteo,
    should_alert,
)
from tests.common import NOW, PARIS, TODAY, atmo, feature, meteo

TOMORROW = TODAY + timedelta(days=1)


@pytest.mark.parametrize(
    ("grains", "level"), [(0, 1), (2.9, 1), (3, 2), (49.9, 3), (50, 4), (100, 5), (900, 6)]
)
def test_level_from_grains(grains: float, level: int) -> None:
    assert level_from_grains(grains) == level


def test_atmo_level_0_is_no_data() -> None:
    assert list(parse_atmo(atmo(0, 4))) == [TOMORROW]


@pytest.mark.parametrize("newest_first", [True, False])
def test_atmo_last_publication_wins(newest_first: bool) -> None:
    features = [feature(0, 5, "2026-06-10"), feature(0, 2, "2026-06-09")]
    if not newest_first:
        features.reverse()
    assert parse_atmo({"features": features})[TODAY].level == 5


def test_atmo_leaves_out_what_it_cannot_read() -> None:
    broken = [None, {}, {"properties": {"date_ech": "x", "code_gram": 3}}, feature(0, 9)]
    assert parse_atmo({"features": broken}) == {}
    with pytest.raises(ValueError):
        parse_atmo({"message": "quota"})


def test_open_meteo_no_data_is_not_zero() -> None:
    days = days_from_hours(parse_open_meteo(meteo(0, None), PARIS))
    assert days == {TODAY: DayRisk(1, 0.0, Source.OPEN_METEO)}


def test_open_meteo_day_too_short() -> None:
    hours = parse_open_meteo(meteo(60), PARIS)
    assert days_from_hours(dict(list(hours.items())[:17])) == {}
    assert days_from_hours(dict(list(hours.items())[:18]))[TODAY].level == 4


def test_atmo_comes_first() -> None:
    low, high = DayRisk(1, 0, Source.OPEN_METEO), DayRisk(5, 120, Source.ATMO)
    assert merge({TODAY: high}, {TODAY: low, TOMORROW: low}) == {TODAY: high, TOMORROW: low}


def test_best_airing() -> None:
    hours = parse_open_meteo(meteo(60, 60), PARIS)
    assert best_airing(hours, NOW) == (NOW + timedelta(days=1)).replace(hour=7)
    # All the same: the earliest, by day only.
    flat = dict.fromkeys(hours, 1.0)
    assert best_airing(flat, NOW) == NOW
    assert best_airing(flat, NOW.replace(hour=23)).hour == 7
    assert best_airing({}, NOW) is None


@pytest.mark.parametrize(
    ("level", "announced", "alert"),
    [(3, None, False), (4, None, True), (4, 4, False), (5, 4, True), (4, 5, False)],
)
def test_should_alert(level: int, announced: int | None, alert: bool) -> None:
    assert should_alert(DayRisk(level, None, Source.ATMO), 4, announced) is alert


def test_no_alert_without_data() -> None:
    assert not should_alert(None, 1, None)
