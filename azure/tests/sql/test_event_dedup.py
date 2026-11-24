"""Task 11 / ac1: insert, update, delete, snapshot e reentrega do mesmo evento geram um único efeito no `dw`.

Evento fora de ordem respeita `cdc_sequence`. Gate pesado (`pytest -m sqlserver`).
Cada teste usa PKs próprias (`uid`) porque o ledger é compartilhado dentro do módulo.
"""

from __future__ import annotations

import json
import random

import pymssql
import pytest
from stg_support import (
    ORA_CITIES,
    PG_CITIES,
    apply_batch,
    dump,
    ledger_count,
    load,
    new_batch,
    ora_city,
    pg_city,
    scalar,
)

pytestmark = pytest.mark.sqlserver


def uid() -> int:
    return random.randint(10_000_000, 900_000_000)


def _name_in_current_state(conn: pymssql.Connection, pk: int) -> str | None:
    payload = scalar(
        conn,
        "SELECT payload FROM dw.v_current_state WHERE table_name = %s AND pk_value = %s",
        PG_CITIES,
        str(pk),
    )
    return None if payload is None else json.loads(payload)["name"]


def _city(pk: int, lsn: int, *, name: str | None = None, deleted: str | None = None) -> str:
    rec = pg_city(pk, lsn=lsn, deleted=deleted)
    if name is not None:
        rec["_airbyte_data"]["name"] = name
    return dump(rec)


def test_insert_update_e_delete_geram_um_efeito_por_evento(ctl_conn: pymssql.Connection) -> None:
    pk = uid()
    batch = new_batch()
    load(
        ctl_conn,
        batch,
        PG_CITIES,
        [
            _city(pk, 1000, name="v1"),
            _city(pk, 2000, name="v2"),
            _city(pk, 3000, name="v3", deleted="2026-11-21T16:00:00Z"),
        ],
    )
    apply_batch(ctl_conn, batch)

    assert ledger_count(ctl_conn, PG_CITIES, str(pk)) == 3
    assert _name_in_current_state(ctl_conn, pk) is None  # a última versão é o delete


def test_snapshot_vira_u(ctl_conn: pymssql.Connection) -> None:
    """Linha do snapshot inicial e insert chegam iguais; os dois viram `u` (decisão de 2026-11-23)."""
    pk = uid()
    batch = new_batch()
    load(ctl_conn, batch, PG_CITIES, [_city(pk, 500)])
    apply_batch(ctl_conn, batch)

    assert (
        scalar(
            ctl_conn,
            "SELECT cdc_operation FROM dw.event_ledger WHERE table_name = %s AND pk_value = %s",
            PG_CITIES,
            str(pk),
        )
        == "u"
    )


def test_reentrega_do_mesmo_evento_em_lote_diferente_nao_duplica(
    ctl_conn: pymssql.Connection,
) -> None:
    """Retry do Airbyte grava o mesmo evento em arquivo novo de outro lote: um único efeito no dw."""
    pk = uid()
    event = _city(pk, 7000, name="unico")
    a, b = new_batch(), new_batch()
    load(ctl_conn, a, PG_CITIES, [event], file="prova/cities/a.jsonl.gz")
    load(ctl_conn, b, PG_CITIES, [event], file="prova/cities/b.jsonl.gz")
    apply_batch(ctl_conn, a)
    apply_batch(ctl_conn, b)

    assert ledger_count(ctl_conn, PG_CITIES, str(pk)) == 1
    assert _name_in_current_state(ctl_conn, pk) == "unico"


def test_mesmo_evento_duas_vezes_no_mesmo_lote_conta_uma_vez(ctl_conn: pymssql.Connection) -> None:
    pk = uid()
    event = _city(pk, 8000)
    batch = new_batch()
    load(ctl_conn, batch, PG_CITIES, [event, event], file="prova/cities/dup.jsonl.gz")
    apply_batch(ctl_conn, batch)

    assert ledger_count(ctl_conn, PG_CITIES, str(pk)) == 1


def test_reaplicar_o_mesmo_lote_nao_muda_nada(ctl_conn: pymssql.Connection) -> None:
    pk = uid()
    batch = new_batch()
    load(ctl_conn, batch, PG_CITIES, [_city(pk, 100), _city(pk, 200)])
    apply_batch(ctl_conn, batch)
    apply_batch(ctl_conn, batch)

    assert ledger_count(ctl_conn, PG_CITIES, str(pk)) == 2


def test_evento_fora_de_ordem_respeita_a_sequencia(ctl_conn: pymssql.Connection) -> None:
    """O lote com o evento mais antigo chega depois: o estado corrente continua sendo o de maior sequência."""
    pk = uid()
    novo, antigo = new_batch(), new_batch()
    load(ctl_conn, novo, PG_CITIES, [_city(pk, 9000, name="novo")], file="prova/cities/n.jsonl.gz")
    load(
        ctl_conn,
        antigo,
        PG_CITIES,
        [_city(pk, 4000, name="antigo")],
        file="prova/cities/o.jsonl.gz",
    )
    apply_batch(ctl_conn, novo)
    apply_batch(ctl_conn, antigo)

    assert ledger_count(ctl_conn, PG_CITIES, str(pk)) == 2
    assert _name_in_current_state(ctl_conn, pk) == "novo"


def test_reentrega_de_registro_do_oracle_em_dois_lotes_conta_uma_vez(
    ctl_conn: pymssql.Connection,
) -> None:
    """O cursor incremental relê o último registro (comparação inclusiva): mesmo UPDATED_AT, um só efeito."""
    pk = random.randint(1_000_000, 5_999_999)
    registro = dump(ora_city(pk, updated="2026-11-10T10:00:00.000000", name="UNICO"))
    a, b = new_batch(), new_batch()
    load(ctl_conn, a, ORA_CITIES, [registro], file="prova/CITIES/a.jsonl.gz")
    load(ctl_conn, b, ORA_CITIES, [registro], file="prova/CITIES/b.jsonl.gz")
    apply_batch(ctl_conn, a)
    apply_batch(ctl_conn, b)

    assert ledger_count(ctl_conn, ORA_CITIES, str(pk)) == 1


def test_oracle_com_updated_at_diferente_e_outro_evento(ctl_conn: pymssql.Connection) -> None:
    pk = random.randint(1_000_000, 5_999_999)
    batch = new_batch()
    load(
        ctl_conn,
        batch,
        ORA_CITIES,
        [
            dump(ora_city(pk, updated="2026-11-10T10:00:00.000000")),
            dump(ora_city(pk, updated="2026-11-10T10:00:00.000001")),
        ],
    )
    apply_batch(ctl_conn, batch)

    assert ledger_count(ctl_conn, ORA_CITIES, str(pk)) == 2
