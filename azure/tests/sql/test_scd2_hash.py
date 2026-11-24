"""Task 11 / ac3: o hash dos atributos de negócio impede versões idênticas no SCD2 do Oracle (cursor `UPDATED_AT`).

Um `UPDATED_AT` mexido sem mudança de atributo não abre versão; mudança de atributo abre.
"""

from __future__ import annotations

import random

import pymssql
import pytest
from stg_support import ORA_CITIES, PG_CITIES, apply_batch, dump, load, new_batch, ora_city, pg_city

pytestmark = pytest.mark.sqlserver


def _versions(conn: pymssql.Connection, pk: int) -> list[int]:
    cur = conn.cursor()
    cur.execute(
        "SELECT is_new_version FROM dw.v_event_version WHERE table_name = %s AND pk_value = %s "
        "ORDER BY cdc_sequence",
        (ORA_CITIES, str(pk)),
    )
    return [int(r[0]) for r in cur.fetchall()]


def test_updated_at_mexido_sem_mudar_atributo_nao_abre_versao(ctl_conn: pymssql.Connection) -> None:
    pk = random.randint(1_000_000, 5_999_999)
    batch = new_batch()
    load(
        ctl_conn,
        batch,
        ORA_CITIES,
        [
            dump(ora_city(pk, updated="2026-11-10T10:00:00.000000", name="IGUAL")),
            dump(ora_city(pk, updated="2026-11-11T10:00:00.000000", name="IGUAL")),
            dump(ora_city(pk, updated="2026-11-12T10:00:00.000000", name="IGUAL")),
        ],
    )
    apply_batch(ctl_conn, batch)

    assert _versions(ctl_conn, pk) == [1, 0, 0]


def test_mudanca_de_atributo_abre_versao(ctl_conn: pymssql.Connection) -> None:
    pk = random.randint(1_000_000, 5_999_999)
    batch = new_batch()
    load(
        ctl_conn,
        batch,
        ORA_CITIES,
        [
            dump(ora_city(pk, updated="2026-11-10T10:00:00.000000", name="A")),
            dump(ora_city(pk, updated="2026-11-11T10:00:00.000000", name="B")),
            dump(ora_city(pk, updated="2026-11-12T10:00:00.000000", name="B")),
            dump(ora_city(pk, updated="2026-11-13T10:00:00.000000", name="A")),
        ],
    )
    apply_batch(ctl_conn, batch)

    assert _versions(ctl_conn, pk) == [1, 1, 0, 1]


def test_versao_vale_entre_lotes_diferentes(ctl_conn: pymssql.Connection) -> None:
    """O hash compara com a versão anterior mesmo que ela tenha vindo em outro lote."""
    pk = random.randint(1_000_000, 5_999_999)
    a, b = new_batch(), new_batch()
    load(
        ctl_conn,
        a,
        ORA_CITIES,
        [dump(ora_city(pk, updated="2026-11-10T10:00:00.000000", name="X"))],
        file="prova/CITIES/a.jsonl.gz",
    )
    load(
        ctl_conn,
        b,
        ORA_CITIES,
        [dump(ora_city(pk, updated="2026-11-20T10:00:00.000000", name="X"))],
        file="prova/CITIES/b.jsonl.gz",
    )
    apply_batch(ctl_conn, a)
    apply_batch(ctl_conn, b)

    assert _versions(ctl_conn, pk) == [1, 0]


def test_linha_que_volta_depois_de_um_delete_abre_versao(ctl_conn: pymssql.Connection) -> None:
    """Ressurreição: u(A), d, u(A com os mesmos atributos) -> a volta é versão nova, mesmo com hash igual ao de antes."""
    pk = random.randint(10_000_000, 900_000_000)
    batch = new_batch()
    base = pg_city(pk, lsn=100)
    apagado = pg_city(pk, lsn=200, deleted="2026-11-21T16:00:00Z")
    volta = pg_city(pk, lsn=300)
    load(ctl_conn, batch, PG_CITIES, [dump(base), dump(apagado), dump(volta)])
    apply_batch(ctl_conn, batch)

    cur = ctl_conn.cursor()
    cur.execute(
        "SELECT is_new_version FROM dw.v_event_version WHERE table_name = %s AND pk_value = %s "
        "ORDER BY cdc_sequence",
        (PG_CITIES, str(pk)),
    )
    assert [int(r[0]) for r in cur.fetchall()] == [1, 1, 1]
