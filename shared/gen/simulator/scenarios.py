"""Cenários de falha dirigidos no simulador (ADR 021).

Permitem injetar falhas sistêmicas com alvo e janela de tempo sem alterar o modelo nem regerar o
histórico:
  1. Restaurante sem resposta (`UnresponsiveRestaurantScenario`): ignora todos os atendimentos
     (rejeição por tempo de análise) e recebe demanda direcionada (~1 pedido a cada 2 minutos).
  2. Cidade sem motoristas (`CityNoDriversScenario`): para de abrir novos turnos na cidade alvo.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

DEFAULT_DIRECTED_INTERVAL_SECONDS = 120.0


@dataclass(frozen=True)
class UnresponsiveRestaurantScenario:
    restaurant_id: int
    start: datetime
    end: datetime | None = None
    interval_seconds: float = DEFAULT_DIRECTED_INTERVAL_SECONDS

    def is_active(self, at: datetime) -> bool:
        return at >= self.start and (self.end is None or at < self.end)


@dataclass(frozen=True)
class CityNoDriversScenario:
    city_id: int
    start: datetime
    end: datetime | None = None

    def is_active(self, at: datetime) -> bool:
        return at >= self.start and (self.end is None or at < self.end)


@dataclass(frozen=True)
class FaultScenarios:
    unresponsive_restaurants: tuple[UnresponsiveRestaurantScenario, ...] = ()
    city_no_drivers: tuple[CityNoDriversScenario, ...] = ()

    @property
    def is_empty(self) -> bool:
        return not self.unresponsive_restaurants and not self.city_no_drivers

    def restaurant_ignores(self, restaurant_id: int, at: datetime) -> bool:
        return any(
            s.restaurant_id == restaurant_id and s.is_active(at)
            for s in self.unresponsive_restaurants
        )

    def city_blocks_shifts(self, city_id: int, at: datetime) -> bool:
        return any(s.city_id == city_id and s.is_active(at) for s in self.city_no_drivers)


def build_fault_scenarios(
    *,
    default_start: datetime,
    fail_restaurant_id: int | None = None,
    fail_restaurant_start: datetime | None = None,
    fail_restaurant_duration_min: float | None = None,
    fail_restaurant_interval_sec: float | None = None,
    fail_city_id: int | None = None,
    fail_city_start: datetime | None = None,
    fail_city_duration_min: float | None = None,
) -> FaultScenarios:
    """Monta e valida `FaultScenarios` a partir dos parâmetros do CLI."""
    if fail_restaurant_id is None and any(
        v is not None
        for v in (fail_restaurant_start, fail_restaurant_duration_min, fail_restaurant_interval_sec)
    ):
        raise ValueError(
            "parâmetros de falha de restaurante exigem --fail-restaurant-id"
        )
    if fail_city_id is None and any(
        v is not None for v in (fail_city_start, fail_city_duration_min)
    ):
        raise ValueError("parâmetros de falha de cidade exigem --fail-city-id")

    unresponsive: list[UnresponsiveRestaurantScenario] = []
    if fail_restaurant_id is not None:
        r_start = fail_restaurant_start or default_start
        r_end = (
            r_start + timedelta(minutes=fail_restaurant_duration_min)
            if fail_restaurant_duration_min is not None
            else None
        )
        interval = (
            DEFAULT_DIRECTED_INTERVAL_SECONDS
            if fail_restaurant_interval_sec is None
            else fail_restaurant_interval_sec
        )
        unresponsive.append(
            UnresponsiveRestaurantScenario(
                restaurant_id=fail_restaurant_id,
                start=r_start,
                end=r_end,
                interval_seconds=interval,
            )
        )

    no_drivers: list[CityNoDriversScenario] = []
    if fail_city_id is not None:
        c_start = fail_city_start or default_start
        c_end = (
            c_start + timedelta(minutes=fail_city_duration_min)
            if fail_city_duration_min is not None
            else None
        )
        no_drivers.append(
            CityNoDriversScenario(city_id=fail_city_id, start=c_start, end=c_end)
        )

    return FaultScenarios(
        unresponsive_restaurants=tuple(unresponsive),
        city_no_drivers=tuple(no_drivers),
    )
