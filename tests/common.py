"""What the tests share. The answers are made up, on the documented format."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

PARIS = ZoneInfo("Europe/Paris")
TODAY = date(2026, 6, 10)
NOW = datetime(2026, 6, 10, 10, 0, tzinfo=PARIS)

LOGIN = "https://admindata.atmo-france.org/api/login"
ATMO = r"^https://admindata\.atmo-france\.org/api/v2/data/indices/pollens.*"
OPEN_METEO = r"^https://air-quality-api\.open-meteo\.com/v1/air-quality.*"
COMMUNES = r"^https://geo\.api\.gouv\.fr/communes.*"

PLACE = {"latitude": 47.47, "longitude": -0.55}
ACCOUNT = {"username": "someone", "password": "secret", "insee": "49007", "commune": "Angers"}


def feature(
    ahead: int,
    level: int,
    published: str = "2026-06-10",
    grains: float = 60.0,
    others: dict[str, int] | None = None,
) -> dict:
    """A day of Atmo Data: grass, and other pollens by their Atmo key (boul, ambr…)."""
    day = TODAY + timedelta(days=ahead)
    properties = {
        "date_ech": f"{day}T00:00:00Z",
        "date_dif": f"{published}T10:00:00Z",
        "code_gram": level,
        "conc_gram": grains,
    }
    for key, other in (others or {}).items():
        properties |= {f"code_{key}": other, f"conc_{key}": float(other * 20)}
    return {"properties": properties}


def atmo(*levels: int) -> dict:
    return {"features": [feature(ahead, level) for ahead, level in enumerate(levels)]}


def meteo(*daily: float | None, **others: float) -> dict:
    """Four days of hours; the pollen of a day is flat, but halved at 7 in the morning.

    `others` gives other pollens a flat value all along, as birch=150.
    """
    times, values = [], []
    for ahead, grains in enumerate(daily):
        start = datetime.combine(TODAY + timedelta(days=ahead), datetime.min.time(), PARIS)
        for hour in range(24):
            times.append(int(start.replace(hour=hour).timestamp()))
            values.append(grains / 2 if grains and hour == 7 else grains)
    hourly = {"time": times, "grass_pollen": values}
    for pollen, grains in others.items():
        hourly[f"{pollen}_pollen"] = [grains] * len(times)
    return {"hourly": hourly}
