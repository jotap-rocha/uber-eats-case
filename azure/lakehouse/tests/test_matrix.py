"""Testes da Task 07 (azure-lakehouse): matriz do veredito preenchida.

Cobre ac1 (A1 a A9 com consulta de referência e esperado preenchidos; sem '_a preencher_'),
ac2 (tolerâncias iguais à seção 2 dos objetivos), ac3 (P1 a P5 ligadas a tabelas e critérios)
e ac4 (cada consulta citada na matriz existe em `azure/matrix/lakehouse_reference.sql`).
"""

from __future__ import annotations

import re
from pathlib import Path

from reference_export import DEFAULT_SQL_PATH, parse_named_queries

REPO_ROOT = Path(__file__).resolve().parents[3]
MATRIX_PATH = REPO_ROOT / "azure" / "docs" / "MATRIZ_VEREDITO_LAKEHOUSE.md"

ROW_RE = re.compile(r"^\|\s*(A[1-9])\s*\|(.*)$")
QUESTION_RE = re.compile(r"^\|\s*(P[1-5])\s*\|(.*)$")
QUERY_REF_RE = re.compile(r"`@id\s+([A-Z0-9_]+)`")


def _matrix_text() -> str:
    assert MATRIX_PATH.is_file(), f"matriz ausente: {MATRIX_PATH}"
    return MATRIX_PATH.read_text(encoding="utf-8")


def _parse_criteria_rows() -> dict[str, list[str]]:
    rows: dict[str, list[str]] = {}
    for line in _matrix_text().splitlines():
        match = ROW_RE.match(line.strip())
        if match:
            cid = match.group(1)
            cells = [cell.strip() for cell in match.group(2).strip().rstrip("|").split("|")]
            rows[cid] = cells
    return rows


def test_all_criteria_filled() -> None:
    """ac1: toda linha A1 a A9 tem consulta de referência e esperado preenchidos; sem '_a preencher_'."""
    text = _matrix_text()
    assert "_a preencher_" not in text.lower(), "matriz ainda contém '_a preencher_'"

    rows = _parse_criteria_rows()
    expected_ids = {f"A{i}" for i in range(1, 10)}
    assert set(rows.keys()) == expected_ids, f"critérios ausentes: {expected_ids - set(rows.keys())}"

    for cid, cells in rows.items():
        # Colunas: Critério | Como se mede | Consulta de referência | Esperado | Tolerância | Evidência
        assert len(cells) == 6, f"{cid}: esperava 6 colunas após o ID, obteve {len(cells)}"
        consulta, esperado, _tolerancia, evidencia = cells[2], cells[3], cells[4], cells[5]
        assert consulta and "_a preencher_" not in consulta.lower(), f"{cid}: consulta vazia"
        assert esperado and "_a preencher_" not in esperado.lower(), f"{cid}: esperado vazio"
        assert "pendente de execução" in evidencia.lower(), (
            f"{cid}: evidência deve permanecer 'pendente de execução' antes do Job no DEV"
        )


def test_tolerances_match_objectives() -> None:
    """ac2: tolerâncias coincidem com a seção 2 dos objetivos (0 linhas, R$ 0,00, 100% no A7)."""
    rows = _parse_criteria_rows()
    assert "0 linhas" in rows["A1"][4]
    assert "R$ 0,00" in rows["A2"][4]
    assert "0 divergências" in rows["A3"][4]
    assert "R$ 0,00" in rows["A4"][4]
    assert "0 divergências" in rows["A5"][4]
    assert "0 divergências" in rows["A6"][4]
    assert "100%" in rows["A7"][4]
    assert "0 divergências" in rows["A8"][4]
    assert "0 diferenças" in rows["A9"][4]


def test_questions_mapped() -> None:
    """ac3: P1 a P5 estão ligadas às tabelas (G1, G2, G3) e aos critérios correspondentes."""
    questions: dict[str, list[str]] = {}
    for line in _matrix_text().splitlines():
        match = QUESTION_RE.match(line.strip())
        if match:
            qid = match.group(1)
            cells = [cell.strip() for cell in match.group(2).strip().rstrip("|").split("|")]
            questions[qid] = cells

    expected = {
        "P1": ("G1", ("A1", "A2")),
        "P2": ("G1", ("A2", "A3", "A4")),
        "P3": ("G1", ("A5",)),
        "P4": ("G2", ("A6",)),
        "P5": ("G3", ("A7",)),
    }
    assert set(questions.keys()) == set(expected.keys())
    for qid, (table, crits) in expected.items():
        cells = questions[qid]
        assert cells[1] == table, f"{qid}: tabela {cells[1]} != {table}"
        for crit in crits:
            assert crit in cells[2], f"{qid}: critério {crit} ausente em {cells[2]}"


def test_queries_exist() -> None:
    """ac4: toda consulta `@id ...` citada na matriz existe em `azure/matrix/lakehouse_reference.sql`."""
    available = set(parse_named_queries(DEFAULT_SQL_PATH).keys())
    cited = set(QUERY_REF_RE.findall(_matrix_text()))
    assert cited, "nenhuma consulta `@id ...` citada na matriz"
    missing = cited - available
    assert not missing, f"consultas citadas na matriz mas ausentes no SQL: {sorted(missing)}"
    # Garante cobertura das consultas principais da referência.
    for core in (
        "G1_ATENDIMENTOS",
        "A2_RECEITA_MES_CIDADE_CAUSA",
        "A4_PERDA_CONTROLAVEL_MES",
        "G2_RESTAURANTES_MES",
        "G3_RUPTURAS",
        "A8_STATUS_INTERVALOS_RESUMO",
    ):
        assert core in cited, f"consulta principal {core} não citada na matriz"
