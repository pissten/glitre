"""Sensorer for energiledd og kapasitetsledd."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import ATTRIBUTION, DOMAIN, METERING_POINT_ID
from .coordinator import GlitreCoordinator

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from .tariff import GlitreTariff


async def async_setup_entry(
    _hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Legg til energiledd og kapasitetsledd."""
    coordinator: GlitreCoordinator = entry.runtime_data
    metering_point_id = entry.data[METERING_POINT_ID]
    async_add_entities(
        [
            GlitreEnergySensor(coordinator, metering_point_id),
            GlitreCapacitySensor(coordinator, metering_point_id),
        ]
    )


class GlitreSensor(CoordinatorEntity[GlitreCoordinator], SensorEntity):
    """Felles enhet for begge prisene."""

    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: GlitreCoordinator, metering_point_id: str) -> None:
        """Knytt sensoren til målepunktet."""
        super().__init__(coordinator)
        self._metering_point_id = metering_point_id
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, metering_point_id)},
            name=f"Glitre Nett {metering_point_id[-4:]}",
            manufacturer="Glitre Nett",
            configuration_url=(
                "https://www.glitrenett.no/kunde/nettleie-og-priser/api-for-nettleiepriser"
            ),
        )

    @property
    def available(self) -> bool:
        """Behold siste pris hvis et senere kall feiler."""
        return self.coordinator.data is not None

    @property
    def tariff(self) -> GlitreTariff:
        """Siste tolkede svar."""
        return self.coordinator.data


class GlitreEnergySensor(GlitreSensor):
    """Energiledd for timen vi er inne i, i kr/kWh inkl. mva."""

    _attr_translation_key = "energy_price"
    _attr_native_unit_of_measurement = "NOK/kWh"
    _attr_suggested_display_precision = 4
    _attr_icon = "mdi:flash"

    def __init__(self, coordinator: GlitreCoordinator, metering_point_id: str) -> None:
        """Unik id per målepunkt."""
        super().__init__(coordinator, metering_point_id)
        self._attr_unique_id = f"{metering_point_id}_energy"

    @property
    def native_value(self) -> float | None:
        """Prisen som gjelder nå."""
        hour = self.tariff.hour_at(dt_util.now())
        if hour is None:
            return None
        return hour.energy_nok_per_kwh

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Tariffnavn, nivå og timeprisene som er hentet."""
        hour = self.tariff.hour_at(dt_util.now())
        return {
            "tariff": self.tariff.title,
            "level": None if hour is None else hour.level,
            "source": self.tariff.source_host,
            "prices": [
                {
                    "start": item.start.isoformat(),
                    "price": item.energy_nok_per_kwh,
                    "level": item.level,
                }
                for item in self.tariff.hours
            ],
        }


class GlitreCapacitySensor(GlitreSensor):
    """Kapasitetsledd i kr/mnd for trinnet målepunktet ligger på."""

    _attr_translation_key = "capacity_price"
    _attr_native_unit_of_measurement = "NOK/mnd"
    _attr_suggested_display_precision = 2
    _attr_icon = "mdi:stairs"

    def __init__(self, coordinator: GlitreCoordinator, metering_point_id: str) -> None:
        """Unik id per målepunkt."""
        super().__init__(coordinator, metering_point_id)
        self._attr_unique_id = f"{metering_point_id}_capacity"

    @property
    def native_value(self) -> float | None:
        """Månedspris for gjeldende trinn, når API-et oppgir det."""
        step = self.tariff.current_step()
        if step is None:
            return None
        return step.monthly_nok

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Gjeldende trinn og hele trappen."""
        step = self.tariff.current_step()
        return {
            "tariff": self.tariff.title,
            "step": None if step is None else step.label(),
            "source": self.tariff.source_host,
            "steps": [item.as_dict() for item in self.tariff.steps],
        }
