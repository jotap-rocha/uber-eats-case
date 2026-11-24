"""Task 10 / ac1: JSON quebrado vai para as rejeitadas; mais de 1% do arquivo faz a carga falhar sem marcar o `ctl`.

Gate pesado (`pytest -m sqlserver`): prova a LÓGICA de `stg.sp_load_file` no SQL Server local.
"""

from __future__ import annotations

import pymssql
import pytest
from stg_support import (
    PG_CITIES,
    count_events,
    count_rejected,
    dump,
    load,
    new_batch,
    pg_city,
    scalar,
)

pytestmark = pytest.mark.sqlserver

BROKEN = '{"_airbyte_raw_id": "x", "_airbyte_data": {"city_id": 1'  # JSON cortado no meio


def _good(n: int, start: int = 1) -> list[str]:
    return [dump(pg_city(start + i, lsn=16790000000 + i)) for i in range(n)]


def test_json_quebrado_vai_para_as_rejeitadas_abaixo_do_limite(
    ctl_conn: pymssql.Connection,
) -> None:
    batch = new_batch()
    result = load(ctl_conn, batch, PG_CITIES, [*_good(199), BROKEN])  # 1 de 200 = 0,5%

    assert result["state"] == "carregado"
    assert (result["rows_loaded"], result["rows_rejected"]) == (199, 1)
    assert count_events(ctl_conn, batch) == 199
    assert count_rejected(ctl_conn, batch) == 1
    assert (
        scalar(ctl_conn, "SELECT reason FROM stg.rejected WHERE batch_id = %s", batch)
        == "json_invalido"
    )


def test_pk_nula_vai_para_as_rejeitadas(ctl_conn: pymssql.Connection) -> None:
    batch = new_batch()
    result = load(ctl_conn, batch, PG_CITIES, [*_good(199), dump(pg_city(None))])

    assert result["state"] == "carregado"
    assert result["rows_rejected"] == 1
    assert (
        scalar(ctl_conn, "SELECT reason FROM stg.rejected WHERE batch_id = %s", batch) == "pk_nula"
    )


def test_cdc_invalido_vai_para_as_rejeitadas(ctl_conn: pymssql.Connection) -> None:
    batch = new_batch()
    sem_instante = pg_city(900, updated="nao-e-uma-data")
    result = load(ctl_conn, batch, PG_CITIES, [*_good(199), dump(sem_instante)])

    assert result["state"] == "carregado"
    assert (
        scalar(ctl_conn, "SELECT reason FROM stg.rejected WHERE batch_id = %s", batch)
        == "cdc_invalido"
    )


def test_exatamente_1_por_cento_ainda_passa(ctl_conn: pymssql.Connection) -> None:
    batch = new_batch()
    result = load(ctl_conn, batch, PG_CITIES, [*_good(99), BROKEN])  # 1 de 100 = 1%

    assert result["state"] == "carregado"
    assert result["rows_rejected"] == 1


def test_mais_de_1_por_cento_falha_sem_marcar_o_ctl_e_sem_deixar_nada(
    ctl_conn: pymssql.Connection,
) -> None:
    batch = new_batch()
    result = load(ctl_conn, batch, PG_CITIES, [*_good(98), BROKEN, BROKEN])  # 2 de 100 = 2%

    assert result["state"] == "falhou"
    assert "1%" in result["error_message"]
    assert result["rows_loaded"] is None
    assert count_events(ctl_conn, batch) == 0
    assert count_rejected(ctl_conn, batch) == 0
    assert (
        scalar(
            ctl_conn,
            "SELECT COUNT(*) FROM ctl.load_file WHERE batch_id = %s AND state IN ('carregado', 'aplicado')",
            batch,
        )
        == 0
    )
