"""Task 11 / ac4: lote incompleto (stream ausente) não é aplicado ao `dw`.

O Airbyte não grava arquivo para stream sem registro novo; por isso "ausente" só vale quando o orquestrador declarou
que o stream tinha registros (`ctl.sp_expect_table ..., @has_records = 1`).
"""

from __future__ import annotations

import random

import pymssql
import pytest
from stg_support import (
    ORA_CITIES,
    PG_CITIES,
    apply_batch,
    dump,
    expect,
    load,
    new_batch,
    ora_city,
    pg_city,
    scalar,
    status,
)

pytestmark = pytest.mark.sqlserver


def _pk() -> int:
    return random.randint(10_000_000, 900_000_000)


def _applied_files(conn: pymssql.Connection, batch: str) -> int:
    return int(
        scalar(
            conn,
            "SELECT COUNT(*) FROM ctl.load_file WHERE batch_id = %s AND state = 'aplicado'",
            batch,
        )
    )


def _ledger_for_batch(conn: pymssql.Connection, batch: str) -> int:
    return int(scalar(conn, "SELECT COUNT(*) FROM dw.event_ledger WHERE batch_id = %s", batch))


def test_stream_declarado_com_registros_sem_arquivo_nao_e_aplicado(
    ctl_conn: pymssql.Connection,
) -> None:
    batch = new_batch()
    load(ctl_conn, batch, PG_CITIES, [dump(pg_city(_pk()))])
    expect(ctl_conn, batch, PG_CITIES, True)
    expect(
        ctl_conn, batch, ORA_CITIES, True
    )  # o stream do Oracle tinha registro, mas não há arquivo

    with pytest.raises(pymssql.Error, match="lote incompleto"):
        apply_batch(ctl_conn, batch)

    assert _ledger_for_batch(ctl_conn, batch) == 0
    assert _applied_files(ctl_conn, batch) == 0
    assert status(ctl_conn, batch, PG_CITIES)["state"] == "carregado"  # nada foi marcado


def test_stream_sem_registros_declarado_nao_bloqueia_o_lote(ctl_conn: pymssql.Connection) -> None:
    """Sync incremental sem mudança num stream: o Airbyte não grava arquivo e o lote continua completo."""
    batch = new_batch()
    load(ctl_conn, batch, PG_CITIES, [dump(pg_city(_pk()))])
    expect(ctl_conn, batch, PG_CITIES, True)
    expect(ctl_conn, batch, ORA_CITIES, False)

    apply_batch(ctl_conn, batch)

    assert _applied_files(ctl_conn, batch) == 1


def test_arquivo_que_falhou_na_carga_bloqueia_o_lote(ctl_conn: pymssql.Connection) -> None:
    batch = new_batch()
    load(ctl_conn, batch, PG_CITIES, [dump(pg_city(_pk()))], file="prova/cities/ok.jsonl.gz")
    ruim = pg_city(_pk())
    ruim["_airbyte_data"]["coluna_nova"] = 1
    assert (
        load(ctl_conn, batch, ORA_CITIES, [dump(ora_city(_pk()))], file="prova/CITIES/ok.jsonl.gz")[
            "state"
        ]
        == "carregado"
    )
    assert (
        load(ctl_conn, batch, PG_CITIES, [dump(ruim)], file="prova/cities/ruim.jsonl.gz")["state"]
        == "falhou"
    )

    with pytest.raises(pymssql.Error, match="lote incompleto"):
        apply_batch(ctl_conn, batch)

    assert _ledger_for_batch(ctl_conn, batch) == 0
    assert _applied_files(ctl_conn, batch) == 0


def test_arquivo_descoberto_e_nao_carregado_bloqueia_o_lote(ctl_conn: pymssql.Connection) -> None:
    batch = new_batch()
    load(ctl_conn, batch, PG_CITIES, [dump(pg_city(_pk()))], file="prova/cities/a.jsonl.gz")
    ctl_conn.cursor().execute(
        "EXEC ctl.sp_discover_file %s, %s, %s",
        (batch, PG_CITIES, "prova/cities/b-ainda-nao-carregado.jsonl.gz"),
    )

    with pytest.raises(pymssql.Error, match="lote incompleto"):
        apply_batch(ctl_conn, batch)


def test_lote_completo_depois_de_corrigir_e_aplicado(ctl_conn: pymssql.Connection) -> None:
    """A execução seguinte recupera o lote: o arquivo que falhou é corrigido e o lote passa a ser aplicado."""
    batch = new_batch()
    pk = _pk()
    ruim = pg_city(pk)
    ruim["_airbyte_data"]["coluna_nova"] = 1
    load(ctl_conn, batch, PG_CITIES, [dump(ruim)])
    with pytest.raises(pymssql.Error, match="lote incompleto"):
        apply_batch(ctl_conn, batch)

    assert load(ctl_conn, batch, PG_CITIES, [dump(pg_city(pk))])["state"] == "carregado"
    apply_batch(ctl_conn, batch)

    assert _ledger_for_batch(ctl_conn, batch) == 1
    assert _applied_files(ctl_conn, batch) == 1


def test_lote_sem_arquivo_e_sem_stream_declarado_nao_vira_sucesso_silencioso(
    ctl_conn: pymssql.Connection,
) -> None:
    """Erro de digitação no id do lote: nada descoberto, nada declarado -> falha, não 'aplica zero linhas'."""
    with pytest.raises(pymssql.Error, match="lote incompleto"):
        apply_batch(ctl_conn, new_batch())
