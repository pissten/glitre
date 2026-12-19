"""HTTP-klient mot Glitre Nett sitt nettleie-API."""

from __future__ import annotations

import json
from json import JSONDecodeError
from typing import TYPE_CHECKING, Any
from urllib.parse import urlparse

from aiohttp import ClientError, ClientTimeout

from .const import API_URLS, LOGGER
from .tariff import (
    GlitreAuthError,
    GlitreConnectionError,
    GlitreError,
    GlitreMeteringPointError,
    GlitreNotFoundError,
    GlitreResponseError,
    GlitreTariff,
    parse_tariff,
)

if TYPE_CHECKING:
    from aiohttp import ClientSession

_TIMEOUT = ClientTimeout(total=30)
_STATUS_BAD_REQUEST = 400
_STATUS_UNAUTHORIZED = 401
_STATUS_FORBIDDEN = 403
_STATUS_NOT_FOUND = 404


class GlitreApi:
    """Henter dagens og morgendagens nettleie for ett målepunkt."""

    def __init__(
        self,
        session: ClientSession,
        api_key: str,
        metering_point_id: str,
    ) -> None:
        """Lagre økt og nøkkel. Nøkkelen logges aldri."""
        self._session = session
        self._api_key = api_key
        self._metering_point_id = metering_point_id
        self._url: str | None = None

    async def async_get_tariff(self) -> GlitreTariff:
        """Hent priser. Morgendagen er valgfri til den er publisert."""
        today = await self._post_range("today")
        tomorrow: dict[str, Any] | None
        try:
            tomorrow = await self._post_range("tomorrow")
        except GlitreMeteringPointError:
            tomorrow = None
        except GlitreError:
            LOGGER.debug("Morgendagens nettleie er ikke klar ennå")
            tomorrow = None
        tariff = parse_tariff(
            today,
            self._metering_point_id,
            extra_payload=tomorrow,
        )
        host = urlparse(self._url or "").netloc
        return GlitreTariff(
            metering_point_id=tariff.metering_point_id,
            title=tariff.title,
            hours=tariff.hours,
            steps=tariff.steps,
            current_level_id=tariff.current_level_id,
            source_host=host,
        )

    async def _post_range(self, tariff_range: str) -> dict[str, Any]:
        order = (
            [self._url, *[url for url in API_URLS if url != self._url]]
            if self._url is not None
            else list(API_URLS)
        )
        errors: list[GlitreError] = []
        for url in order:
            try:
                payload = await self._request(url, tariff_range)
            except GlitreError as err:
                errors.append(err)
                continue
            else:
                self._url = url
                LOGGER.debug("Nettleie hentet fra %s", urlparse(url).netloc)
                return payload
        if any(isinstance(err, GlitreMeteringPointError) for err in errors):
            raise GlitreMeteringPointError
        if any(isinstance(err, GlitreAuthError) for err in errors):
            raise GlitreAuthError
        if any(isinstance(err, GlitreResponseError) for err in errors):
            raise GlitreResponseError
        raise GlitreConnectionError

    async def _request(self, url: str, tariff_range: str) -> dict[str, Any]:
        headers = {
            "X-API-Key": self._api_key,
            "Accept": "application/json",
            "User-Agent": "homeassistant-glitre/0.2.3",
        }
        body = {
            "range": tariff_range,
            "meteringPointIds": [self._metering_point_id],
        }
        try:
            async with self._session.post(
                url,
                headers=headers,
                json=body,
                timeout=_TIMEOUT,
            ) as response:
                text = await response.text()
                status = response.status
        except TimeoutError as err:
            raise GlitreConnectionError from err
        except ClientError as err:
            raise GlitreConnectionError from err
        if status in {_STATUS_UNAUTHORIZED, _STATUS_FORBIDDEN}:
            raise GlitreAuthError
        if status == _STATUS_NOT_FOUND:
            raise GlitreNotFoundError
        if status >= _STATUS_BAD_REQUEST:
            raise GlitreResponseError
        try:
            payload = json.loads(text)
        except JSONDecodeError as err:
            raise GlitreResponseError from err
        if not isinstance(payload, dict):
            raise GlitreResponseError
        collections = payload.get("gridTariffCollections")
        if not isinstance(collections, list) or not collections:
            raise GlitreMeteringPointError
        return payload
