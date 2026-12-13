"""Glitre Nett: energiledd og kapasitetsledd i Home Assistant."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.const import Platform
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_change

from .api import GlitreApi
from .const import API_KEY, METERING_POINT_ID
from .coordinator import GlitreCoordinator

if TYPE_CHECKING:
    from datetime import datetime

    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

PLATFORMS: list[Platform] = [Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Sett opp ett målepunkt."""
    api = GlitreApi(
        session=async_get_clientsession(hass),
        api_key=entry.data[API_KEY],
        metering_point_id=entry.data[METERING_POINT_ID],
    )
    coordinator = GlitreCoordinator(hass, entry, api)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    @callback
    def _roll_hour(_now: datetime) -> None:
        coordinator.async_update_listeners()

    entry.async_on_unload(
        async_track_time_change(hass, _roll_hour, minute=0, second=10)
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Fjern målepunktet."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
