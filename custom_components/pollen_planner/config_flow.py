"""Where, with which Atmo Data account, then when and how to warn. One entry per person."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import (
    CONF_LATITUDE,
    CONF_LOCATION,
    CONF_LONGITUDE,
    CONF_NAME,
    CONF_PASSWORD,
    CONF_USERNAME,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import voluptuous as vol

from . import api, const
from .engine import Pollen

_PASSWORD = selector.TextSelector(
    selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
)
_PLACE = {
    vol.Required(CONF_LOCATION): selector.LocationSelector(),
    vol.Optional(CONF_USERNAME): selector.TextSelector(),
    vol.Optional(CONF_PASSWORD): _PASSWORD,
}
_ACCOUNT = vol.Schema(
    {
        vol.Required(CONF_USERNAME): selector.TextSelector(),
        vol.Required(CONF_PASSWORD): _PASSWORD,
    }
)


def options_schema(hass: HomeAssistant) -> vol.Schema:
    actions = sorted(hass.services.async_services_for_domain("notify"))
    return vol.Schema(
        {
            vol.Required(const.CONF_POLLENS, default=const.DEFAULT_POLLENS): vol.All(
                selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=[pollen.value for pollen in Pollen],
                        multiple=True,
                        mode=selector.SelectSelectorMode.LIST,
                        translation_key=const.CONF_POLLENS,
                    )
                ),
                vol.Length(min=1),
            ),
            vol.Required(const.CONF_THRESHOLD, default=const.DEFAULT_THRESHOLD): vol.All(
                selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=1, max=6, step=1, mode=selector.NumberSelectorMode.SLIDER
                    )
                ),
                vol.Coerce(int),
            ),
            vol.Required(
                const.CONF_EVENING, default=const.DEFAULT_EVENING
            ): selector.TimeSelector(),
            vol.Optional(const.CONF_NOTIFY): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=actions,
                    custom_value=True,
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
            vol.Required(const.CONF_ASK_SYMPTOMS, default=True): selector.BooleanSelector(),
        }
    )


class PollenPlannerConfigFlow(ConfigFlow, domain=const.DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._title = ""
        self._data: dict[str, Any] = {}

    async def _async_account_error(self, username: str, password: str) -> str | None:
        try:
            await api.async_login(async_get_clientsession(self.hass), username, password)
        except api.InvalidAuth:
            return "invalid_auth"
        except api.ERRORS:
            return "cannot_connect"
        return None

    @callback
    def _async_update(
        self, entry: ConfigEntry, data: dict[str, Any], reason: str
    ) -> ConfigFlowResult:
        """The entry's update listener reloads it. `async_update_and_abort` is not in 2025.8."""
        self.hass.config_entries.async_update_entry(entry, data=data)
        return self.async_abort(reason=reason)

    async def _async_place(
        self, user_input: dict[str, Any]
    ) -> tuple[dict[str, Any], dict[str, str]]:
        """The entry data for what was typed, or the errors to show."""
        username, password = user_input.get(CONF_USERNAME), user_input.get(CONF_PASSWORD)
        location = user_input[CONF_LOCATION]
        data = {
            CONF_LATITUDE: location[CONF_LATITUDE],
            CONF_LONGITUDE: location[CONF_LONGITUDE],
        }
        # Without an account, Open-Meteo is enough, and needs no commune.
        if not username and not password:
            return data, {}
        if not username or not password:
            return {}, {"base": "incomplete_account"}
        try:
            commune = await api.async_commune(
                async_get_clientsession(self.hass), data[CONF_LATITUDE], data[CONF_LONGITUDE]
            )
        except (*api.ERRORS, KeyError):
            return {}, {"base": "cannot_connect"}
        if commune is None:
            return {}, {CONF_LOCATION: "no_commune"}
        if error := await self._async_account_error(username, password):
            return {}, {"base": error}
        data |= {CONF_USERNAME: username, CONF_PASSWORD: password}
        data |= {const.CONF_INSEE: commune[0], const.CONF_COMMUNE: commune[1]}
        return data, {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            data, errors = await self._async_place(user_input)
            if not errors:
                self._title, self._data = user_input[CONF_NAME], data
                return await self.async_step_alerts()
        home = {
            CONF_NAME: "Pollens",
            CONF_LOCATION: {
                CONF_LATITUDE: self.hass.config.latitude,
                CONF_LONGITUDE: self.hass.config.longitude,
            },
        }
        schema = vol.Schema({vol.Required(CONF_NAME): selector.TextSelector(), **_PLACE})
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(schema, user_input or home),
            errors=errors,
        )

    async def async_step_alerts(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title=self._title, data=self._data, options=user_input)
        return self.async_show_form(step_id="alerts", data_schema=options_schema(self.hass))

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Move, or add the Atmo Data account once it is granted."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            data, errors = await self._async_place(user_input)
            if not errors:
                return self._async_update(entry, data, "reconfigure_successful")
        known = {
            CONF_LOCATION: {key: entry.data[key] for key in (CONF_LATITUDE, CONF_LONGITUDE)},
            CONF_USERNAME: entry.data.get(CONF_USERNAME),
        }
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(_PLACE), user_input or known
            ),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            error = await self._async_account_error(
                user_input[CONF_USERNAME], user_input[CONF_PASSWORD]
            )
            if error is None:
                return self._async_update(entry, {**entry.data, **user_input}, "reauth_successful")
            errors["base"] = error
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=self.add_suggested_values_to_schema(
                _ACCOUNT, {CONF_USERNAME: entry.data.get(CONF_USERNAME)}
            ),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return PollenPlannerOptionsFlow()


class PollenPlannerOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                options_schema(self.hass), self.config_entry.options
            ),
        )
