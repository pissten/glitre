"""Konstanter for Glitre Nett."""

from __future__ import annotations

from datetime import timedelta
from logging import Logger, getLogger

DOMAIN = "glitre"
API_KEY = "api_key"
METERING_POINT_ID = "metering_point_id"
ATTRIBUTION = "Glitre Nett"
UPDATE_INTERVAL = timedelta(hours=6)

LOGGER: Logger = getLogger(__package__)

# Offisiell adresse fra Glitre Nett, deretter den eldre gatewayen.
API_URLS: tuple[str, ...] = (
    "https://api.aenergi.no/Glitrenett/gridtariff/api/1/tariffquery/meteringpointsgridtariffs",
    "https://apigw.glitreenergi-nett.no/api/nettleie-for-styring/api/1/tariffquery/meteringpointsgridtariffs",
)
