"""Henter og holder på nettleien."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN, LOGGER, UPDATE_INTERVAL
from .tariff import (
    GlitreAuthError,
    GlitreConnectionError,
    GlitreMeteringPointError,
    GlitreResponseError,
    GlitreTariff,
)

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

    from .api import GlitreApi


class GlitreCoordinator(DataUpdateCoordinator[GlitreTariff]):
    """Poller API-et noen ganger i døgnet. Timebytte skjer lokalt."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        api: GlitreApi,
    ) -> None:
        """Koble koordinatoren til konfigurasjonen."""
        super().__init__(
            hass,
            LOGGER,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
            config_entry=entry,
        )
        self.api = api

    async def _async_update_data(self) -> GlitreTariff:
        """Hent ny nettleie, eller si ifra om nøkkelen er død."""
        try:
            return await self.api.async_get_tariff()
        except GlitreAuthError as err:
            message = "API-nøkkelen ble avvist"
            raise ConfigEntryAuthFailed(message) from err
        except GlitreMeteringPointError as err:
            message = "Målepunktet ble ikke funnet"
            raise UpdateFailed(message) from err
        except GlitreResponseError as err:
            message = "Uventet svar fra Glitre Nett"
            raise UpdateFailed(message) from err
        except GlitreConnectionError as err:
            message = "Fikk ikke kontakt med Glitre Nett"
            raise UpdateFailed(message) from err
