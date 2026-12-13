"""Tester tolkingen av nettleie-svaret uten Home Assistant."""

from __future__ import annotations

import importlib.util
import sys
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

if TYPE_CHECKING:
    from types import ModuleType

OSLO = ZoneInfo("Europe/Oslo")


def _tariff() -> ModuleType:
    path = (
        Path(__file__).resolve().parents[1]
        / "custom_components"
        / "glitre"
        / "tariff.py"
    )
    spec = importlib.util.spec_from_file_location("glitre_tariff", path)
    if spec is None or spec.loader is None:
        message = "Fant ikke tariff.py"
        raise RuntimeError(message)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


TARIFF = _tariff()


def _payload() -> dict:
    return {
        "gridTariffCollections": [
            {
                "gridTariff": {
                    "tariffType": {"title": "Nettleie privat"},
                    "tariffPrice": {
                        "hours": [
                            {
                                "startTime": "2026-12-13T00:00:00+01:00",
                                "expiredAt": "2026-12-13T06:00:00+01:00",
                                "energyPrice": {"id": "night", "total": 0.30},
                            },
                            {
                                "startTime": "2026-12-13T06:00:00+01:00",
                                "expiredAt": "2026-12-13T22:00:00+01:00",
                                "energyPrice": {"id": "day", "total": 0.45},
                            },
                        ],
                        "priceInfo": {
                            "energyPrices": [
                                {"id": "night", "level": "CHEAP"},
                                {"id": "day", "level": "NORMAL"},
                            ],
                            "fixedPrices": [
                                {
                                    "id": "fixed-dec",
                                    "startDate": "2026-12-01T00:00:00+01:00",
                                    "endDate": "2027-01-01T00:00:00+01:00",
                                    "priceLevels": [
                                        {
                                            "id": "step-1",
                                            "valueMin": 0,
                                            "valueMax": 2,
                                            "monthlyTotal": 165,
                                            "valueUnitOfMeasure": "kWh/h",
                                        },
                                        {
                                            "id": "step-2",
                                            "valueMin": 2,
                                            "valueMax": 5,
                                            "monthlyTotal": 270,
                                            "valueUnitOfMeasure": "kWh/h",
                                        },
                                    ],
                                }
                            ],
                        },
                    },
                },
                "meteringPointsAndPriceLevels": [
                    {
                        "currentFixedPriceLevel": {
                            "id": "fixed-dec",
                            "levelId": "step-2",
                        }
                    }
                ],
            }
        ]
    }


def test_current_hour_and_capacity_step() -> None:
    """Dagpris og trinn 2 skal gjelde en ettermiddag i desember."""
    parsed = TARIFF.parse_tariff(
        _payload(),
        "70705750001234567",
        moment=datetime(2026, 12, 13, 15, 0, tzinfo=OSLO),
    )
    hour = parsed.hour_at(datetime(2026, 12, 13, 15, 30, tzinfo=OSLO))
    assert hour is not None
    assert hour.energy_nok_per_kwh == 0.45
    assert hour.level == "NORMAL"
    night = parsed.hour_at(datetime(2026, 12, 13, 2, 0, tzinfo=OSLO))
    assert night is not None
    assert night.energy_nok_per_kwh == 0.30
    assert parsed.hour_at(datetime(2026, 12, 13, 6, 0, tzinfo=OSLO)) == hour
    step = parsed.current_step()
    assert step is not None
    assert step.monthly_nok == 270
    assert step.label() == "2–5 kWh/h"
    assert parsed.title == "Nettleie privat"


def test_tomorrow_hours_are_merged() -> None:
    """Timer fra morgendagens svar legges etter dagens."""
    tomorrow = {
        "gridTariffCollections": [
            {
                "gridTariff": {
                    "tariffPrice": {
                        "hours": [
                            {
                                "startTime": "2026-12-14T00:00:00+01:00",
                                "expiredAt": "2026-12-14T06:00:00+01:00",
                                "energyPrice": {"total": 0.33},
                            }
                        ]
                    }
                }
            }
        ]
    }
    parsed = TARIFF.parse_tariff(
        _payload(),
        "70705750001234567",
        extra_payload=tomorrow,
        moment=datetime(2026, 12, 13, 12, 0, tzinfo=OSLO),
    )
    assert len(parsed.hours) == 3
    assert parsed.hours[-1].energy_nok_per_kwh == 0.33


def test_unknown_capacity_step_stays_empty() -> None:
    """Uten levelId finnes trappen, men ikke et valgt trinn."""
    payload = _payload()
    payload["gridTariffCollections"][0]["meteringPointsAndPriceLevels"] = [
        {"currentFixedPriceLevel": {"id": "fixed-dec", "levelId": None}}
    ]
    parsed = TARIFF.parse_tariff(
        payload,
        "70705750001234567",
        moment=datetime(2026, 12, 13, 12, 0, tzinfo=OSLO),
    )
    assert parsed.current_step() is None
    assert len(parsed.steps) == 2


def test_metering_point_id_is_normalized() -> None:
    """Mellomrom og bindestrek godtas. Bokstaver gjør ikke det."""
    assert (
        TARIFF.normalize_metering_point_id("7070 5750 0012-34567")
        == "70705750001234567"
    )
    try:
        TARIFF.normalize_metering_point_id("ikke-et-mål")
    except TARIFF.GlitreMeteringPointError:
        return
    message = "Bokstaver skulle vært avvist"
    raise AssertionError(message)
