"""Task 06 (azure-kappa): validação da matriz de veredito e das consultas de referência."""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
MATRIZ_PATH = REPO_ROOT / "azure/docs/MATRIZ_VEREDITO_OPERACAO.md"
REF_SQL_PATH = REPO_ROOT / "azure/kappa/matrix/reference_queries.sql"


def test_matriz_operacao_covers_a1_to_a10_and_c1_to_c3() -> None:
    text = MATRIZ_PATH.read_text(encoding="utf-8")
    for code in ("A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9", "A10", "C1", "C2", "C3"):
        assert f"| {code} |" in text, f"critério ausente na matriz: {code}"
    assert "cliente-operacao" in text
    assert "resolve parcialmente" in text


def test_reference_queries_are_read_only_and_use_ubereats_schema() -> None:
    sql = REF_SQL_PATH.read_text(encoding="utf-8")
    upper = sql.upper()
    assert "SET SEARCH_PATH TO UBEREATS;" in upper
    for dml in ("INSERT ", "UPDATE ", "DELETE ", "DROP ", "TRUNCATE ", "ALTER "):
        assert dml not in upper, f"comando de escrita proibido em reference_queries.sql: {dml}"
    lower = sql.lower()
    assert "from customers" not in lower and "join customers" not in lower
    assert "from drivers" not in lower and "join drivers" not in lower
