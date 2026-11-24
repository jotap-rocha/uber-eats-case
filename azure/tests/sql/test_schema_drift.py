"""Task 10 / ac2: coluna adicionada, removida, renomeada, tipo alterado ou envelope alterado falham de forma controlada.

Falha controlada = o arquivo vai para `falhou` com o motivo, nada fica na `stg` e o `ctl` nunca marca
`carregado` nem `aplicado`.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import pymssql
import pytest
from stg_support import (
    PG_CITIES,
    clone,
    count_events,
    count_rejected,
    dump,
    load,
    new_batch,
    pg_city,
    scalar,
)

pytestmark = pytest.mark.sqlserver

Mutation = Callable[[dict[str, Any]], dict[str, Any]]


def _add_column(rec: dict[str, Any]) -> dict[str, Any]:
    rec["_airbyte_data"]["nova_coluna"] = "x"
    return rec


def _drop_column(rec: dict[str, Any]) -> dict[str, Any]:
    del rec["_airbyte_data"]["state_code"]
    return rec


def _rename_column(rec: dict[str, Any]) -> dict[str, Any]:
    data = rec["_airbyte_data"]
    data["uf"] = data.pop("state_code")
    return rec


def _change_type(rec: dict[str, Any]) -> dict[str, Any]:
    rec["_airbyte_data"]["city_id"] = "texto-no-lugar-de-numero"
    return rec


def _change_case(rec: dict[str, Any]) -> dict[str, Any]:
    data = rec["_airbyte_data"]
    data["CITY_ID"] = data.pop("city_id")
    return rec


def _envelope_extra_key(rec: dict[str, Any]) -> dict[str, Any]:
    rec["_airbyte_novo"] = 1
    return rec


def _envelope_missing_key(rec: dict[str, Any]) -> dict[str, Any]:
    del rec["_airbyte_meta"]
    return rec


def _envelope_data_not_object(rec: dict[str, Any]) -> dict[str, Any]:
    rec["_airbyte_data"] = "texto"
    return rec


CASES = {
    "coluna adicionada": (_add_column, "nao prevista"),
    "coluna removida": (_drop_column, "ausente"),
    "coluna renomeada": (_rename_column, "nao prevista"),
    "tipo alterado": (_change_type, "tipo"),
    "caixa do nome alterada": (_change_case, "nao prevista"),
    "chave nova no envelope": (_envelope_extra_key, "envelope"),
    "chave do envelope faltando": (_envelope_missing_key, "envelope"),
    "_airbyte_data nao e objeto": (_envelope_data_not_object, "envelope"),
}


@pytest.mark.parametrize("case", CASES)
def test_mudanca_na_origem_falha_de_forma_controlada(
    ctl_conn: pymssql.Connection, case: str
) -> None:
    mutate, expected = CASES[case]
    batch = new_batch()
    base = [dump(pg_city(i, lsn=16790000000 + i)) for i in range(1, 6)]
    changed = dump(mutate(clone(json.loads(base[-1]))))
    result = load(ctl_conn, batch, PG_CITIES, [*base[:-1], changed])

    assert result["state"] == "falhou", case
    assert expected in result["error_message"], result["error_message"]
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


def test_depois_de_ajustar_o_contrato_a_execucao_seguinte_recupera_o_lote(
    ctl_conn: pymssql.Connection,
) -> None:
    """O arquivo `falhou` volta a `carregando` e carrega quando a origem volta ao contrato."""
    batch = new_batch()
    ruim = [dump(_add_column(pg_city(1)))]
    assert load(ctl_conn, batch, PG_CITIES, ruim)["state"] == "falhou"

    bom = [dump(pg_city(1))]
    assert load(ctl_conn, batch, PG_CITIES, bom)["state"] == "carregado"
    assert count_events(ctl_conn, batch) == 1
