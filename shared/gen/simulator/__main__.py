"""CLI do simulador: python -m simulator run (F5.3, passo 10).

Histórico simulado de `clock.backfill_days` dias e depois tempo real, no mesmo laço. Ctrl-C para
limpo; ligar de novo retoma pelo estado do banco.
"""

from __future__ import annotations

import argparse
import logging
from datetime import datetime

from simulator.clock import wall_now
from simulator.db import Settings, connect_mongo, connect_oracle, connect_postgres
from simulator.engine import (
    bootstrap,
    build_context,
    initial_start,
    partial_run_error,
    recover,
    restock_coverage_error,
    resume_point,
    run,
)
from simulator.params import load_parameters
from simulator.reference import DatabaseLoader
from simulator.scenarios import build_fault_scenarios

log = logging.getLogger("simulator")


def positive_int(value: str) -> int:
    """Argumento inteiro >= 1: --days 0 ou negativo geraria início no futuro."""
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("precisa ser um inteiro >= 1")
    return number


def positive_float(value: str) -> float:
    """Argumento float > 0 para durações e intervalos de cenários dirigidos."""
    number = float(value)
    if number <= 0:
        raise argparse.ArgumentTypeError("precisa ser um número > 0")
    return number


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m simulator", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    runner = sub.add_parser("run", help="roda o histórico e depois o tempo real")
    runner.add_argument("--until", type=datetime.fromisoformat, help="para neste instante simulado")
    runner.add_argument("--max-events", type=int, help="para depois de N ações")
    runner.add_argument("--seed", type=int, help="semente do sorteio (reprodutível)")
    runner.add_argument(
        "--days",
        type=positive_int,
        help="dias de histórico (sobrepõe clock.backfill_days; só vale na primeira execução)",
    )
    # Cenário A (ADR 021): restaurante sem resposta + demanda direcionada (~1 pedido / 2 min)
    runner.add_argument(
        "--fail-restaurant-id",
        type=positive_int,
        help="ID do restaurante que ignora todos os atendimentos (ADR 021)",
    )
    runner.add_argument(
        "--fail-restaurant-start",
        type=datetime.fromisoformat,
        help="início ISO da falha do restaurante (padrão: início da execução)",
    )
    runner.add_argument(
        "--fail-restaurant-duration-min",
        type=positive_float,
        help="duração em minutos da falha do restaurante (opcional; sem fim se omitido)",
    )
    runner.add_argument(
        "--fail-restaurant-interval-sec",
        type=positive_float,
        help="intervalo médio em segundos dos pedidos direcionados ao restaurante (padrão: 120)",
    )
    # Cenário B (ADR 021): cidade para de abrir novos turnos de motoristas
    runner.add_argument(
        "--fail-city-id",
        type=positive_int,
        help="ID da cidade que para de abrir novos turnos de motoristas (ADR 021)",
    )
    runner.add_argument(
        "--fail-city-start",
        type=datetime.fromisoformat,
        help="início ISO da falha da cidade (padrão: início da execução)",
    )
    runner.add_argument(
        "--fail-city-duration-min",
        type=positive_float,
        help="duração em minutos da falha da cidade (opcional; sem fim se omitido)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )

    params = load_parameters()
    settings = Settings.load()
    salts = settings.tracking_salts()
    with (
        connect_postgres(settings) as pg,
        connect_oracle(settings) as ora,
        connect_mongo(settings) as mongo,
    ):
        # Dado sintético e retomada pelo estado do banco: relaxa só a durabilidade do último
        # instante antes de uma queda (cada transação segue atômica). O fsync por commit no HDD
        # da D: custava mais da metade do tempo de cada ação.
        pg.execute("SET synchronous_commit = off")
        resumed = resume_point(pg)
        row = pg.execute("SELECT EXISTS (SELECT 1 FROM orders)").fetchone()
        has_orders = bool(row and row[0])
        start = initial_start(
            params, wall_now(), days=args.days, resumed=resumed, has_orders=has_orders
        )
        if has_orders and args.days is not None:
            log.warning("--days ignorado: já há pedidos e a execução retoma do último evento")
        if not has_orders:
            row = pg.execute(
                "SELECT min(occurred_at) FROM stock_movements WHERE movement_type = 'restock'"
            ).fetchone()
            first_restock = row[0] if row else None
            problem = partial_run_error(resumed, first_restock) or restock_coverage_error(
                start, first_restock
            )
            if problem:
                log.error(problem)
                return 2
        try:
            scenarios = build_fault_scenarios(
                default_start=start,
                fail_restaurant_id=args.fail_restaurant_id,
                fail_restaurant_start=args.fail_restaurant_start,
                fail_restaurant_duration_min=args.fail_restaurant_duration_min,
                fail_restaurant_interval_sec=args.fail_restaurant_interval_sec,
                fail_city_id=args.fail_city_id,
                fail_city_start=args.fail_city_start,
                fail_city_duration_min=args.fail_city_duration_min,
            )
        except ValueError as exc:
            parser.error(str(exc))
        ctx = build_context(
            pg,
            DatabaseLoader(pg, ora, mongo),
            params,
            start=start,
            seed=args.seed,
            salts=salts,
            scenarios=scenarios,
        )
        if not scenarios.is_empty:
            log.info("cenários de falha ativos (ADR 021): %s", scenarios)
        log.info("%s em %s", "retomando" if has_orders else "começando", start)
        bootstrap(ctx)
        if has_orders:
            recover(ctx)
        try:
            done = run(ctx, until=args.until, max_events=args.max_events)
        except KeyboardInterrupt:
            ctx.clock.stop()
            done = -1
            log.info("parada pedida; o estado no banco está consistente (uma transação por ação)")
        log.info("fim em %s (%d ações)", ctx.now, done)
        for name, count in sorted(ctx.stats.items()):
            log.info("  %s: %d", name, count)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
