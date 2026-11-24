"""Task 15 / ac4: o mesmo período consultado duas vezes devolve o mesmo número; dado tardio reabre com versão nova (ADR 018).

Gate pesado (`pytest -m sqlserver`). O dia é o de Brasília (`date_key` AAAAMMDD).
"""

from __future__ import annotations

from decimal import Decimal

import pymssql
import pytest
from dw_support import Scenario, estado_limpo, rows, world  # noqa: F401

pytestmark = [pytest.mark.sqlserver, pytest.mark.usefixtures("estado_limpo")]

DIA = 20261110


def _close(conn: pymssql.Connection) -> None:
    conn.cursor().execute("EXEC dw.sp_close_period %s", (DIA,))


def _oficial(conn: pymssql.Connection) -> list[tuple]:
    return rows(
        conn, "SELECT date_key, version, gmv, refunds, tips, net_revenue FROM dw.v_official_period"
    )


def _versoes(conn: pymssql.Connection) -> list[tuple]:
    return rows(
        conn,
        "SELECT version, status, gmv, refunds FROM dw.period_close WHERE date_key = %s ORDER BY version",
        DIA,
    )


def test_fechar_e_consultar_duas_vezes_devolve_o_mesmo_numero(ctl_conn: pymssql.Connection) -> None:
    s = Scenario(ctl_conn)
    world(s)
    s.load_and_run()

    _close(ctl_conn)
    primeira = _oficial(ctl_conn)
    _close(ctl_conn)  # fechar de novo sem mudança não cria versão
    segunda = _oficial(ctl_conn)

    assert (
        primeira
        == segunda
        == [(DIA, 1, Decimal("35.00"), Decimal("0.00"), Decimal("3.00"), Decimal("35.00"))]
    )
    assert len(_versoes(ctl_conn)) == 1


def test_reconstruir_o_modelo_do_mesmo_ledger_nao_muda_o_numero(
    ctl_conn: pymssql.Connection,
) -> None:
    s = Scenario(ctl_conn)
    world(s)
    s.load_and_run()
    _close(ctl_conn)
    antes = _oficial(ctl_conn)

    s.run()  # a mesma carga de novo reconstrói o dw do mesmo ledger
    _close(ctl_conn)

    assert _oficial(ctl_conn) == antes
    assert len(_versoes(ctl_conn)) == 1


def test_dado_tardio_reabre_o_periodo_e_a_oficial_so_muda_ao_fechar_de_novo(
    ctl_conn: pymssql.Connection,
) -> None:
    origin: dict = {}
    s = Scenario(ctl_conn, origin)
    world(s)
    s.load_and_run()
    _close(ctl_conn)
    oficial_v1 = _oficial(ctl_conn)

    tardio = Scenario(ctl_conn, origin)  # reembolso de um dia que já estava fechado
    tardio.add(
        "refunds",
        refund_id=1,
        payment_id=9001,
        origin_type="incident",
        restaurant_order_id=None,
        incident_id=1,
        delivery_id=None,
        total_amount=5.0,
        refunded_at="2026-11-10T13:00:00.000000",
    )
    tardio.load_and_run()
    _close(ctl_conn)

    # o dia reabriu com os totais novos, mas a consulta oficial segue na última versão FECHADA
    assert [(v[0], v[1], v[3]) for v in _versoes(ctl_conn)] == [
        (1, "fechado", Decimal("0.00")),
        (2, "reaberto", Decimal("5.00")),
    ]
    assert _oficial(ctl_conn) == oficial_v1

    _close(ctl_conn)  # recalculado por inteiro e fechado de novo

    assert [(v[0], v[1]) for v in _versoes(ctl_conn)] == [
        (1, "fechado"),
        (2, "reaberto"),
        (3, "fechado"),
    ]
    assert _oficial(ctl_conn) == [
        (DIA, 3, Decimal("35.00"), Decimal("5.00"), Decimal("3.00"), Decimal("30.00"))
    ]
