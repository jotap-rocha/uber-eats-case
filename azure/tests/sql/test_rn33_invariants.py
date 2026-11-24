"""Task 15 / ac1: as invariantes da RN-33 passam como teste no `dw`.

Soma dos reembolsos <= valor pago; cancelamento de todos os atendimentos reembolsa exatamente o pago; reembolsado por
componente <= alocado; imposto é decomposição do bruto; a soma dos componentes é o total; e o resultado não depende da
ordem dos cancelamentos. Gate pesado (`pytest -m sqlserver`); só valores sentinela.
"""

from __future__ import annotations

import itertools

import pymssql
import pytest
from dw_support import Scenario, estado_limpo, rows, scalar, wipe, world  # noqa: F401

pytestmark = [pytest.mark.sqlserver, pytest.mark.usefixtures("estado_limpo")]

PAYMENT = 9001


def _rules(conn: pymssql.Connection) -> list[str]:
    return sorted(r[0] for r in rows(conn, "SELECT rule_name FROM dw.v_rn33_violations"))


def _refund(s: Scenario, refund_id: int, total: float, origin: str = "incident") -> None:
    s.add(
        "refunds",
        refund_id=refund_id,
        payment_id=PAYMENT,
        origin_type=origin,
        restaurant_order_id=8001 if origin == "restaurant_order" else None,
        incident_id=refund_id if origin == "incident" else None,
        delivery_id=None,
        total_amount=total,
        refunded_at="2026-11-10T13:00:00.000000",
    )


def test_compra_consistente_nao_viola_nada(ctl_conn: pymssql.Connection) -> None:
    s = Scenario(ctl_conn)
    world(s)
    s.load_and_run()

    assert _rules(ctl_conn) == []
    assert scalar(ctl_conn, "SELECT COUNT(*) FROM dw.fact_payment") == 1


def test_reembolso_dentro_do_pago_e_componente_dentro_do_alocado(
    ctl_conn: pymssql.Connection,
) -> None:
    s = Scenario(ctl_conn)
    world(s)
    _refund(s, 1, 10.0)
    s.add(
        "refund_components",
        refund_id=1,
        component_number=1,
        quantity=None,
        gross_amount=10.0,
        tax_amount=1.0,
    )
    s.load_and_run()

    assert _rules(ctl_conn) == []


def test_reembolso_acima_do_pago_e_violacao(ctl_conn: pymssql.Connection) -> None:
    s = Scenario(ctl_conn)
    world(s)
    _refund(s, 1, 20.0)
    _refund(s, 2, 20.0)  # 40,00 > 35,00 pagos
    s.load_and_run()

    assert _rules(ctl_conn) == ["refund_exceeds_paid"]


def test_cancelamento_de_todos_os_atendimentos_reembolsa_exatamente_o_pago(
    ctl_conn: pymssql.Connection,
) -> None:
    s = Scenario(ctl_conn)
    world(s)
    s.change(
        "restaurant_orders",
        {"restaurant_order_id": 8001},
        status="cancelled",
        end_reason="customer_request",
    )
    _refund(s, 1, 35.0, origin="restaurant_order")
    s.load_and_run()

    assert _rules(ctl_conn) == []


def test_cancelamento_total_com_reembolso_diferente_do_pago_e_violacao(
    ctl_conn: pymssql.Connection,
) -> None:
    s = Scenario(ctl_conn)
    world(s)
    s.change(
        "restaurant_orders",
        {"restaurant_order_id": 8001},
        status="cancelled",
        end_reason="customer_request",
    )
    _refund(s, 1, 34.99, origin="restaurant_order")  # 1 centavo a menos
    s.load_and_run()

    assert _rules(ctl_conn) == ["full_cancel_not_exact"]


def test_reembolsado_acumulado_do_componente_acima_do_alocado_e_violacao(
    ctl_conn: pymssql.Connection,
) -> None:
    s = Scenario(ctl_conn)
    world(s)
    _refund(s, 1, 25.0)
    s.add(
        "refund_components",
        refund_id=1,
        component_number=1,
        quantity=None,
        gross_amount=25.0,
        tax_amount=2.5,
    )
    s.load_and_run()  # componente 1 tem 20,00 alocados

    assert _rules(ctl_conn) == ["component_over_refunded"]


def test_imposto_nao_pode_exceder_o_bruto(ctl_conn: pymssql.Connection) -> None:
    s = Scenario(ctl_conn)
    world(s)
    s.change(
        "payment_components",
        {"payment_id": PAYMENT, "component_number": 1},
        gross_amount=20.0,
        tax_amount=25.0,
    )
    s.load_and_run()

    assert _rules(ctl_conn) == ["tax_exceeds_gross"]


def test_soma_dos_componentes_tem_de_ser_o_total_pago(ctl_conn: pymssql.Connection) -> None:
    s = Scenario(ctl_conn)
    world(s)
    s.change("payments", {"payment_id": PAYMENT}, total_amount=36.0)  # componentes somam 35,00
    s.load_and_run()

    assert _rules(ctl_conn) == ["components_not_total"]


def test_resultado_nao_depende_da_ordem_dos_cancelamentos(ctl_conn: pymssql.Connection) -> None:
    """Os três reembolsos chegam em lotes diferentes, em todas as ordens: o dw termina igual."""
    refunds = [(1, 5.0), (2, 7.5), (3, 10.0)]
    outcomes = set()
    for ordem in itertools.permutations(refunds):
        wipe(ctl_conn)
        origin: dict = {}
        base = Scenario(ctl_conn, origin)
        world(base)
        base.load_and_run()
        for refund_id, total in ordem:
            s = Scenario(ctl_conn, origin)
            _refund(s, refund_id, total)
            s.load_and_run()
        outcomes.add(
            (
                tuple(
                    rows(
                        ctl_conn,
                        "SELECT refund_id, total_amount FROM dw.fact_refund ORDER BY refund_id",
                    )
                ),
                scalar(ctl_conn, "SELECT SUM(total_amount) FROM dw.fact_refund"),
                tuple(_rules(ctl_conn)),
            )
        )

    assert len(outcomes) == 1, outcomes
