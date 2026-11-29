"""Adaptador do T-SQL do Synapse para o SQL Server local (gate pesado) e divisor de lotes `GO`.

Os scripts de azure/sql/ são escritos para o Synapse Dedicated. O SQL Server local não conhece as cláusulas
`WITH (DISTRIBUTION = ..., HEAP | CLUSTERED COLUMNSTORE INDEX)` nem `NOT ENFORCED`; o adaptador só as remove,
sem reescrever lógica. O que o adaptador esconde (distribuição, restrições não impostas) só se prova no Synapse.
"""

from __future__ import annotations

import pytest
from warehouse_tools.tsql_local import split_batches, to_local


def test_split_batches_on_go_lines() -> None:
    sql = "SELECT 1;\nGO\nSELECT 2;\ngo\n\nSELECT 3;\n"
    assert split_batches(sql) == ["SELECT 1;", "SELECT 2;", "SELECT 3;"]


def test_split_batches_ignores_go_inside_text_and_empty_batches() -> None:
    sql = "SELECT 'GO';\nGO\nGO\n-- GO em comentário não separa\nSELECT 2;\n"
    assert split_batches(sql) == ["SELECT 'GO';", "-- GO em comentário não separa\nSELECT 2;"]


@pytest.mark.parametrize(
    ("synapse", "expected"),
    [
        (
            "CREATE TABLE ctl.t (id INT) WITH (DISTRIBUTION = ROUND_ROBIN, HEAP);",
            "CREATE TABLE ctl.t (id INT);",
        ),
        (
            "CREATE TABLE dw.f (id INT) WITH (DISTRIBUTION = HASH(id), CLUSTERED COLUMNSTORE INDEX);",
            "CREATE TABLE dw.f (id INT);",
        ),
        (
            "CREATE TABLE dw.d (id INT) WITH (DISTRIBUTION = REPLICATE);",
            "CREATE TABLE dw.d (id INT);",
        ),
        (
            "CREATE TABLE t (id INT, PRIMARY KEY NONCLUSTERED (id) NOT ENFORCED);",
            "CREATE TABLE t (id INT, PRIMARY KEY NONCLUSTERED (id));",
        ),
    ],
)
def test_to_local_removes_synapse_only_clauses(synapse: str, expected: str) -> None:
    assert to_local(synapse) == expected


def test_to_local_keeps_unrelated_with_clauses_and_text() -> None:
    sql = (
        "SELECT * FROM t WITH (NOLOCK);\n"
        "CREATE VIEW v WITH SCHEMABINDING AS SELECT 1 AS x;\n"
        "SELECT 'WITH (DISTRIBUTION = ROUND_ROBIN)' AS texto, 'NOT ENFORCED' AS outro;"
    )
    assert to_local(sql) == sql


def test_to_local_is_idempotent() -> None:
    sql = "CREATE TABLE t (id INT, PRIMARY KEY NONCLUSTERED (id) NOT ENFORCED) WITH (DISTRIBUTION = ROUND_ROBIN, HEAP);"
    once = to_local(sql)
    assert to_local(once) == once


def test_apostrophe_in_a_comment_does_not_break_literal_masking() -> None:
    sql = "-- não é o fim do 'mundo\nCREATE TABLE t (id INT) WITH (DISTRIBUTION = ROUND_ROBIN);\nSELECT 'ok';"
    assert to_local(sql) == "-- não é o fim do 'mundo\nCREATE TABLE t (id INT);\nSELECT 'ok';"


def test_comments_are_never_rewritten() -> None:
    sql = "-- NOT ENFORCED e WITH (DISTRIBUTION = HASH(id)) em comentário\n/* NOT ENFORCED */\nSELECT 1;"
    assert to_local(sql) == sql


def test_go_inside_a_block_comment_does_not_split() -> None:
    sql = "SELECT 1;\n/* comentario\nGO\ncontinua */\nSELECT 2;\nGO\nSELECT 3;"
    assert split_batches(sql) == [
        "SELECT 1;\n/* comentario\nGO\ncontinua */\nSELECT 2;",
        "SELECT 3;",
    ]


def test_unclosed_with_raises_instead_of_dropping_the_rest_of_the_script() -> None:
    with pytest.raises(ValueError, match="WITH"):
        to_local("CREATE TABLE t (id INT) WITH (DISTRIBUTION = ROUND_ROBIN;\nSELECT 1;")


def test_keep_keys_false_removes_the_unenforced_primary_key() -> None:
    sql = (
        "CREATE TABLE t (id INT NOT NULL, v INT, CONSTRAINT pk_t PRIMARY KEY NONCLUSTERED (id) NOT ENFORCED)"
        " WITH (DISTRIBUTION = ROUND_ROBIN, HEAP);"
    )
    assert to_local(sql, keep_keys=False) == "CREATE TABLE t (id INT NOT NULL, v INT);"
    assert "PRIMARY KEY" in to_local(sql)
