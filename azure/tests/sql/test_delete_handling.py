"""Task 11 / ac2: DELETE do Postgres (colunas não-PK nulas) não quebra `NOT NULL` na `stg` nem a conferência monetária.

Com `REPLICA IDENTITY DEFAULT` o Debezium/Airbyte manda a linha apagada só com a PK; o resto vem `null`.
"""

from __future__ import annotations

import json
import random
from decimal import Decimal

import pymssql
import pytest
from stg_support import (
    PG_PRODUCTS,
    apply_batch,
    count_events,
    dump,
    ledger_count,
    load,
    new_batch,
    pg_product,
    scalar,
)

pytestmark = pytest.mark.sqlserver


def _delete_event(pk: int, lsn: int) -> str:
    """Linha apagada: só a PK e os metadados CDC; as demais colunas do contrato vão `null`."""
    rec = pg_product(pk, "1.00", lsn=lsn)
    data = rec["_airbyte_data"]
    for col in list(data):
        if col not in {"product_id", "_ab_cdc_updated_at", "_ab_cdc_lsn"}:
            data[col] = None
    data["_ab_cdc_deleted_at"] = "2026-11-21T16:00:00Z"
    return dump(rec)


def test_delete_com_colunas_nulas_entra_na_stg_como_d(ctl_conn: pymssql.Connection) -> None:
    pk = random.randint(10_000_000, 900_000_000)
    batch = new_batch()
    result = load(
        ctl_conn, batch, PG_PRODUCTS, [dump(pg_product(pk, "9.90", lsn=10)), _delete_event(pk, 20)]
    )

    assert result["state"] == "carregado"
    assert count_events(ctl_conn, batch) == 2
    ops = scalar(
        ctl_conn,
        "SELECT cdc_operation FROM stg.event WHERE batch_id = %s AND cdc_sequence = 20",
        batch,
    )
    assert ops == "d"


def test_delete_nao_quebra_a_soma_monetaria(ctl_conn: pymssql.Connection) -> None:
    """O preço do delete é `null`: a soma de controle ignora e não vira erro nem zera o total."""
    pk1, pk2 = (random.randint(10_000_000, 900_000_000) for _ in range(2))
    batch = new_batch()
    lines = [
        dump(pg_product(pk1, "10.00", lsn=1)),
        dump(pg_product(pk2, "5.50", lsn=2)),
        _delete_event(pk1, 3),
    ]
    result = load(ctl_conn, batch, PG_PRODUCTS, lines)

    assert result["state"] == "carregado"
    assert result["amount_sum"] == Decimal("15.50")


def test_delete_chega_ao_dw_e_tira_a_chave_do_estado_corrente(ctl_conn: pymssql.Connection) -> None:
    pk = random.randint(10_000_000, 900_000_000)
    batch = new_batch()
    load(
        ctl_conn, batch, PG_PRODUCTS, [dump(pg_product(pk, "9.90", lsn=10)), _delete_event(pk, 20)]
    )
    apply_batch(ctl_conn, batch)

    assert ledger_count(ctl_conn, PG_PRODUCTS, str(pk)) == 2
    assert (
        scalar(
            ctl_conn,
            "SELECT COUNT(*) FROM dw.v_current_state WHERE table_name = %s AND pk_value = %s",
            PG_PRODUCTS,
            str(pk),
        )
        == 0
    )


def test_payload_do_delete_guarda_os_nulos_sem_inventar_valor(ctl_conn: pymssql.Connection) -> None:
    pk = random.randint(10_000_000, 900_000_000)
    batch = new_batch()
    load(ctl_conn, batch, PG_PRODUCTS, [_delete_event(pk, 5)])
    payload = scalar(ctl_conn, "SELECT payload FROM stg.event WHERE batch_id = %s", batch)

    data = json.loads(payload)
    assert data["price"] is None and data["name"] is None
    assert data["product_id"] == pk
