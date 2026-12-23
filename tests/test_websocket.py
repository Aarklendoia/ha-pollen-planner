"""What the card reads, live."""

from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.pollen_planner.const import DOMAIN
from tests.common import ACCOUNT, PLACE, atmo, meteo

SYMPTOMS = "number.pollens_symptoms_today"


async def start(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, title="Pollens", data=PLACE | ACCOUNT)
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def subscribe(hass_ws_client, hass: HomeAssistant, **extra):
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": f"{DOMAIN}/subscribe", **extra})
    assert (await client.receive_json())["success"]
    return client


async def next_snapshot(client) -> dict:
    return (await client.receive_json())["event"]


async def test_snapshot(hass: HomeAssistant, june, services, hass_ws_client) -> None:
    services(atmo=atmo(2, 4), meteo=meteo(0, 0, 120, 0))
    entry = await start(hass)
    client = await subscribe(hass_ws_client, hass)
    shown = await next_snapshot(client)
    assert shown["entry_id"] == entry.entry_id
    assert shown["commune"] == "Angers"
    assert shown["threshold"] == 4
    assert [(d["level"], d["source"]) for d in shown["days"]] == [
        (2, "atmo_france"),
        (4, "atmo_france"),
        (5, "open_meteo"),
    ]
    # Today and tomorrow, hour by hour.
    assert len(shown["hours"]) == 48
    assert shown["airing"] is not None
    assert shown["symptoms_entity"] == SYMPTOMS
    assert (shown["symptoms_today"], shown["journal"]) == (None, [])


async def test_symptoms_sent_at_once(hass: HomeAssistant, june, services, hass_ws_client) -> None:
    services(atmo=atmo(2, 4), meteo=meteo(0, 0))
    await start(hass)
    client = await subscribe(hass_ws_client, hass)
    await next_snapshot(client)
    await hass.services.async_call(
        "number", "set_value", {"entity_id": SYMPTOMS, "value": 3}, blocking=True
    )
    shown = await next_snapshot(client)
    assert shown["symptoms_today"] == 3
    assert shown["journal"] == [
        {
            "date": "2026-06-10",
            "score": 3,
            "level": 2,
            "grains": 60.0,
            "source": "atmo_france",
            "pollen": "grass",
            "pollens": {"grass": 2},
        }
    ]
    assert hass.states.get(SYMPTOMS).state == "3"


async def test_follows_a_reload(hass: HomeAssistant, june, services, hass_ws_client) -> None:
    services(atmo=atmo(2, 4), meteo=meteo(0, 0))
    entry = await start(hass)
    client = await subscribe(hass_ws_client, hass, entry_id=entry.entry_id)
    await next_snapshot(client)
    hass.config_entries.async_update_entry(entry, options={"threshold": 3})
    await hass.async_block_till_done()
    shown = await next_snapshot(client)
    while shown.get("threshold") != 3:
        shown = await next_snapshot(client)
    assert shown["loaded"]


async def test_no_entry(hass: HomeAssistant, hass_ws_client) -> None:
    assert await async_setup_component(hass, DOMAIN, {})
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": f"{DOMAIN}/subscribe"})
    answer = await client.receive_json()
    assert not answer["success"]
    assert answer["error"]["code"] == "not_found"
