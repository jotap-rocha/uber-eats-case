"""Task 15 / ac3: chave órfã é detectada: nenhum fato aponta para dimensão ausente (nem para pai ausente).

Órfã = o modelo não é aceito: `dw.sp_build_model` faz THROW 50040 e o lote NÃO vira `aplicado`. Quando a dimensão
chega, a reexecução do mesmo lote passa. Gate pesado (`pytest -m sqlserver`).
"""

from __future__ import annotations

import pymssql
import pytest
from dw_support import Scenario, estado_limpo, rows, scalar, world  # noqa: F401

pytestmark = [pytest.mark.sqlserver, pytest.mark.usefixtures("estado_limpo")]


def _aplicados(conn: pymssql.Connection, batch: str) -> int:
    return int(
        scalar(
            conn,
            "SELECT COUNT(*) FROM ctl.load_file WHERE batch_id = %s AND state = 'aplicado'",
            batch,
        )
    )


def _total_arquivos(conn: pymssql.Connection, batch: str) -> int:
    return int(scalar(conn, "SELECT COUNT(*) FROM ctl.load_file WHERE batch_id = %s", batch))


def test_modelo_completo_nao_tem_orfao(ctl_conn: pymssql.Connection) -> None:
    s = Scenario(ctl_conn)
    world(s)
    s.load_and_run()

    assert rows(ctl_conn, "SELECT * FROM dw.v_orphan_keys") == []
    assert _aplicados(ctl_conn, s.batch) == _total_arquivos(ctl_conn, s.batch)


def test_repasse_de_motorista_sem_dimensao_e_detectado_e_nao_aplica(
    ctl_conn: pymssql.Connection,
) -> None:
    s = Scenario(ctl_conn)
    world(s, with_driver=False)
    s.add(
        "driver_payouts",
        delivery_id=51,
        driver_id=41,
        shift_id=1,
        delivery_fee_amount=7.5,
        driver_share_rate=0.6,
        payout_amount=4.5,
        due_at="2026-11-10T12:00:00.000000",
    )
    s.add("tips", delivery_id=51, driver_id=41, amount=3.0, paid_at="2026-11-10T12:00:00.000000")
    s.load()

    with pytest.raises(pymssql.Error, match="chave orfa"):
        s.run()

    achados = {(r[0], r[1]) for r in rows(ctl_conn, "SELECT fact, key_name FROM dw.v_orphan_keys")}
    assert achados == {("fact_driver_payout", "driver_key"), ("fact_tip", "driver_key")}
    assert _aplicados(ctl_conn, s.batch) == 0


def test_quando_a_dimensao_chega_a_reexecucao_do_lote_passa(ctl_conn: pymssql.Connection) -> None:
    origin: dict = {}
    s = Scenario(ctl_conn, origin)
    world(s, with_driver=False)
    s.add(
        "driver_payouts",
        delivery_id=51,
        driver_id=41,
        shift_id=1,
        delivery_fee_amount=7.5,
        driver_share_rate=0.6,
        payout_amount=4.5,
        due_at="2026-11-10T12:00:00.000000",
    )
    s.load()
    with pytest.raises(pymssql.Error, match="chave orfa"):
        s.run()

    chega = Scenario(ctl_conn, origin)
    chega.add("DRIVERS", DRIVER_ID=41, CITY_ID=1, STATUS="active", VEHICLE_TYPE="moto")
    chega.load_and_run()  # a dimensão entra no ledger pelo lote dela
    s.run()  # o lote que falhou, reexecutado, agora passa

    assert rows(ctl_conn, "SELECT * FROM dw.v_orphan_keys") == []
    assert _aplicados(ctl_conn, s.batch) == _total_arquivos(ctl_conn, s.batch)


def test_item_de_pedido_inexistente_e_orfao(ctl_conn: pymssql.Connection) -> None:
    s = Scenario(ctl_conn)
    world(s)
    s.add(
        "order_items",
        restaurant_order_id=999_999,
        line_number=1,
        product_id=21,
        product_name="PRODUTO-SENTINELA",
        unit_price=1.0,
        quantity=1,
        total_amount=1.0,
    )
    s.load()

    with pytest.raises(pymssql.Error, match="chave orfa"):
        s.run()

    assert ("fact_order_item", "placed_at_utc (pedido-pai)") in {
        (r[0], r[1]) for r in rows(ctl_conn, "SELECT fact, key_name FROM dw.v_orphan_keys")
    }


def test_pagamento_sem_o_pedido_dono_do_componente_e_orfao(ctl_conn: pymssql.Connection) -> None:
    s = Scenario(ctl_conn)
    world(s)
    s.add(
        "payment_components",
        payment_id=123_456,
        component_number=1,
        component_type="item",
        restaurant_order_id=8001,
        line_number=1,
        gross_amount=1.0,
        tax_amount=0.1,
    )
    s.load()

    with pytest.raises(pymssql.Error, match="chave orfa"):
        s.run()
