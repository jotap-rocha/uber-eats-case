"""Task 01 / ac3: lint T-SQL que barra construções proibidas no Synapse Dedicated.

Regras (PRD azure-warehouse + documentação do Dedicated SQL pool):
- trigger e UDF escalar: proibidos pelo projeto (rule azure-warehouse-sql);
- `OPENROWSET`, `MERGE ... OUTPUT` e `MERGE ... USING (VALUES ...)`: não suportados no Dedicated;
- `MERGE` em geral: só aviso (as restrições são confirmadas no teste do Synapse, D19).
"""

from __future__ import annotations

from pathlib import Path

import sqlglot
from sqlglot.tokens import TokenType
from warehouse_tools.sql_lint import has_errors, lint_numbered_scripts, lint_tsql

REPO_ROOT = Path(__file__).resolve().parents[2]


def _rules(sql: str, severity: str = "error") -> set[str]:
    return {f.rule for f in lint_tsql(sql) if f.severity == severity}


def test_blocks_forbidden_constructs() -> None:
    assert "trigger" in _rules("CREATE TRIGGER trg ON dbo.t AFTER INSERT AS SELECT 1;")
    assert "trigger" in _rules("CREATE OR ALTER TRIGGER trg ON dbo.t AFTER INSERT AS SELECT 1;")
    assert "scalar-udf" in _rules(
        "CREATE FUNCTION dw.f(@x INT) RETURNS INT AS BEGIN RETURN @x + 1; END;"
    )
    assert "openrowset" in _rules("SELECT * FROM OPENROWSET(BULK 'x', FORMAT='CSV') AS r;")
    assert "merge-output" in _rules(
        "MERGE dw.t AS d USING stg.t AS s ON d.id = s.id "
        "WHEN MATCHED THEN UPDATE SET d.v = s.v OUTPUT $action;"
    )
    assert "merge-values-source" in _rules(
        "MERGE dw.t AS d USING (VALUES (1, 2)) AS s(id, v) ON d.id = s.id "
        "WHEN NOT MATCHED THEN INSERT (id, v) VALUES (s.id, s.v);"
    )


def test_reports_line_numbers() -> None:
    sql = "SELECT 1;\n\nCREATE TRIGGER trg ON dbo.t AFTER INSERT AS SELECT 1;\n"
    finding = next(f for f in lint_tsql(sql) if f.rule == "trigger")
    assert finding.line == 3


def test_accepts_valid_script() -> None:
    sql = """
    IF NOT EXISTS (SELECT 1 FROM sys.schemas WHERE name = 'stg') EXEC('CREATE SCHEMA stg');
    CREATE TABLE stg.orders (id BIGINT NOT NULL, payload NVARCHAR(MAX))
    WITH (HEAP, DISTRIBUTION = ROUND_ROBIN);
    CREATE FUNCTION dw.inline_tvf(@x INT) RETURNS TABLE AS RETURN (SELECT @x AS v);
    CREATE TABLE dw.t WITH (DISTRIBUTION = HASH(id)) AS SELECT id FROM stg.orders;
    """
    assert not has_errors(lint_tsql(sql))


def test_multi_statement_table_function_is_not_scalar() -> None:
    sql = "CREATE FUNCTION dw.f() RETURNS @r TABLE (v INT) AS BEGIN RETURN; END;"
    assert "scalar-udf" not in _rules(sql)


def test_merge_alone_is_only_a_warning() -> None:
    sql = (
        "MERGE dw.t AS d USING stg.t AS s ON d.id = s.id "
        "WHEN MATCHED THEN UPDATE SET d.v = s.v "
        "WHEN NOT MATCHED THEN INSERT (id, v) VALUES (s.id, s.v);"
    )
    findings = lint_tsql(sql)
    assert not has_errors(findings)
    assert "merge-dedicated-restrictions" in {f.rule for f in findings if f.severity == "warning"}


def test_ignores_comments_and_strings() -> None:
    sql = """
    -- CREATE TRIGGER nao_conta
    /* OPENROWSET tambem nao */
    SELECT 'CREATE TRIGGER fake' AS texto;
    """
    assert lint_tsql(sql) == []


def test_repo_scripts() -> None:
    """Todo script numerado de azure/sql/ passa no lint (os legados não-numerados ficam de fora).

    Hoje ainda não há `NNN_*.sql`: o teste fica ativo para o primeiro script da task 04 em diante.
    """
    results = lint_numbered_scripts(REPO_ROOT / "azure" / "sql")
    bad = {str(p): f for p, f in results.items() if has_errors(f)}
    assert not bad, bad


def test_numbered_scripts_filter_and_report(tmp_path: Path) -> None:
    (tmp_path / "001_ok.sql").write_text("SELECT 1;\n", encoding="utf-8")
    (tmp_path / "002_bad.sql").write_text(
        "CREATE TRIGGER trg ON dbo.t AFTER INSERT AS SELECT 1;\n", encoding="utf-8"
    )
    (tmp_path / "legado.sql").write_text(
        "CREATE TRIGGER legado ON dbo.t AFTER INSERT AS SELECT 1;\n", encoding="utf-8"
    )
    results = lint_numbered_scripts(tmp_path)
    assert sorted(p.name for p in results) == ["001_ok.sql", "002_bad.sql"]
    assert not has_errors(results[tmp_path / "001_ok.sql"])
    assert has_errors(results[tmp_path / "002_bad.sql"])


def test_missing_sql_dir_returns_empty(tmp_path: Path) -> None:
    assert lint_numbered_scripts(tmp_path / "nao_existe") == {}


def test_unterminated_literal_is_reported_not_raised() -> None:
    findings = lint_tsql("SELECT 'sem fechar")
    assert [f.rule for f in findings] == ["tokenize"]
    assert has_errors(findings)


def test_dynamic_sql_is_only_a_warning() -> None:
    """Limite conhecido: o conteúdo do literal não é analisado; o lint só avisa."""
    findings = lint_tsql("EXEC('CREATE TRIGGER escondido ON dbo.t AFTER INSERT AS SELECT 1');")
    assert not has_errors(findings)
    assert [f.rule for f in findings] == ["dynamic-sql"]
    assert [f.rule for f in lint_tsql("EXEC sp_executesql N'SELECT 1';")] == ["dynamic-sql"]


def test_create_or_alter_trigger_is_reported_once() -> None:
    findings = lint_tsql("CREATE OR ALTER TRIGGER trg ON dbo.t AFTER INSERT AS SELECT 1;")
    assert [f.rule for f in findings] == ["trigger"]


def test_bracketed_identifier_named_merge_is_not_a_merge() -> None:
    assert lint_tsql("SELECT [Merge] FROM dw.t;") == []


def test_exec_with_variable_also_warns_about_dynamic_sql() -> None:
    findings = lint_tsql("DECLARE @sql NVARCHAR(MAX) = 'SELECT 1'; EXEC (@sql);")
    assert not has_errors(findings)
    assert "dynamic-sql" in {f.rule for f in findings}


def test_exec_of_stored_procedure_is_not_dynamic_sql() -> None:
    assert lint_tsql("EXEC ctl.sp_mark_batch @batch_id = 1;") == []


_INEXACT_TYPES = {"FLOAT", "REAL", "DOUBLE", "MONEY", "SMALLMONEY"}


def _inexact_types(sql: str) -> list[str]:
    """Tipos numéricos inexatos usados no script (tokens; comentário e texto não contam)."""
    return [
        token.text.upper()
        for token in sqlglot.tokenize(sql, read="tsql")
        if token.text.upper() in _INEXACT_TYPES
        and token.token_type
        not in {TokenType.STRING, TokenType.NATIONAL_STRING, TokenType.IDENTIFIER}
    ]


def test_no_float_money() -> None:
    """Task 12 / ac3: valor monetário é `DECIMAL`; nenhum script numerado usa FLOAT, REAL ou MONEY."""
    scripts = sorted((REPO_ROOT / "azure" / "sql").glob("[0-9][0-9][0-9]_*.sql"))
    assert scripts, "nenhum script numerado encontrado"
    for script in scripts:
        achados = _inexact_types(script.read_text(encoding="utf-8"))
        assert not achados, f"{script.name} usa tipo inexato: {achados}"


def test_float_money_check_catches_float_and_ignores_comments() -> None:
    assert _inexact_types("CREATE TABLE dw.t (amount FLOAT NOT NULL);") == ["FLOAT"]
    assert _inexact_types("CREATE TABLE dw.t (a REAL, b MONEY);") == ["REAL", "MONEY"]
    assert _inexact_types("-- FLOAT no comentario\nSELECT 'FLOAT' AS x; SELECT 1;") == []
    assert _inexact_types("CREATE TABLE dw.t (amount DECIMAL(12, 2) NOT NULL);") == []
