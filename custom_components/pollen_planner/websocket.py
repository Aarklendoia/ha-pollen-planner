"""What the card reads: the days, the hours, and the symptoms noted, live."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect, async_dispatcher_send
from homeassistant.util import dt as dt_util
import voluptuous as vol

from .const import CONF_COMMUNE, CONF_THRESHOLD, DEFAULT_THRESHOLD, DOMAIN, MAX_SYMPTOMS
from .coordinator import PollenConfigEntry
from .engine import best_airing

# Today, tomorrow and the day after.
DAYS = 3


def signal(entry_id: str) -> str:
    return f"{DOMAIN}_{entry_id}_changed"


@callback
def async_changed(hass: HomeAssistant, entry_id: str) -> None:
    """Tell the subscribers that something they show has changed."""
    async_dispatcher_send(hass, signal(entry_id))


@callback
def async_register(hass: HomeAssistant) -> None:
    websocket_api.async_register_command(hass, ws_subscribe)


def _entry(hass: HomeAssistant, entry_id: str | None) -> PollenConfigEntry | None:
    entries = [
        entry
        for entry in hass.config_entries.async_entries(DOMAIN)
        if entry_id in (None, entry.entry_id)
    ]
    return entries[0] if entries else None


def snapshot(hass: HomeAssistant, entry: PollenConfigEntry) -> dict[str, Any]:
    """All the card shows. Days and hours in Home Assistant's time zone."""
    # Set during the setup, before the entry is marked as loaded.
    coordinator = getattr(entry, "runtime_data", None)
    if coordinator is None or coordinator.data is None:
        return {"entry_id": entry.entry_id, "loaded": False}
    now = dt_util.now()
    today, data = now.date(), coordinator.data
    pollens = coordinator.pollens
    days = []
    for ahead in range(DAYS):
        day = today + timedelta(days=ahead)
        risk = data.days.get(day)
        days.append(
            {
                "date": day.isoformat(),
                "level": risk.level if risk else None,
                "grains": risk.grains if risk else None,
                "source": risk.source.value if risk else None,
                "pollen": risk.pollen.value if risk else None,
                "levels": {
                    pollen.value: found.level if (found := known.get(pollen)) else None
                    for pollen in pollens
                    for known in [coordinator.day_pollens(day)]
                },
            }
        )
    last = today + timedelta(days=1)
    hours = [
        [hour.isoformat(), grains]
        for hour, grains in sorted(data.index.items())
        if today <= dt_util.as_local(hour).date() <= last
    ]
    airing = best_airing(data.index, now)
    journal = coordinator.journal
    return {
        "entry_id": entry.entry_id,
        "loaded": True,
        "title": entry.title,
        "commune": entry.data.get(CONF_COMMUNE),
        "threshold": int(entry.options.get(CONF_THRESHOLD, DEFAULT_THRESHOLD)),
        "pollens": [pollen.value for pollen in pollens],
        "max_symptoms": MAX_SYMPTOMS,
        "days": days,
        "hours": hours,
        "airing": airing.isoformat() if airing else None,
        "read": {source.value: when.isoformat() for source, when in data.read.items()},
        "symptoms_today": journal.score(today),
        "journal": [{"date": day, **noted} for day, noted in sorted(journal.symptoms.items())],
        "symptoms_entity": er.async_get(hass).async_get_entity_id(
            "number", DOMAIN, f"{entry.entry_id}_symptoms"
        ),
    }


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/subscribe", vol.Optional("entry_id"): str}
)
@callback
def ws_subscribe(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """A snapshot at once, then again at each change, through reloads of the entry."""
    entry = _entry(hass, msg.get("entry_id"))
    if entry is None:
        connection.send_error(msg["id"], "not_found", "No Pollen Planner entry")
        return
    entry_id = entry.entry_id

    @callback
    def _send() -> None:
        if (current := _entry(hass, entry_id)) is not None:
            connection.send_message(websocket_api.event_message(msg["id"], snapshot(hass, current)))

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(hass, signal(entry_id), _send)
    connection.send_result(msg["id"])
    _send()
