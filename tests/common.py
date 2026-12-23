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


def feature(ahead: int, level: int, published: str = "2026-06-10", grains: float = 60.0) -> dict:
    day = TODAY + timedelta(days=ahead)
    return {
        "properties": {
            "date_ech": f"{day}T00:00:00Z",
            "date_dif": f"{published}T10:00:00Z",
            "code_gram": level,
            "conc_gram": grains,
        }
    }


def atmo(*levels: int) -> dict:
    return {"features": [feature(ahead, level) for ahead, level in enumerate(levels)]}


def meteo(*daily: float | None) -> dict:
    """Four days of hours; the pollen of a day is flat, but halved at 7 in the morning."""
    times, values = [], []
    for ahead, grains in enumerate(daily):
        start = datetime.combine(TODAY + timedelta(days=ahead), datetime.min.time(), PARIS)
        for hour in range(24):
            times.append(int(start.replace(hour=hour).timestamp()))
            values.append(grains / 2 if grains and hour == 7 else grains)
    return {"hourly": {"time": times, "grass_pollen": values}}
