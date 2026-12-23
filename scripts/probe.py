#!/usr/bin/env python3
"""Ask the real services what they give for a commune, and replay a season.

    export ATMO_USERNAME=... ; read -rs ATMO_PASSWORD ; export ATMO_PASSWORD
    python3 scripts/probe.py 49007 47.47 -0.55 --since 2026-03-01

Needs nothing but Python 3.12+. Without ATMO_USERNAME, only Open-Meteo is asked.
"""

import argparse
from collections import Counter
from datetime import date, timedelta
import json
import os
from pathlib import Path
import sys
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).parents[1] / "custom_components" / "pollen_planner"))
import engine  # noqa: E402

ATMO = "https://admindata.atmo-france.org/api"
OPEN_METEO = "https://air-quality-api.open-meteo.com/v1/air-quality"


def ask(url: str, body: dict | None = None, token: str | None = None):
    headers = {"Content-Type": "application/json", "User-Agent": "ha-pollen-planner"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode() if body else None
    with urlopen(Request(url, data=data, headers=headers), timeout=120) as response:
        return json.load(response)


def report(name: str, days: dict[date, engine.DayRisk]) -> None:
    print(f"\n== {name}: {len(days)} days with data")
    if not days:
        return
    print(f"   from {min(days)} to {max(days)}")
    levels = Counter(risk.level for risk in days.values())
    print("   days by level:", {level: levels[level] for level in range(1, 7)})
    for threshold in (3, 4, 5):
        count = sum(risk.level >= threshold for risk in days.values())
        print(f"   threshold {threshold}: {count} evenings with an alert")
    for day in sorted(days)[-3:]:
        print("  ", day, days[day])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("insee")
    parser.add_argument("latitude", type=float)
    parser.add_argument("longitude", type=float)
    parser.add_argument("--since", type=date.fromisoformat, default=date.today())
    parser.add_argument("--raw", action="store_true", help="show the first Atmo feature as it is")
    args = parser.parse_args()
    meteo: dict = {}
    atmo: dict = {}

    try:
        payload = ask(
            f"{OPEN_METEO}?"
            + urlencode(
                {
                    "latitude": args.latitude,
                    "longitude": args.longitude,
                    "hourly": ",".join(f"{pollen}_pollen" for pollen in engine.Pollen),
                    "domains": "cams_europe",
                    "timeformat": "unixtime",
                    "timezone": "Europe/Paris",
                    "start_date": args.since,
                    "end_date": date.today() + timedelta(days=2),
                }
            )
        )
        hours = engine.parse_open_meteo(payload, ZoneInfo("Europe/Paris"))
        for pollen in engine.Pollen:
            values = payload["hourly"].get(f"{pollen}_pollen") or []
            print(
                f"Open-Meteo, {pollen}: {len(values)} hours, {values.count(None)} empty,"
                f" {values.count(0)} at 0"
            )
            meteo[pollen] = engine.days_from_hours(hours.get(pollen, {}), pollen)
            report(f"Open-Meteo, {pollen}", meteo[pollen])
    except (URLError, KeyError, ValueError) as err:
        print("Open-Meteo:", err)

    if username := os.environ.get("ATMO_USERNAME"):
        try:
            account = {"username": username, "password": os.environ["ATMO_PASSWORD"]}
            token = ask(f"{ATMO}/login", account)["token"]
            query = {
                "format": "geojson",
                "code_zone": args.insee,
                "date_historique": args.since.isoformat(),
                "date": (date.today() + timedelta(days=2)).isoformat(),
                "with_geom": "false",
            }
            payload = ask(f"{ATMO}/v2/data/indices/pollens?{urlencode(query)}", token=token)
            if args.raw and payload.get("features"):
                print(json.dumps(payload["features"][0], indent=2, ensure_ascii=False))
            atmo = engine.parse_atmo(payload)
            for pollen, days in atmo.items():
                report(f"Atmo France, {pollen}", days)
        except (URLError, KeyError, ValueError) as err:
            print("Atmo France:", err)

    for pollen in engine.Pollen:
        by_atmo, by_meteo = atmo.get(pollen, {}), meteo.get(pollen, {})
        if both := sorted(by_atmo.keys() & by_meteo.keys()):
            gaps = [by_meteo[day].level - by_atmo[day].level for day in both]
            print(f"\n== {pollen}: {len(both)} days in common; Open-Meteo minus Atmo, in levels:")
            print("  ", dict(sorted(Counter(gaps).items())))


if __name__ == "__main__":
    main()
