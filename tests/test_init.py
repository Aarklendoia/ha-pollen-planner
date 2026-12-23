"""The integration in Home Assistant: sources, messages, symptoms."""

from datetime import timedelta

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.pollen_planner.const import DOMAIN
from tests.common import ACCOUNT, NOW, PLACE, TODAY, atmo, feature, meteo

TODAY_LEVEL, TOMORROW_LEVEL = "sensor.pollens_level_today", "sensor.pollens_level_tomorrow"
RISK, SYMPTOMS = "binary_sensor.pollens_risk_tomorrow", "number.pollens_symptoms_today"
PHONE = {"notify_action": "mobile_app_phone", "threshold": 4, "evening_time": "20:00:00"}


async def start(hass: HomeAssistant, *, account: bool = True, options: dict | None = None):
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Pollens",
        data=PLACE | (ACCOUNT if account else {}),
        options=options or {},
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def at(hass: HomeAssistant, freezer, moment) -> None:
    freezer.move_to(moment)
    async_fire_time_changed(hass, moment)
    await hass.async_block_till_done(wait_background_tasks=True)


def state(hass: HomeAssistant, entity_id: str) -> str:
    return hass.states.get(entity_id).state


async def test_atmo_first_then_open_meteo(hass: HomeAssistant, june, services) -> None:
    services(atmo=atmo(2, 4), meteo=meteo(0, 0, 120, 0))
    await start(hass)
    assert [state(hass, e) for e in (TODAY_LEVEL, TOMORROW_LEVEL)] == ["2", "4"]
    day_after = hass.states.get("sensor.pollens_level_in_two_days")
    assert (day_after.state, day_after.attributes["source"]) == ("5", "open_meteo")
    assert state(hass, RISK) == "on"
    assert state(hass, "sensor.pollens_source") == "atmo_france"


async def test_several_pollens(hass: HomeAssistant, june, services, hass_ws_client) -> None:
    today = feature(0, 2, others={"boul": 5})
    services(atmo={"features": [today, feature(1, 3)]}, meteo=meteo(0, 0))
    calls = async_mock_service(hass, "notify", "mobile_app_phone")
    await start(hass, options=PHONE | {"pollens": ["grass", "birch"], "threshold": 3})
    level = hass.states.get(TODAY_LEVEL)
    assert level.state == "5"
    assert (level.attributes["pollen"], level.attributes["level_grass"]) == ("birch", 2)
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": f"{DOMAIN}/subscribe"})
    await client.receive_json()
    shown = (await client.receive_json())["event"]
    assert shown["pollens"] == ["grass", "birch"]
    assert shown["days"][0]["levels"] == {"grass": 2, "birch": 5}
    await at(hass, june, NOW.replace(hour=20))
    [call] = calls
    assert call.data["title"] == "Pollen"
    assert "Tomorrow: moderate risk (3/6). Mostly grass." in call.data["message"]


async def test_atmo_asked_from_yesterday(
    hass: HomeAssistant, june, services, aioclient_mock
) -> None:
    services(atmo={"features": [feature(-1, 6), *atmo(2, 4)["features"]]}, meteo=meteo(0, 0))
    await start(hass)
    assert [state(hass, e) for e in (TODAY_LEVEL, TOMORROW_LEVEL)] == ["2", "4"]
    url = next(call[1] for call in aioclient_mock.mock_calls if "pollens" in str(call[1]))
    assert dict(url.query) == {
        "format": "geojson",
        "code_zone": ACCOUNT["insee"],
        "date_historique": str(TODAY - timedelta(days=1)),
        "date": str(TODAY + timedelta(days=2)),
        "with_geom": "false",
    }


async def test_without_account(hass: HomeAssistant, june, services, aioclient_mock) -> None:
    services(meteo=meteo(60, 0))
    await start(hass, account=False)
    assert state(hass, TODAY_LEVEL) == "4"
    assert state(hass, RISK) == "off"
    assert all("atmo-france" not in str(call[1]) for call in aioclient_mock.mock_calls)


async def test_out_of_season_is_unknown(hass: HomeAssistant, june, services) -> None:
    services(atmo={"features": []}, meteo=meteo(None, None))
    await start(hass)
    assert {state(hass, e) for e in (TODAY_LEVEL, TOMORROW_LEVEL, RISK)} == {"unknown"}


async def test_outage(hass: HomeAssistant, june, services) -> None:
    services(atmo=atmo(2, 4, 5), meteo=meteo(0, 0, 0, 0))
    await start(hass)
    services()
    await at(hass, june, NOW + timedelta(hours=25))
    # The forecast kept still holds, one day on...
    assert state(hass, TODAY_LEVEL) == "4"
    # ... but not for ever.
    await at(hass, june, NOW + timedelta(hours=40))
    assert state(hass, TODAY_LEVEL) == "unavailable"
    assert state(hass, SYMPTOMS) == "unknown"
    services(atmo=atmo(2, 4, 5), meteo=meteo(0, 0, 0, 0))
    await at(hass, june, NOW + timedelta(hours=44))
    assert state(hass, TODAY_LEVEL) == "5"


async def test_nothing_answers_at_start(hass: HomeAssistant, june, services) -> None:
    services()
    entry = await start(hass)
    assert entry.state.value == "setup_retry"


async def test_account_refused(hass: HomeAssistant, june, services) -> None:
    services(login=401, meteo=meteo(60, 60))
    await start(hass)
    assert state(hass, TODAY_LEVEL) == "4"
    [flow] = hass.config_entries.flow.async_progress()
    assert flow["context"]["source"] == "reauth"


async def test_midnight(hass: HomeAssistant, june, services) -> None:
    services(atmo=atmo(2, 4), meteo=meteo(0, 0, 0, 0))
    await start(hass)
    services()
    await at(hass, june, NOW.replace(hour=0) + timedelta(days=1))
    assert state(hass, TODAY_LEVEL) == "4"


async def test_evening_message_and_answer(
    hass: HomeAssistant, june, services, hass_storage
) -> None:
    services(atmo=atmo(2, 4), meteo=meteo(0, 0))
    calls = async_mock_service(hass, "notify", "mobile_app_phone")
    entry = await start(hass, options=PHONE)
    await at(hass, june, NOW.replace(hour=20))
    [call] = calls
    assert "Tomorrow: high risk (4/6)." in call.data["message"]
    actions = call.data["data"]["actions"]
    assert len(actions) == 6

    # Tapped after midnight: noted for the day it was asked for.
    await at(hass, june, NOW.replace(hour=0, minute=30) + timedelta(days=1))
    hass.bus.async_fire("mobile_app_notification_action", {"action": actions[3]["action"]})
    hass.bus.async_fire("mobile_app_notification_action", {"action": "SOMETHING_ELSE"})
    await hass.async_block_till_done()
    stored = hass_storage[f"{DOMAIN}.{entry.entry_id}"]["data"]
    assert stored["symptoms"] == {
        "2026-06-10": {
            "score": 3,
            "level": 2,
            "grains": 60.0,
            "source": "atmo_france",
            "pollen": "grass",
            "pollens": {"grass": 2},
        }
    }
    assert state(hass, SYMPTOMS) == "unknown"

    # As announced the evening before: not said again.
    await at(hass, june, NOW + timedelta(days=1))
    assert len(calls) == 1


async def test_worse_than_announced(hass: HomeAssistant, june, services) -> None:
    services(atmo=atmo(2, 4), meteo=meteo(0, 0))
    calls = async_mock_service(hass, "notify", "mobile_app_phone")
    entry = await start(hass, options=PHONE)
    services(atmo=atmo(5, 4), meteo=meteo(0, 0))
    await at(hass, june, NOW + timedelta(hours=4))
    assert [c.data["message"] for c in calls] == ["The risk is now very high today (5/6)."]
    # Once, even across a reload.
    await hass.config_entries.async_reload(entry.entry_id)
    await at(hass, june, NOW + timedelta(hours=8))
    assert len(calls) == 1


async def test_failed_message_is_not_announced(
    hass: HomeAssistant, june, services, caplog: pytest.LogCaptureFixture
) -> None:
    services(atmo=atmo(1, 5), meteo=meteo(0, 0))
    entry = await start(hass, options=PHONE)
    await at(hass, june, NOW.replace(hour=20))
    assert "Cannot notify" in caplog.text
    assert entry.runtime_data.journal.announced == {}


@pytest.mark.parametrize("language", ["fr"])
async def test_quiet_evening_and_french(hass: HomeAssistant, june, services, language) -> None:
    hass.config.language = language
    services(atmo=atmo(1, 3), meteo=meteo(0, 0))
    calls = async_mock_service(hass, "notify", "mobile_app_phone")
    await start(hass, options=PHONE)
    await at(hass, june, NOW.replace(hour=20))
    assert not calls
    services(atmo=atmo(1, 6), meteo=meteo(0, 0))
    await at(hass, june, NOW.replace(hour=14) + timedelta(days=1))
    assert "extrêmement élevé" in calls[0].data["message"]


async def test_symptoms_kept_then_removed(
    hass: HomeAssistant, june, services, hass_storage
) -> None:
    services(atmo=atmo(4, 4), meteo=meteo(0, 0))
    entry = await start(hass)
    assert state(hass, SYMPTOMS) == "unknown"
    await hass.services.async_call(
        "number", "set_value", {"entity_id": SYMPTOMS, "value": 0}, blocking=True
    )
    assert state(hass, SYMPTOMS) == "0"
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert state(hass, SYMPTOMS) == "0"
    await hass.config_entries.async_remove(entry.entry_id)
    assert f"{DOMAIN}.{entry.entry_id}" not in hass_storage
    assert dt_util.now().date() == NOW.date()
