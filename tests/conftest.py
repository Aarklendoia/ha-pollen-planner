"""Fixtures for the Home Assistant tests."""

import re

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from tests.common import ATMO, COMMUNES, LOGIN, NOW, OPEN_METEO


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Load custom_components/ in every test."""
    yield


@pytest.fixture
async def june(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> FrozenDateTimeFactory:
    """A morning in the season."""
    await hass.config.async_set_time_zone("Europe/Paris")
    freezer.move_to(NOW)
    return freezer


@pytest.fixture
def services(aioclient_mock: AiohttpClientMocker):
    """Set what the services answer; None for one that is down."""

    def answer(*, atmo=None, meteo=None, login=200, communes=None) -> None:
        aioclient_mock.clear_requests()
        aioclient_mock.post(LOGIN, status=login, json={"token": "abc"})
        for url, payload in ((ATMO, atmo), (OPEN_METEO, meteo), (COMMUNES, communes)):
            if payload is None:
                aioclient_mock.get(re.compile(url), status=503)
            else:
                aioclient_mock.get(re.compile(url), json=payload)

    return answer
