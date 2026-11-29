"""Task 10 / ac3: recarga do mesmo lote não duplica: a contagem da `stg` é igual à da primeira execução."""

from __future__ import annotations

import pymssql
import pytest
from stg_support import (
    FILE,
    PG_CITIES,
    count_events,
    discover,
    dump,
    insert_lines,
    load,
    new_batch,
    pg_city,
    scalar,
    status,
)

pytestmark = pytest.mark.sqlserver


def _lines(n: int) -> list[str]:
    return [dump(pg_city(i, lsn=16790000000 + i)) for i in range(1, n + 1)]


def test_recarga_do_mesmo_lote_mantem_a_contagem(ctl_conn: pymssql.Connection) -> None:
    batch = new_batch()
    lines = _lines(20)

    first = load(ctl_conn, batch, PG_CITIES, lines)
    after_first = count_events(ctl_conn, batch)
    second = load(ctl_conn, batch, PG_CITIES, lines)

    assert first["state"] == second["state"] == "carregado"
    assert after_first == count_events(ctl_conn, batch) == 20
    assert second["rows_loaded"] == first["rows_loaded"] == 20


def test_reprocesso_depois_de_falha_apaga_o_lote_e_recarrega_sem_duplicar(
    ctl_conn: pymssql.Connection,
) -> None:
    """Um arquivo `carregando` (execução interrompida) com eventos já gravados é reprocessado do zero."""
    batch = new_batch()
    lines = _lines(10)
    discover(ctl_conn, batch, PG_CITIES)
    # Simula a execução interrompida: o arquivo ficou em `carregando` e há eventos gravados dele.
    ctl_conn.cursor().execute(
        "EXEC ctl.sp_set_state %s, %s, %s, 'carregando'", (batch, PG_CITIES, FILE)
    )
    ctl_conn.cursor().execute(
        "INSERT INTO stg.event (batch_id, table_name, file_name, cdc_source_system, cdc_operation, "
        "cdc_commit_ts, cdc_sequence, pk_value, payload, loaded_at) "
        "VALUES (%s, %s, %s, 'postgres-ubereats', 'u', SYSUTCDATETIME(), 1, '1', '{}', SYSUTCDATETIME())",
        (batch, PG_CITIES, FILE),
    )
    insert_lines(ctl_conn, lines)
    ctl_conn.cursor().execute("EXEC stg.sp_load_file %s, %s, %s", (batch, PG_CITIES, FILE))

    assert status(ctl_conn, batch, PG_CITIES)["state"] == "carregado"
    assert count_events(ctl_conn, batch) == 10  # o evento órfão foi apagado, nada duplicou


def test_lotes_diferentes_nao_se_apagam(ctl_conn: pymssql.Connection) -> None:
    a, b = new_batch(), new_batch()
    load(ctl_conn, a, PG_CITIES, _lines(5))
    load(ctl_conn, b, PG_CITIES, _lines(7))
    load(ctl_conn, b, PG_CITIES, _lines(7))

    assert count_events(ctl_conn, a) == 5
    assert count_events(ctl_conn, b) == 7
    assert (
        scalar(
            ctl_conn,
            "SELECT COUNT(DISTINCT batch_id) FROM stg.event WHERE batch_id IN (%s, %s)",
            a,
            b,
        )
        == 2
    )
