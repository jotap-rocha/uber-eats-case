"""Task 11 / ac5: falha injetada entre COPY, validação, aplicação no `dw` e `ctl`: a reexecução chega ao mesmo estado final.

A cadeia por arquivo é: COPY (linhas em `stg.raw_line`) -> validação (`stg.sp_load_file`) -> `dw.sp_load_ledger` ->
`ctl.sp_mark_applied`. O teste interrompe a cadeia depois de cada passo, roda a cadeia inteira de novo e compara o
estado final com o de uma execução limpa.
"""

from __future__ import annotations

import random
from typing import Any

import pymssql
import pytest
from stg_support import FILE, PG_CITIES, discover, dump, insert_lines, new_batch, pg_city, scalar

pytestmark = pytest.mark.sqlserver

STEPS = ("copy", "validate", "ledger", "ctl")


def _lines(pks: list[int]) -> list[str]:
    return [dump(pg_city(pk, lsn=1000 + i)) for i, pk in enumerate(pks)]


def _run(conn: pymssql.Connection, batch: str, lines: list[str], *, stop_after: str | None) -> None:
    """Executa a cadeia; `stop_after` simula a queda logo depois daquele passo."""
    cur = conn.cursor()
    discover(conn, batch, PG_CITIES)
    insert_lines(conn, lines)  # COPY
    if stop_after == "copy":
        return
    cur.execute("EXEC stg.sp_load_file %s, %s, %s", (batch, PG_CITIES, FILE))  # validação
    if stop_after == "validate":
        return
    cur.execute("EXEC dw.sp_load_ledger %s", (batch,))  # dw
    if stop_after == "ledger":
        return
    cur.execute("EXEC ctl.sp_mark_applied %s", (batch,))  # ctl


def _final_state(conn: pymssql.Connection, batch: str) -> dict[str, Any]:
    cur = conn.cursor(as_dict=True)
    cur.execute(
        "SELECT state, rows_loaded, rows_rejected FROM ctl.load_file WHERE batch_id = %s", (batch,)
    )
    files = [dict(r) for r in cur.fetchall()]
    return {
        "files": files,
        "stg_events": int(
            scalar(conn, "SELECT COUNT(*) FROM stg.event WHERE batch_id = %s", batch)
        ),
        "ledger": int(
            scalar(conn, "SELECT COUNT(*) FROM dw.event_ledger WHERE batch_id = %s", batch)
        ),
        "ledger_keys": int(
            scalar(
                conn,
                "SELECT COUNT(DISTINCT CONCAT(table_name, '|', pk_value, '|', cdc_sequence)) "
                "FROM dw.event_ledger WHERE batch_id = %s",
                batch,
            )
        ),
    }


@pytest.fixture
def pks() -> list[int]:
    base = random.randint(10_000_000, 900_000_000)
    return [base + i for i in range(5)]


def test_execucao_limpa_e_o_alvo(ctl_conn: pymssql.Connection, pks: list[int]) -> None:
    batch = new_batch()
    _run(ctl_conn, batch, _lines(pks), stop_after=None)
    state = _final_state(ctl_conn, batch)

    assert state["files"] == [{"state": "aplicado", "rows_loaded": 5, "rows_rejected": 0}]
    assert (state["stg_events"], state["ledger"], state["ledger_keys"]) == (5, 5, 5)


@pytest.mark.parametrize("queda_depois_de", STEPS[:-1])
def test_queda_no_meio_e_reexecucao_chegam_ao_mesmo_estado(
    ctl_conn: pymssql.Connection, pks: list[int], queda_depois_de: str
) -> None:
    limpo, interrompido = new_batch(), new_batch()
    _run(ctl_conn, limpo, _lines(pks), stop_after=None)
    esperado = _final_state(ctl_conn, limpo)

    # Os PKs/sequências do lote limpo já estão no ledger; o interrompido usa outras PKs com a mesma forma.
    outras = [pk + 1_000_000 for pk in pks]
    _run(ctl_conn, interrompido, _lines(outras), stop_after=queda_depois_de)
    _run(ctl_conn, interrompido, _lines(outras), stop_after=None)

    assert _final_state(ctl_conn, interrompido) == esperado


def test_queda_dentro_da_validacao_com_arquivo_novo_ruim_e_depois_corrigido(
    ctl_conn: pymssql.Connection, pks: list[int]
) -> None:
    """Falha de validação (coluna nova) interrompe a cadeia; corrigida a origem, a reexecução fecha o lote."""
    batch = new_batch()
    ruim = pg_city(pks[0])
    ruim["_airbyte_data"]["coluna_nova"] = 1
    _run(ctl_conn, batch, [dump(ruim)], stop_after="validate")
    assert _final_state(ctl_conn, batch)["files"][0]["state"] == "falhou"
    with pytest.raises(pymssql.Error, match="lote incompleto"):
        ctl_conn.cursor().execute("EXEC dw.sp_load_ledger %s", (batch,))

    _run(ctl_conn, batch, _lines(pks), stop_after=None)

    state = _final_state(ctl_conn, batch)
    assert state["files"][0]["state"] == "aplicado"
    assert state["ledger"] == 5


def test_repetir_a_cadeia_inteira_nao_muda_o_estado(
    ctl_conn: pymssql.Connection, pks: list[int]
) -> None:
    batch = new_batch()
    _run(ctl_conn, batch, _lines(pks), stop_after=None)
    antes = _final_state(ctl_conn, batch)
    _run(ctl_conn, batch, _lines(pks), stop_after=None)

    assert _final_state(ctl_conn, batch) == antes


def test_queda_no_meio_do_mark_applied_com_varios_arquivos(
    ctl_conn: pymssql.Connection, pks: list[int]
) -> None:
    """Um arquivo já `aplicado` e outro ainda `carregado`: a reexecução termina o lote sem duplicar o ledger."""
    batch = new_batch()
    cur = ctl_conn.cursor()
    for i, file in enumerate(("prova/cities/a.jsonl.gz", "prova/cities/b.jsonl.gz")):
        discover(ctl_conn, batch, PG_CITIES, file)
        insert_lines(ctl_conn, _lines(pks[i * 2 : i * 2 + 2]))
        cur.execute("EXEC stg.sp_load_file %s, %s, %s", (batch, PG_CITIES, file))
    cur.execute("EXEC dw.sp_load_ledger %s", (batch,))
    cur.execute(
        "EXEC ctl.sp_set_state %s, %s, %s, 'aplicado'",
        (batch, PG_CITIES, "prova/cities/a.jsonl.gz"),
    )

    cur.execute("EXEC dw.sp_apply_batch %s", (batch,))

    cur.execute("SELECT state FROM ctl.load_file WHERE batch_id = %s", (batch,))
    assert {r[0] for r in cur.fetchall()} == {"aplicado"}
    assert scalar(ctl_conn, "SELECT COUNT(*) FROM dw.event_ledger WHERE batch_id = %s", batch) == 4
