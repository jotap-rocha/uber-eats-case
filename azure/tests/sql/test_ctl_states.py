"""Task 04 / ac2: a máquina de estados do `ctl` aceita só as transições válidas; recarga do mesmo lote não duplica.

Gate pesado (container SQL Server local, `pytest -m sqlserver`): prova a LÓGICA dos procedures. Distribuição,
constraints não impostas e a sintaxe aceita pelo Synapse só se provam no teste do Synapse (D19).
"""

from __future__ import annotations

import uuid
from decimal import Decimal

import pymssql
import pytest

pytestmark = pytest.mark.sqlserver

ALLOWED = {
    ("descoberto", "carregando"),
    ("descoberto", "falhou"),
    ("carregando", "carregado"),
    ("carregando", "falhou"),
    ("carregado", "aplicado"),
    ("carregado", "rejeitado"),
    ("carregado", "falhou"),
    ("falhou", "carregando"),
    ("rejeitado", "carregando"),
}
ERR_NOT_DISCOVERED, ERR_INVALID_TRANSITION, ERR_NEEDS_COUNTS = 50001, 50002, 50004


@pytest.fixture
def batch() -> str:
    return f"airbyte-run-{uuid.uuid4().hex[:8]}"


def _scalar(conn: pymssql.Connection, sql: str, *params: object) -> object:
    cur = conn.cursor()
    cur.execute(sql, params)
    row = cur.fetchone()
    return None if row is None else row[0]


def _discover(
    conn: pymssql.Connection, batch: str, table: str = "orders", file: str = "a.jsonl"
) -> None:
    conn.cursor().execute("EXEC ctl.sp_discover_file %s, %s, %s", (batch, table, file))


def _set(
    conn: pymssql.Connection,
    batch: str,
    state: str,
    *,
    table: str = "orders",
    file: str = "a.jsonl",
    rows_loaded: int | None = None,
    rows_rejected: int | None = None,
    amount: Decimal | None = None,
    error: str | None = None,
) -> None:
    conn.cursor().execute(
        "EXEC ctl.sp_set_state %s, %s, %s, %s, %s, %s, %s, %s",
        (batch, table, file, state, rows_loaded, rows_rejected, amount, error),
    )


def _state(
    conn: pymssql.Connection, batch: str, table: str = "orders", file: str = "a.jsonl"
) -> object:
    return _scalar(
        conn,
        "SELECT state FROM ctl.load_file WHERE batch_id = %s AND table_name = %s AND file_name = %s",
        batch,
        table,
        file,
    )


def _error_number(excinfo: pytest.ExceptionInfo[pymssql.Error]) -> int:
    return int(excinfo.value.args[0])


def test_transition_table_has_exactly_the_documented_transitions(
    ctl_conn: pymssql.Connection,
) -> None:
    cur = ctl_conn.cursor()
    cur.execute("SELECT from_state, to_state FROM ctl.state_transition")
    assert set(cur.fetchall()) == ALLOWED
    assert _scalar(ctl_conn, "SELECT COUNT(*) FROM ctl.state_transition") == len(ALLOWED)


def test_discover_creates_the_file_in_state_descoberto(
    ctl_conn: pymssql.Connection, batch: str
) -> None:
    _discover(ctl_conn, batch)
    assert _state(ctl_conn, batch) == "descoberto"


def test_discovering_the_same_file_again_does_not_duplicate_or_reset(
    ctl_conn: pymssql.Connection, batch: str
) -> None:
    """Recarga do mesmo lote: a chave lote x tabela x arquivo é única e o estado atual é preservado."""
    _discover(ctl_conn, batch)
    _set(ctl_conn, batch, "carregando")
    _discover(ctl_conn, batch)
    _discover(ctl_conn, batch)
    assert _scalar(ctl_conn, "SELECT COUNT(*) FROM ctl.load_file WHERE batch_id = %s", batch) == 1
    assert _state(ctl_conn, batch) == "carregando"
    assert (
        _scalar(ctl_conn, "SELECT COUNT(*) FROM ctl.load_file_log WHERE batch_id = %s", batch) == 2
    )


def test_same_file_name_in_different_batches_or_tables_is_independent(
    ctl_conn: pymssql.Connection, batch: str
) -> None:
    other = f"{batch}-b"
    _discover(ctl_conn, batch)
    _discover(ctl_conn, other)
    _discover(ctl_conn, batch, table="payments")
    _set(ctl_conn, batch, "carregando")
    assert _state(ctl_conn, other) == "descoberto"
    assert _state(ctl_conn, batch, table="payments") == "descoberto"


def test_full_happy_path_records_counts_and_one_log_row_per_step(
    ctl_conn: pymssql.Connection, batch: str
) -> None:
    _discover(ctl_conn, batch)
    _set(ctl_conn, batch, "carregando")
    _set(ctl_conn, batch, "carregado", rows_loaded=100, rows_rejected=2, amount=Decimal("1234.56"))
    _set(ctl_conn, batch, "aplicado")
    cur = ctl_conn.cursor()
    cur.execute(
        "SELECT state, rows_loaded, rows_rejected, amount_sum, error_message FROM ctl.load_file WHERE batch_id = %s",
        (batch,),
    )
    assert cur.fetchone() == ("aplicado", 100, 2, Decimal("1234.56"), None)
    cur.execute("SELECT from_state, to_state FROM ctl.load_file_log WHERE batch_id = %s", (batch,))
    # Sem ORDER BY: no Synapse o IDENTITY não garante ordem; conferimos o conjunto de passos, um por transição.
    assert sorted(cur.fetchall(), key=str) == sorted(
        [
            (None, "descoberto"),
            ("descoberto", "carregando"),
            ("carregando", "carregado"),
            ("carregado", "aplicado"),
        ],
        key=str,
    )


@pytest.mark.parametrize(
    ("path", "bad_target"),
    [
        (["carregando"], "aplicado"),  # o arquivo só vira aplicado depois de carregado
        ([], "aplicado"),
        ([], "carregado"),
        (["carregando", "carregado", "aplicado"], "carregando"),  # aplicado é terminal
        (["carregando", "carregado", "aplicado"], "falhou"),
        (["carregando", "carregado"], "carregando"),
        (["carregando"], "rejeitado"),
        ([], "estado-inexistente"),
    ],
)
def test_invalid_transitions_are_rejected_and_leave_the_state_untouched(
    ctl_conn: pymssql.Connection, batch: str, path: list[str], bad_target: str
) -> None:
    _discover(ctl_conn, batch)
    for step in path:
        _set(ctl_conn, batch, step, rows_loaded=1 if step == "carregado" else None)
    before = _state(ctl_conn, batch)
    logs_before = _scalar(
        ctl_conn, "SELECT COUNT(*) FROM ctl.load_file_log WHERE batch_id = %s", batch
    )
    with pytest.raises(pymssql.Error) as excinfo:
        _set(ctl_conn, batch, bad_target, rows_loaded=1)
    assert _error_number(excinfo) == ERR_INVALID_TRANSITION
    assert _state(ctl_conn, batch) == before
    assert (
        _scalar(ctl_conn, "SELECT COUNT(*) FROM ctl.load_file_log WHERE batch_id = %s", batch)
        == logs_before
    )


def test_unknown_file_cannot_change_state(ctl_conn: pymssql.Connection, batch: str) -> None:
    with pytest.raises(pymssql.Error) as excinfo:
        _set(ctl_conn, batch, "carregando")
    assert _error_number(excinfo) == ERR_NOT_DISCOVERED
    assert _scalar(ctl_conn, "SELECT COUNT(*) FROM ctl.load_file WHERE batch_id = %s", batch) == 0


def test_carregado_requires_the_row_count(ctl_conn: pymssql.Connection, batch: str) -> None:
    _discover(ctl_conn, batch)
    _set(ctl_conn, batch, "carregando")
    with pytest.raises(pymssql.Error) as excinfo:
        _set(ctl_conn, batch, "carregado")
    assert _error_number(excinfo) == ERR_NEEDS_COUNTS
    assert _state(ctl_conn, batch) == "carregando"


def test_repeating_the_current_state_is_a_noop(ctl_conn: pymssql.Connection, batch: str) -> None:
    _discover(ctl_conn, batch)
    _set(ctl_conn, batch, "carregando")
    _set(ctl_conn, batch, "carregando")
    assert (
        _scalar(ctl_conn, "SELECT COUNT(*) FROM ctl.load_file_log WHERE batch_id = %s", batch) == 2
    )


def test_failed_file_can_be_retried_and_counts_are_reset(
    ctl_conn: pymssql.Connection, batch: str
) -> None:
    _discover(ctl_conn, batch)
    _set(ctl_conn, batch, "carregando")
    _set(ctl_conn, batch, "carregado", rows_loaded=10, amount=Decimal("5.00"))
    _set(ctl_conn, batch, "falhou", error="soma da stg diferente da origem")
    cur = ctl_conn.cursor()
    cur.execute("SELECT state, error_message FROM ctl.load_file WHERE batch_id = %s", (batch,))
    assert cur.fetchone() == ("falhou", "soma da stg diferente da origem")
    _set(ctl_conn, batch, "carregando")
    cur.execute(
        "SELECT state, rows_loaded, amount_sum, error_message FROM ctl.load_file WHERE batch_id = %s",
        (batch,),
    )
    assert cur.fetchone() == ("carregando", None, None, None), (
        "recarga zera contagens e erro anteriores"
    )


def test_rejected_file_can_be_reprocessed(ctl_conn: pymssql.Connection, batch: str) -> None:
    _discover(ctl_conn, batch)
    _set(ctl_conn, batch, "carregando")
    _set(ctl_conn, batch, "carregado", rows_loaded=10, rows_rejected=5)
    _set(ctl_conn, batch, "rejeitado", error="rejeitadas acima de 1% do lote")
    _set(ctl_conn, batch, "carregando")
    assert _state(ctl_conn, batch) == "carregando"


def test_pending_view_lists_everything_except_applied_files(
    ctl_conn: pymssql.Connection, batch: str
) -> None:
    for name, steps in {
        "done.jsonl": ["carregando", "carregado", "aplicado"],
        "half.jsonl": ["carregando"],
        "new.jsonl": [],
        "bad.jsonl": ["falhou"],
    }.items():
        _discover(ctl_conn, batch, file=name)
        for step in steps:
            _set(ctl_conn, batch, step, file=name, rows_loaded=1 if step == "carregado" else None)
    cur = ctl_conn.cursor()
    cur.execute("SELECT file_name, state FROM ctl.v_pending_files WHERE batch_id = %s", (batch,))
    assert dict(cur.fetchall()) == {
        "half.jsonl": "carregando",
        "new.jsonl": "descoberto",
        "bad.jsonl": "falhou",
    }


STATES = ["descoberto", "carregando", "carregado", "aplicado", "rejeitado", "falhou"]
PATH_TO = {
    "descoberto": [],
    "carregando": ["carregando"],
    "carregado": ["carregando", "carregado"],
    "aplicado": ["carregando", "carregado", "aplicado"],
    "rejeitado": ["carregando", "carregado", "rejeitado"],
    "falhou": ["falhou"],
}


@pytest.mark.parametrize("target", STATES)
@pytest.mark.parametrize("origin", STATES)
def test_every_state_pair_behaves_as_the_transition_table_says(
    ctl_conn: pymssql.Connection, batch: str, origin: str, target: str
) -> None:
    """Matriz 6x6: cada par (origem, destino) ou é uma transição permitida, ou o mesmo estado (no-op), ou falha."""
    _discover(ctl_conn, batch)
    for step in PATH_TO[origin]:
        _set(ctl_conn, batch, step, rows_loaded=1 if step == "carregado" else None)
    assert _state(ctl_conn, batch) == origin
    if origin == target:
        _set(ctl_conn, batch, target, rows_loaded=1)
        assert _state(ctl_conn, batch) == origin
    elif (origin, target) in ALLOWED:
        _set(ctl_conn, batch, target, rows_loaded=1)
        assert _state(ctl_conn, batch) == target
    else:
        with pytest.raises(pymssql.Error) as excinfo:
            _set(ctl_conn, batch, target, rows_loaded=1)
        assert _error_number(excinfo) == ERR_INVALID_TRANSITION
        assert _state(ctl_conn, batch) == origin


def test_state_is_stored_in_its_canonical_spelling(
    ctl_conn: pymssql.Connection, batch: str
) -> None:
    """A collation padrão não diferencia caixa: 'Carregando' passa na validação, mas grava 'carregando'."""
    _discover(ctl_conn, batch)
    _set(ctl_conn, batch, "Carregando")
    assert _state(ctl_conn, batch) == "carregando"


def test_unenforced_keys_are_really_absent_in_this_fixture(ctl_conn: pymssql.Connection) -> None:
    """Garante que os testes rodam como no Synapse: sem chave primária imposta em load_file."""
    count = _scalar(
        ctl_conn,
        "SELECT COUNT(*) FROM sys.key_constraints WHERE parent_object_id = OBJECT_ID('ctl.load_file')",
    )
    assert count == 0
