"""Task 04 / ac1: os scripts aplicam duas vezes no SQL Server local sem erro e sem mudança de estado.

Gate pesado (container SQL Server local, `pytest -m sqlserver`).
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

import pymssql
import pytest
from warehouse_tools.sql_apply import apply_numbered_scripts, numbered_scripts

pytestmark = pytest.mark.sqlserver

SQL_DIR = Path(__file__).resolve().parents[3] / "azure" / "sql"


def _snapshot(conn: pymssql.Connection) -> dict[str, object]:
    """Objetos, definições de código e conteúdo das tabelas de controle: tudo que 'estado' significa aqui."""
    cur = conn.cursor()
    cur.execute(
        "SELECT s.name, o.name, o.type FROM sys.objects o JOIN sys.schemas s ON s.schema_id = o.schema_id "
        "WHERE s.name IN ('stg', 'dw', 'ctl') AND o.is_ms_shipped = 0 ORDER BY 1, 2"
    )
    objects = cur.fetchall()
    cur.execute(
        "SELECT s.name, o.name, OBJECT_DEFINITION(o.object_id) FROM sys.objects o "
        "JOIN sys.schemas s ON s.schema_id = o.schema_id "
        "WHERE s.name IN ('stg', 'dw', 'ctl') AND o.type IN ('P', 'V') ORDER BY 1, 2"
    )
    definitions = cur.fetchall()
    cur.execute("SELECT from_state, to_state FROM ctl.state_transition ORDER BY 1, 2")
    transitions = cur.fetchall()
    cur.execute(
        "SELECT batch_id, table_name, file_name, state, rows_loaded, amount_sum FROM ctl.load_file ORDER BY 1, 2, 3"
    )
    files = cur.fetchall()
    cur.execute("SELECT COUNT(*) FROM ctl.load_file_log")
    log_rows = cur.fetchone()
    return {
        "objects": objects,
        "definitions": definitions,
        "transitions": transitions,
        "files": files,
        "log_rows": log_rows,
    }


def test_there_are_numbered_scripts_to_apply() -> None:
    names = [p.name for p in numbered_scripts(SQL_DIR)]
    assert names, "nenhum script NNN_*.sql em azure/sql"
    assert names == sorted(names)


@pytest.mark.parametrize(
    "keep_keys", [True, False], ids=["chaves-impostas", "sem-chaves-como-synapse"]
)
def test_applying_twice_changes_nothing(
    new_db: Callable[[], pymssql.Connection], keep_keys: bool
) -> None:
    conn = new_db()
    first = apply_numbered_scripts(conn.cursor(), SQL_DIR, keep_keys=keep_keys)
    snapshot_once = _snapshot(conn)
    second = apply_numbered_scripts(conn.cursor(), SQL_DIR, keep_keys=keep_keys)
    assert first == second
    assert _snapshot(conn) == snapshot_once
    assert snapshot_once["objects"], "o snapshot não pode ser vazio"


def test_reapplying_never_resets_data_already_loaded(
    new_db: Callable[[], pymssql.Connection],
) -> None:
    """Idempotente = reaplicar a estrutura não pode apagar nem regredir o estado de um lote em andamento."""
    conn = new_db()
    apply_numbered_scripts(conn.cursor(), SQL_DIR, keep_keys=False)
    cur = conn.cursor()
    cur.execute("EXEC ctl.sp_discover_file %s, %s, %s", ("run-1", "orders", "a.jsonl"))
    cur.execute(
        "EXEC ctl.sp_set_state %s, %s, %s, %s, %s, %s, %s, %s",
        ("run-1", "orders", "a.jsonl", "carregando", None, None, None, None),
    )
    cur.execute(
        "EXEC ctl.sp_set_state %s, %s, %s, %s, %s, %s, %s, %s",
        ("run-1", "orders", "a.jsonl", "carregado", 10, 0, Decimal("99.90"), None),
    )
    before = _snapshot(conn)
    apply_numbered_scripts(conn.cursor(), SQL_DIR, keep_keys=False)
    apply_numbered_scripts(conn.cursor(), SQL_DIR, keep_keys=False)
    after = _snapshot(conn)
    assert after == before
    assert after["files"] == [("run-1", "orders", "a.jsonl", "carregado", 10, Decimal("99.90"))]


def test_schemas_exist_after_apply(new_db: Callable[[], pymssql.Connection]) -> None:
    conn = new_db()
    apply_numbered_scripts(conn.cursor(), SQL_DIR)
    cur = conn.cursor()
    cur.execute("SELECT name FROM sys.schemas WHERE name IN ('stg', 'dw', 'ctl')")
    assert {row[0] for row in cur.fetchall()} == {"stg", "dw", "ctl"}
