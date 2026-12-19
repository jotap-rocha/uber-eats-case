"""Testes unitários dos cenários de falha dirigidos no simulador (ADR 021, Task 18)."""

from __future__ import annotations

import argparse
import itertools
from datetime import datetime, time, timedelta
from decimal import Decimal
from typing import Any, Self

import pytest
from simulator.__main__ import build_parser, positive_float
from simulator.clock import SimClock
from simulator.engine import bootstrap, build_context
from simulator.fleet import open_shift, shift_tick
from simulator.geo import Point
from simulator.kitchen import schedule_analysis
from simulator.params import load_parameters
from simulator.purchase import directed_purchase_tick
from simulator.reference import (
    CustomerRef,
    DriverRef,
    ProductRef,
    Reference,
    RestaurantRef,
)
from simulator.scenarios import (
    CityNoDriversScenario,
    FaultScenarios,
    UnresponsiveRestaurantScenario,
    build_fault_scenarios,
)

BASE_TIME = datetime(2026, 11, 12, 12, 0, 0)


class _StubCursor:
    def __init__(self, rows: list[tuple[Any, ...]] | None = None) -> None:
        self._rows = rows or []
        self.executed: list[str] = []

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def execute(self, sql: str, params: object = None) -> _StubCursor:
        self.executed.append(sql)
        return self

    def fetchall(self) -> list[tuple[Any, ...]]:
        return list(self._rows)

    def fetchone(self) -> tuple[Any, ...] | None:
        return self._rows[0] if self._rows else None


class _StubPg:
    def __init__(self, rows: list[tuple[Any, ...]] | None = None) -> None:
        self.cur = _StubCursor(rows)

    def cursor(self) -> _StubCursor:
        return self.cur


class _StubLoader:
    def __init__(self, ref: Reference) -> None:
        self._ref = ref

    def load(self) -> Reference:
        return self._ref


def _sample_reference() -> Reference:
    window = ((time(0, 0), time(23, 59)),)
    prod_a = ProductRef(101, "Prato A", Decimal("30.00"), 15, ((1, Decimal(1)),))
    prod_b = ProductRef(201, "Prato B", Decimal("25.00"), 15, ((2, Decimal(1)),))
    r1 = RestaurantRef(10, 1, Point(-23.55, -46.63), window, (prod_a,))
    r2 = RestaurantRef(20, 2, Point(-22.90, -43.17), window, (prod_b,))
    c1 = CustomerRef(1, 1, "Rua A", Point(-23.56, -46.64), datetime(2025, 1, 1))
    c2 = CustomerRef(2, 2, "Rua B", Point(-22.91, -43.18), datetime(2025, 1, 1))
    d1 = DriverRef(1, 1, datetime(2025, 1, 1))
    d2 = DriverRef(2, 1, datetime(2025, 1, 1))
    d3 = DriverRef(3, 2, datetime(2025, 1, 1))
    d4 = DriverRef(4, 2, datetime(2025, 1, 1))
    return Reference(
        customers={1: c1, 2: c2},
        drivers={1: d1, 2: d2, 3: d3, 4: d4},
        restaurants={10: r1, 20: r2},
    )


def _make_ctx(
    scenarios: FaultScenarios | None = None,
    *,
    now: datetime = BASE_TIME,
    seed: int = 42,
    pg: Any = None,
) -> Any:
    return build_context(
        pg or _StubPg(),
        _StubLoader(_sample_reference()),
        load_parameters(),
        start=now,
        seed=seed,
        salts=("salt-o", "salt-p"),
        clock=SimClock(now, sleep=lambda _s: None),
        scenarios=scenarios,
    )


# --- CLI e validação -------------------------------------------------------------------------


def test_build_fault_scenarios_vazio_por_padrao() -> None:
    sc = build_fault_scenarios(default_start=BASE_TIME)
    assert sc.is_empty
    assert not sc.restaurant_ignores(10, BASE_TIME)
    assert not sc.city_blocks_shifts(1, BASE_TIME)


def test_cli_parse_ambos_cenarios() -> None:
    parser = build_parser()
    args = parser.parse_args(
        [
            "run",
            "--fail-restaurant-id",
            "10",
            "--fail-restaurant-start",
            "2026-11-12T12:00:00",
            "--fail-restaurant-duration-min",
            "30",
            "--fail-restaurant-interval-sec",
            "120",
            "--fail-city-id",
            "2",
            "--fail-city-start",
            "2026-11-12T12:15:00",
            "--fail-city-duration-min",
            "45",
        ]
    )
    sc = build_fault_scenarios(
        default_start=BASE_TIME,
        fail_restaurant_id=args.fail_restaurant_id,
        fail_restaurant_start=args.fail_restaurant_start,
        fail_restaurant_duration_min=args.fail_restaurant_duration_min,
        fail_restaurant_interval_sec=args.fail_restaurant_interval_sec,
        fail_city_id=args.fail_city_id,
        fail_city_start=args.fail_city_start,
        fail_city_duration_min=args.fail_city_duration_min,
    )
    assert len(sc.unresponsive_restaurants) == 1
    r = sc.unresponsive_restaurants[0]
    assert r.restaurant_id == 10
    assert r.start == BASE_TIME
    assert r.end == BASE_TIME + timedelta(minutes=30)
    assert r.interval_seconds == 120.0

    assert len(sc.city_no_drivers) == 1
    c = sc.city_no_drivers[0]
    assert c.city_id == 2
    assert c.start == BASE_TIME + timedelta(minutes=15)
    assert c.end == BASE_TIME + timedelta(minutes=60)


def test_parametros_sem_id_falham() -> None:
    with pytest.raises(ValueError, match="--fail-restaurant-id"):
        build_fault_scenarios(default_start=BASE_TIME, fail_restaurant_duration_min=10)
    with pytest.raises(ValueError, match="--fail-city-id"):
        build_fault_scenarios(default_start=BASE_TIME, fail_city_start=BASE_TIME)


@pytest.mark.parametrize("valor", ["0", "-1", "-0.5"])
def test_positive_float_recusa_zero_e_negativo(valor: str) -> None:
    with pytest.raises(argparse.ArgumentTypeError):
        positive_float(valor)


# --- Comportamento padrão inalterado ---------------------------------------------------------


def test_bootstrap_sem_cenario_nao_agenda_directed_purchase() -> None:
    ctx = _make_ctx(FaultScenarios())
    bootstrap(ctx)
    names: list[str] = []
    while ctx.agenda:
        names.append(ctx.agenda.pop().name)
    assert "directed_purchase" not in names
    assert names.count("purchase") == 2
    assert "shift_tick" in names
    assert "maintenance" in names


# --- Cenário A: restaurante sem resposta + ~1 pedido a cada 2 min ----------------------------


def test_restaurante_alvo_ignora_todos_atendimentos_na_janela() -> None:
    sc = FaultScenarios(
        unresponsive_restaurants=(
            UnresponsiveRestaurantScenario(
                restaurant_id=10,
                start=BASE_TIME,
                end=BASE_TIME + timedelta(minutes=20),
            ),
        )
    )
    ctx = _make_ctx(sc)
    # 20 atendimentos para o restaurante alvo dentro da janela -> TODOS agendam apenas auto_reject
    for ro_id in range(1, 21):
        ctx.pending.clear()
        schedule_analysis(ctx, ro_id, BASE_TIME + timedelta(minutes=5), restaurant_id=10)
        assert [t.name for t in ctx.pending] == ["auto_reject"]

    # Outro restaurante na mesma hora mantém comportamento normal (agenda respond ou cancel)
    non_auto_events = 0
    for ro_id in range(100, 130):
        ctx.pending.clear()
        schedule_analysis(ctx, ro_id, BASE_TIME + timedelta(minutes=5), restaurant_id=20)
        if any(t.name != "auto_reject" for t in ctx.pending):
            non_auto_events += 1
    assert non_auto_events > 0

    # Mesmo restaurante alvo FORA da janela volta ao comportamento normal
    non_auto_after = 0
    for ro_id in range(200, 230):
        ctx.pending.clear()
        schedule_analysis(ctx, ro_id, BASE_TIME + timedelta(minutes=25), restaurant_id=10)
        if any(t.name != "auto_reject" for t in ctx.pending):
            non_auto_after += 1
    assert non_auto_after > 0


def test_directed_purchase_cadencia_e_termino_na_janela(monkeypatch: pytest.MonkeyPatch) -> None:
    scenario = UnresponsiveRestaurantScenario(
        restaurant_id=10,
        start=BASE_TIME,
        end=BASE_TIME + timedelta(minutes=10),
        interval_seconds=120.0,
    )
    ctx = _make_ctx(FaultScenarios(unresponsive_restaurants=(scenario,)))
    called_at: list[datetime] = []

    def fake_directed_purchase(c: Any, restaurant_id: int) -> None:
        assert restaurant_id == 10
        called_at.append(c.now)

    monkeypatch.setattr("simulator.purchase.directed_purchase", fake_directed_purchase)

    # Executa a cadeia de directed_purchase_tick até acabar a janela de 10 minutos
    ctx.schedule(
        scenario.start,
        "directed_purchase",
        lambda: directed_purchase_tick(ctx, scenario),
        always=True,
    )
    while ctx.agenda:
        task = ctx.agenda.pop()
        ctx.clock.advance_to(task.at)
        task.run()

    # Em 10 min com intervalo médio de 120s (uniforme 90..150s), ocorrem ~5 disparos
    assert 4 <= len(called_at) <= 7
    assert all(scenario.start <= ts < scenario.end for ts in called_at)
    gaps = [(b - a).total_seconds() for a, b in itertools.pairwise(called_at)]
    assert all(90.0 <= g <= 150.0 for g in gaps)


# --- Cenário B: cidade para de abrir turnos --------------------------------------------------


def test_cidade_alvo_para_de_abrir_turnos_na_janela() -> None:
    sc = FaultScenarios(
        city_no_drivers=(
            CityNoDriversScenario(
                city_id=1,
                start=BASE_TIME,
                end=BASE_TIME + timedelta(hours=2),
            ),
        )
    )
    ctx = _make_ctx(sc, pg=_StubPg(rows=[]))
    shift_tick(ctx)

    scheduled_open_cities: list[int] = []
    while ctx.agenda:
        task = ctx.agenda.pop()
        if task.name == "open_shift":
            # partial(open_shift, ctx, driver_id, city_id)
            scheduled_open_cities.append(int(task.run.args[2]))  # type: ignore[attr-defined]

    assert 1 not in scheduled_open_cities
    assert 2 in scheduled_open_cities
    assert ctx.stats["skip:cenario_cidade_sem_turno"] == 1


def test_open_shift_bloqueado_se_executar_dentro_da_janela() -> None:
    sc = FaultScenarios(
        city_no_drivers=(
            CityNoDriversScenario(
                city_id=1,
                start=BASE_TIME,
                end=BASE_TIME + timedelta(hours=1),
            ),
        )
    )
    pg = _StubPg()
    ctx = _make_ctx(sc, now=BASE_TIME + timedelta(minutes=10), pg=pg)
    open_shift(ctx, driver_id=1, city_id=1)

    assert pg.cur.executed == []
    assert ctx.stats["skip:cenario_cidade_sem_turno"] == 1
