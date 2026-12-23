"""Adding, moving, and logging in again."""

from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.pollen_planner.const import DOMAIN
from tests.common import ACCOUNT, PLACE, atmo, meteo

COMMUNE = [{"code": "49007", "nom": "Angers"}]
LOGIN = {"username": "someone", "password": "secret"}
OPTIONS = {
    "pollens": ["grass"],
    "threshold": 3,
    "evening_time": "21:00:00",
    "notify_action": "mobile_app_phone",
    "ask_symptoms": True,
}


async def user_step(hass: HomeAssistant, values: dict):
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    return await hass.config_entries.flow.async_configure(
        flow["flow_id"], {"name": "Pollens", "location": PLACE, **values}
    )


async def test_with_account(hass: HomeAssistant, june, services) -> None:
    services(atmo=atmo(1), meteo=meteo(0), communes=COMMUNE)
    result = await user_step(hass, LOGIN)
    assert result["step_id"] == "alerts"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], OPTIONS)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == PLACE | ACCOUNT
    assert result["options"] == OPTIONS


async def test_without_account(hass: HomeAssistant, june, services) -> None:
    services(meteo=meteo(0))
    result = await user_step(hass, {})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == PLACE


@pytest.mark.parametrize(
    ("values", "answers", "errors"),
    [
        ({"username": "someone"}, {}, {"base": "incomplete_account"}),
        (LOGIN, {}, {"base": "cannot_connect"}),
        (LOGIN, {"communes": []}, {"location": "no_commune"}),
        (LOGIN, {"communes": COMMUNE, "login": 401}, {"base": "invalid_auth"}),
        (LOGIN, {"communes": COMMUNE, "login": 500}, {"base": "cannot_connect"}),
    ],
)
async def test_errors(hass: HomeAssistant, services, values, answers, errors) -> None:
    services(**answers)
    assert (await user_step(hass, values))["errors"] == errors


async def test_account_added_later(hass: HomeAssistant, june, services) -> None:
    services(atmo=atmo(1), meteo=meteo(0), communes=COMMUNE)
    entry = MockConfigEntry(domain=DOMAIN, data=PLACE)
    entry.add_to_hass(hass)
    flow = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {"location": PLACE, **LOGIN}
    )
    assert result["reason"] == "reconfigure_successful"
    assert entry.data == PLACE | ACCOUNT


async def test_reauth(hass: HomeAssistant, june, services) -> None:
    services(atmo=atmo(1), meteo=meteo(0))
    entry = MockConfigEntry(domain=DOMAIN, data=PLACE | ACCOUNT)
    entry.add_to_hass(hass)
    flow = await entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {"username": "someone", "password": "new"}
    )
    assert result["reason"] == "reauth_successful"
    assert entry.data["password"] == "new"
    assert entry.data["insee"] == "49007"


async def test_options(hass: HomeAssistant, june, services) -> None:
    services(meteo=meteo(0))
    entry = MockConfigEntry(domain=DOMAIN, data=PLACE)
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(flow["flow_id"], OPTIONS)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == OPTIONS
