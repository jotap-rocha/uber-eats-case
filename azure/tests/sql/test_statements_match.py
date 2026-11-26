"""Task 15 / ac6: extratos de restaurante e de motorista conferem com a soma dos repasses.

O extrato é por dia de Brasília. A conferência é contra a origem (o que o teste carregou), não só contra o próprio fato.
Gate pesado (`pytest -m sqlserver`).
"""

from __future__ import annotations

from decimal import Decimal

import pymssql
import pytest
from dw_support import Scenario, estado_limpo, rows, scalar, world  # noqa: F401

pytestmark = [pytest.mark.sqlserver, pytest.mark.usefixtures("estado_limpo")]


def _montar(conn: pymssql.Connection) -> Scenario:
    s = Scenario(conn)
    world(s)  # dia 10/11: restaurante 11 recebe 20,00; motorista 41 recebe 4,50 + gorjeta 3,00
    s.add(
        "restaurants",
        restaurant_id=12,
        name="OUTRO-RESTAURANTE",
        cuisine_type="sushi",
        status="active",
        city_id=1,
    )
    s.add(
        "restaurant_payouts",
        restaurant_order_id=8002,
        restaurant_id=12,
        items_amount=30.0,
        commission_rate=0.2,
        commission_amount=6.0,
        payout_amount=24.0,
        due_at="2026-11-11T09:00:00.000000",
    )
    s.add(
        "restaurant_payouts",
        restaurant_order_id=8003,
        restaurant_id=11,
        items_amount=10.0,
        commission_rate=0.2,
        commission_amount=2.0,
        payout_amount=8.0,
        due_at="2026-11-11T10:00:00.000000",
    )
    s.add("deliveries", delivery_id=52, order_id=7001, status="delivered")
    s.add(
        "driver_payouts",
        delivery_id=52,
        driver_id=41,
        shift_id=1,
        delivery_fee_amount=10.0,
        driver_share_rate=0.6,
        payout_amount=6.0,
        due_at="2026-11-11T09:30:00.000000",
    )
    s.add("tips", delivery_id=52, driver_id=41, amount=2.0, paid_at="2026-11-11T09:30:00.000000")
    s.load_and_run()
    return s


def test_extrato_do_restaurante_confere_com_os_repasses(ctl_conn: pymssql.Connection) -> None:
    _montar(ctl_conn)

    extrato = {
        (r[0], r[1]): (r[2], r[3], r[4])
        for r in rows(
            ctl_conn,
            "SELECT restaurant_id, date_key, items_amount, commission_amount, payout_amount "
            "FROM dw.v_restaurant_statement",
        )
    }
    assert extrato == {
        (11, 20261110): (Decimal("25.00"), Decimal("5.00"), Decimal("20.00")),
        (11, 20261111): (Decimal("10.00"), Decimal("2.00"), Decimal("8.00")),
        (12, 20261111): (Decimal("30.00"), Decimal("6.00"), Decimal("24.00")),
    }
    # a soma dos extratos é a soma dos repasses (e a da origem: 20 + 24 + 8)
    assert scalar(ctl_conn, "SELECT SUM(payout_amount) FROM dw.v_restaurant_statement") == Decimal(
        "52.00"
    )
    assert scalar(ctl_conn, "SELECT SUM(payout_amount) FROM dw.fact_restaurant_payout") == Decimal(
        "52.00"
    )


def test_repasse_e_comissao_fecham_com_os_itens(ctl_conn: pymssql.Connection) -> None:
    """Itens - comissão = repasse, por restaurante e dia."""
    _montar(ctl_conn)

    quebrados = rows(
        ctl_conn,
        "SELECT restaurant_id, date_key FROM dw.v_restaurant_statement "
        "WHERE items_amount - commission_amount <> payout_amount",
    )
    assert quebrados == []


def test_extrato_do_motorista_soma_entrega_e_gorjeta(ctl_conn: pymssql.Connection) -> None:
    _montar(ctl_conn)

    extrato = {
        (r[0], r[1]): (r[2], r[3], r[4])
        for r in rows(
            ctl_conn,
            "SELECT driver_id, date_key, delivery_payout, tips, total_amount FROM dw.v_driver_statement",
        )
    }
    assert extrato == {
        (41, 20261110): (Decimal("4.50"), Decimal("3.00"), Decimal("7.50")),
        (41, 20261111): (Decimal("6.00"), Decimal("2.00"), Decimal("8.00")),
    }
    total_fatos = scalar(
        ctl_conn,
        "SELECT (SELECT SUM(payout_amount) FROM dw.fact_driver_payout) + (SELECT SUM(amount) FROM dw.fact_tip)",
    )
    assert (
        scalar(ctl_conn, "SELECT SUM(total_amount) FROM dw.v_driver_statement")
        == total_fatos
        == Decimal("15.50")
    )


def test_gorjeta_sem_repasse_no_dia_aparece_no_extrato(ctl_conn: pymssql.Connection) -> None:
    """FULL OUTER JOIN: um dia só com gorjeta não some do extrato do motorista."""
    s = Scenario(ctl_conn)
    world(s)
    s.add("tips", delivery_id=77, driver_id=41, amount=1.5, paid_at="2026-11-12T10:00:00.000000")
    s.load_and_run()

    dia12 = rows(
        ctl_conn,
        "SELECT delivery_payout, tips, total_amount FROM dw.v_driver_statement WHERE date_key = 20261112",
    )
    assert dia12 == [(Decimal("0.00"), Decimal("1.50"), Decimal("1.50"))]
