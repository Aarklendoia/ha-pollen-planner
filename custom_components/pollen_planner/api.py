"""The services asked: Atmo Data, Open-Meteo, and the French communes."""

from __future__ import annotations

from datetime import date, datetime, timedelta, tzinfo
from typing import Any

import aiohttp

from .engine import DayRisk, Pollen, parse_atmo, parse_open_meteo

ATMO_URL = "https://admindata.atmo-france.org/api"
ATMO_POLLEN = f"{ATMO_URL}/v2/data/indices/pollens"
# Atmo Data forecasts up to two days ahead.
ATMO_AHEAD = timedelta(days=2)
OPEN_METEO_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
COMMUNES_URL = "https://geo.api.gouv.fr/communes"
TIMEOUT = aiohttp.ClientTimeout(total=60)

# What a call can raise when the service is down or answers something else.
ERRORS = (aiohttp.ClientError, TimeoutError, ValueError)


class InvalidAuth(Exception):
    """Atmo Data refuses the account."""


async def _json(response: aiohttp.ClientResponse) -> Any:
    response.raise_for_status()
    return await response.json(content_type=None)


async def async_login(session: aiohttp.ClientSession, username: str, password: str) -> str:
    """A token for Atmo Data."""
    async with session.post(
        f"{ATMO_URL}/login", json={"username": username, "password": password}, timeout=TIMEOUT
    ) as response:
        if response.status in (401, 403):
            raise InvalidAuth
        payload = await _json(response)
    token = payload.get("token") if isinstance(payload, dict) else None
    if not token:
        raise ValueError("Atmo France: no token in the answer")
    return token


async def async_atmo(
    session: aiohttp.ClientSession, username: str, password: str, insee: str, since: date
) -> dict[Pollen, dict[date, DayRisk]]:
    token = await async_login(session, username, password)
    # From the day before: a symptom noted after midnight is for that day. And
    # the API does not say whether these dates are those of the forecast or of
    # its publication: from the day before, both give every day from `since`.
    params = {
        "format": "geojson",
        "code_zone": insee,
        "date_historique": (since - timedelta(days=1)).isoformat(),
        "date": (since + ATMO_AHEAD).isoformat(),
        "with_geom": "false",
    }
    async with session.get(
        ATMO_POLLEN,
        params=params,
        headers={"Authorization": f"Bearer {token}"},
        timeout=TIMEOUT,
    ) as response:
        return parse_atmo(await _json(response))


async def async_open_meteo(
    session: aiohttp.ClientSession, latitude: float, longitude: float, tz: tzinfo
) -> dict[Pollen, dict[datetime, float]]:
    params = {
        "latitude": str(latitude),
        "longitude": str(longitude),
        # All six, whatever is followed: the journal keeps them all.
        "hourly": ",".join(f"{pollen}_pollen" for pollen in Pollen),
        "domains": "cams_europe",
        "forecast_days": "4",
        "timeformat": "unixtime",
        "timezone": str(tz),
    }
    async with session.get(OPEN_METEO_URL, params=params, timeout=TIMEOUT) as response:
        return parse_open_meteo(await _json(response), tz)


async def async_commune(
    session: aiohttp.ClientSession, latitude: float, longitude: float
) -> tuple[str, str] | None:
    """The INSEE code and the name of the commune there; None outside France."""
    params = {"lat": str(latitude), "lon": str(longitude), "fields": "code,nom"}
    async with session.get(COMMUNES_URL, params=params, timeout=TIMEOUT) as response:
        payload = await _json(response)
    if not isinstance(payload, list):
        raise ValueError("geo.api.gouv.fr: no list of communes in the answer")
    if not payload:
        return None
    return str(payload[0]["code"]), str(payload[0]["nom"])
