"""Oppsett i brukergrensesnittet."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import GlitreApi
from .const import API_KEY, DOMAIN, LOGGER, METERING_POINT_ID
from .tariff import (
    GlitreAuthError,
    GlitreError,
    GlitreMeteringPointError,
    normalize_metering_point_id,
)


class GlitreConfigFlow(ConfigFlow, domain=DOMAIN):
    """API-nøkkel og målepunkt-ID."""

    VERSION = 1

    def __init__(self) -> None:
        """Ingen felter er fylt ut før flyten starter."""
        self._reauth_entry_id: str | None = None

    async def async_step_user(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Første oppsett."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                metering_point_id = normalize_metering_point_id(
                    user_input[METERING_POINT_ID]
                )
                await self._async_validate(user_input[API_KEY], metering_point_id)
            except GlitreAuthError:
                errors["base"] = "auth"
            except GlitreMeteringPointError:
                errors["base"] = "invalid_metering_point"
            except GlitreError as err:
                LOGGER.debug("Oppsett mot Glitre Nett feilet", exc_info=err)
                errors["base"] = "connection"
            else:
                await self.async_set_unique_id(metering_point_id)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=f"Glitre Nett {metering_point_id[-4:]}",
                    data={
                        API_KEY: user_input[API_KEY],
                        METERING_POINT_ID: metering_point_id,
                    },
                )
        return self.async_show_form(
            step_id="user",
            data_schema=self._user_schema(user_input),
            errors=errors,
        )

    async def async_step_reauth(
        self,
        entry_data: dict[str, Any],
    ) -> ConfigFlowResult:
        """Home Assistant ber om ny nøkkel."""
        del entry_data
        self._reauth_entry_id = self.context.get("entry_id")
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Bytt API-nøkkel på et målepunkt som allerede er lagt inn."""
        errors: dict[str, str] = {}
        entry = self.hass.config_entries.async_get_entry(self._reauth_entry_id or "")
        if entry is None:
            return self.async_abort(reason="reauth_failed")
        if user_input is not None:
            metering_point_id = entry.data[METERING_POINT_ID]
            try:
                await self._async_validate(user_input[API_KEY], metering_point_id)
            except GlitreAuthError:
                errors["base"] = "auth"
            except GlitreMeteringPointError:
                errors["base"] = "invalid_metering_point"
            except GlitreError as err:
                LOGGER.debug("Ny API-nøkkel mot Glitre Nett feilet", exc_info=err)
                errors["base"] = "connection"
            else:
                self.hass.config_entries.async_update_entry(
                    entry,
                    data={**entry.data, API_KEY: user_input[API_KEY]},
                )
                await self.hass.config_entries.async_reload(entry.entry_id)
                return self.async_abort(reason="reauth_successful")
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(
                {
                    vol.Required(API_KEY): selector.TextSelector(
                        selector.TextSelectorConfig(
                            type=selector.TextSelectorType.PASSWORD,
                        ),
                    ),
                },
            ),
            errors=errors,
        )

    async def _async_validate(self, api_key: str, metering_point_id: str) -> None:
        api = GlitreApi(
            session=async_get_clientsession(self.hass),
            api_key=api_key,
            metering_point_id=metering_point_id,
        )
        await api.async_get_tariff()

    @staticmethod
    def _user_schema(user_input: dict[str, Any] | None) -> vol.Schema:
        metering_point = (user_input or {}).get(METERING_POINT_ID, vol.UNDEFINED)
        return vol.Schema(
            {
                vol.Required(API_KEY): selector.TextSelector(
                    selector.TextSelectorConfig(
                        type=selector.TextSelectorType.PASSWORD,
                    ),
                ),
                vol.Required(
                    METERING_POINT_ID,
                    default=metering_point,
                ): selector.TextSelector(
                    selector.TextSelectorConfig(
                        type=selector.TextSelectorType.TEXT,
                    ),
                ),
            },
        )
