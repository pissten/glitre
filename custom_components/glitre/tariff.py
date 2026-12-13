"""Tolk svar fra Glitre Nett sitt nettleie-API.

Modulen har ingen Home Assistant-avhengigheter, så den kan testes alene.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

OSLO = ZoneInfo("Europe/Oslo")
_MPID_MIN_DIGITS = 16
_MPID_MAX_DIGITS = 18


class GlitreError(Exception):
    """Feil mot Glitre Nett."""


class GlitreAuthError(GlitreError):
    """API-nøkkelen ble avvist."""


class GlitreConnectionError(GlitreError):
    """Fikk ikke kontakt med API-et."""


class GlitreNotFoundError(GlitreError):
    """Denne adressen har ikke endepunktet."""


class GlitreMeteringPointError(GlitreError):
    """Målepunktet ble ikke godtatt."""


class GlitreResponseError(GlitreError):
    """Svaret kunne ikke tolkes."""


def normalize_metering_point_id(value: str) -> str:
    """Fjern mellomrom og bindestrek, og krev 16–18 siffer."""
    compact = "".join(character for character in value if character.isdigit())
    raw = "".join(
        character for character in value if not character.isspace() and character != "-"
    )
    if raw != compact or not _MPID_MIN_DIGITS <= len(compact) <= _MPID_MAX_DIGITS:
        raise GlitreMeteringPointError
    return compact


@dataclass(frozen=True, slots=True)
class HourPrice:
    """Energiledd for én time."""

    start: datetime
    end: datetime
    energy_nok_per_kwh: float
    level: str | None


@dataclass(frozen=True, slots=True)
class CapacityStep:
    """Ett trinn i kapasitetsleddet."""

    level_id: str
    value_min: float | None
    value_max: float | None
    monthly_nok: float
    unit: str | None
    info: str | None

    def label(self) -> str:
        """Tekst som «0–2 kWh/h»."""
        unit = self.unit or "kWh/h"
        if self.value_min is None and self.value_max is None:
            return self.info or "Fast månedlig pris"
        low = 0 if self.value_min is None else self.value_min
        if self.value_max is None:
            return f"over {_format_number(low)} {unit}"
        return f"{_format_number(low)}–{_format_number(self.value_max)} {unit}"

    def as_dict(self) -> dict[str, float | str | None]:
        """Attributt-vennlig utgave av trinnet."""
        return {
            "label": self.label(),
            "monthly_nok": self.monthly_nok,
            "value_min": self.value_min,
            "value_max": self.value_max,
        }


@dataclass(frozen=True, slots=True)
class GlitreTariff:
    """Prisene vi viser i Home Assistant."""

    metering_point_id: str
    title: str | None
    hours: tuple[HourPrice, ...]
    steps: tuple[CapacityStep, ...]
    current_level_id: str | None
    source_host: str = ""

    def hour_at(self, moment: datetime) -> HourPrice | None:
        """Finn timen som gjelder akkurat nå."""
        aware = moment if moment.tzinfo is not None else moment.replace(tzinfo=OSLO)
        for hour in self.hours:
            if hour.start <= aware < hour.end:
                return hour
        return None

    def current_step(self) -> CapacityStep | None:
        """Kapasitetstrinnet API-et sier målepunktet ligger på."""
        if self.current_level_id is None:
            return None
        for step in self.steps:
            if step.level_id == self.current_level_id:
                return step
        return None


def parse_tariff(
    payload: dict[str, Any],
    metering_point_id: str,
    *,
    extra_payload: dict[str, Any] | None = None,
    moment: datetime | None = None,
) -> GlitreTariff:
    """Les energiledd og kapasitetstrinn ut av et API-svar."""
    when = moment or datetime.now(OSLO)
    collection = _collection(payload)
    grid = collection["gridTariff"]
    hours = _hours(grid)
    if extra_payload is not None:
        try:
            extra_grid = _collection(extra_payload)["gridTariff"]
        except GlitreResponseError:
            extra_grid = None
        if isinstance(extra_grid, dict):
            hours = _merge_hours(hours, _hours(extra_grid))
    if not hours:
        raise GlitreResponseError
    fixed_price_id, level_id = _current_level(collection)
    steps = _steps(grid, when, fixed_price_id)
    title = None
    tariff_type = grid.get("tariffType")
    if isinstance(tariff_type, dict):
        raw_title = tariff_type.get("title")
        if isinstance(raw_title, str) and raw_title.strip():
            title = raw_title.strip()
    return GlitreTariff(
        metering_point_id=metering_point_id,
        title=title,
        hours=hours,
        steps=steps,
        current_level_id=level_id,
    )


def _collection(payload: dict[str, Any]) -> dict[str, Any]:
    collections = payload.get("gridTariffCollections")
    if not isinstance(collections, list) or not collections:
        raise GlitreResponseError
    first = collections[0]
    if not isinstance(first, dict) or not isinstance(first.get("gridTariff"), dict):
        raise GlitreResponseError
    return first


def _hours(grid: dict[str, Any]) -> tuple[HourPrice, ...]:
    tariff_price = grid.get("tariffPrice")
    if not isinstance(tariff_price, dict):
        return ()
    raw_hours = tariff_price.get("hours")
    if not isinstance(raw_hours, list):
        return ()
    levels = _energy_levels(tariff_price.get("priceInfo"))
    parsed: list[HourPrice] = []
    for item in raw_hours:
        if not isinstance(item, dict):
            continue
        start_raw = item.get("startTime")
        energy = item.get("energyPrice")
        if not isinstance(start_raw, str) or not isinstance(energy, dict):
            continue
        total = energy.get("total")
        if not isinstance(total, int | float):
            continue
        start = _parse_dt(start_raw)
        end_raw = item.get("expiredAt")
        end = (
            _parse_dt(end_raw)
            if isinstance(end_raw, str)
            else start + timedelta(hours=1)
        )
        price_id = energy.get("id")
        level = levels.get(price_id) if isinstance(price_id, str) else None
        parsed.append(
            HourPrice(
                start=start,
                end=end,
                energy_nok_per_kwh=float(total),
                level=level,
            )
        )
    parsed.sort(key=lambda hour: hour.start)
    return tuple(parsed)


def _merge_hours(
    primary: tuple[HourPrice, ...],
    extra: tuple[HourPrice, ...],
) -> tuple[HourPrice, ...]:
    by_start = {hour.start: hour for hour in primary}
    for hour in extra:
        by_start[hour.start] = hour
    return tuple(sorted(by_start.values(), key=lambda hour: hour.start))


def _energy_levels(price_info: Any) -> dict[str, str]:
    if not isinstance(price_info, dict):
        return {}
    raw = price_info.get("energyPrices")
    if not isinstance(raw, list):
        return {}
    levels: dict[str, str] = {}
    for item in raw:
        if not isinstance(item, dict):
            continue
        price_id = item.get("id")
        level = item.get("level")
        if isinstance(price_id, str) and isinstance(level, str) and level.strip():
            levels[price_id] = level.strip()
    return levels


def _current_level(collection: dict[str, Any]) -> tuple[str | None, str | None]:
    groups = collection.get("meteringPointsAndPriceLevels")
    if not isinstance(groups, list):
        return None, None
    for group in groups:
        if not isinstance(group, dict):
            continue
        current = group.get("currentFixedPriceLevel")
        if not isinstance(current, dict):
            continue
        fixed_id = current.get("id")
        level_id = current.get("levelId")
        return (
            fixed_id if isinstance(fixed_id, str) and fixed_id else None,
            level_id if isinstance(level_id, str) and level_id else None,
        )
    return None, None


def _steps(
    grid: dict[str, Any],
    moment: datetime,
    fixed_price_id: str | None,
) -> tuple[CapacityStep, ...]:
    tariff_price = grid.get("tariffPrice")
    if not isinstance(tariff_price, dict):
        return ()
    price_info = tariff_price.get("priceInfo")
    if not isinstance(price_info, dict):
        return ()
    fixed_prices = price_info.get("fixedPrices")
    if not isinstance(fixed_prices, list):
        return ()
    selected = _select_fixed_price(fixed_prices, moment, fixed_price_id)
    if selected is None:
        return ()
    raw_levels = selected.get("priceLevels")
    if not isinstance(raw_levels, list):
        return ()
    steps: list[CapacityStep] = []
    for item in raw_levels:
        if not isinstance(item, dict):
            continue
        monthly = item.get("monthlyTotal")
        level_id = item.get("id")
        if not isinstance(monthly, int | float) or not isinstance(level_id, str):
            continue
        unit = item.get("valueUnitOfMeasure")
        info = item.get("levelInfo")
        steps.append(
            CapacityStep(
                level_id=level_id,
                value_min=_optional_float(item.get("valueMin")),
                value_max=_optional_float(item.get("valueMax")),
                monthly_nok=float(monthly),
                unit=unit if isinstance(unit, str) and unit.strip() else None,
                info=info if isinstance(info, str) and info.strip() else None,
            )
        )
    steps.sort(key=lambda step: (step.value_min is None, step.value_min or 0))
    return tuple(steps)


def _select_fixed_price(
    fixed_prices: list[Any],
    moment: datetime,
    fixed_price_id: str | None,
) -> dict[str, Any] | None:
    typed = [item for item in fixed_prices if isinstance(item, dict)]
    if fixed_price_id is not None:
        for item in typed:
            if item.get("id") == fixed_price_id:
                return item
    active: list[dict[str, Any]] = []
    for item in typed:
        start = _optional_dt(item.get("startDate"))
        end = _optional_dt(item.get("endDate"))
        if start is not None and moment < start:
            continue
        if end is not None and moment >= end:
            continue
        active.append(item)
    if active:
        return active[0]
    if typed:
        return typed[-1]
    return None


def _optional_float(value: Any) -> float | None:
    if isinstance(value, int | float):
        return float(value)
    return None


def _optional_dt(value: Any) -> datetime | None:
    if isinstance(value, str) and value.strip():
        return _parse_dt(value)
    return None


def _parse_dt(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=OSLO)
    return parsed


def _format_number(number: float) -> str:
    if number.is_integer():
        return str(int(number))
    return f"{number:g}"
