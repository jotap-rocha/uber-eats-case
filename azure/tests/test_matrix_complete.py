"""Task 16: a matriz do veredito está preenchida, cada linha tem evidência e a evidência só tem agregados."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MATRIX = ROOT / "azure" / "docs" / "MATRIZ_VEREDITO_FINANCEIRO.md"
EVIDENCE = ROOT / ".claude/projetos/azure-warehouse/evidencias/tasks/16/matriz.json"
ROW = re.compile(r"^\| (P[1-6]|C[1-4]) \|", re.MULTILINE)
# Marcas de registro cru: e-mail, telefone, placa, nome de teste. A evidência só pode ter números e rótulos.
RAW = re.compile(r"@|SENTINELA|Fulano|exemplo\.invalid|\d{10,}")


def _rows() -> list[list[str]]:
    lines = [ln for ln in MATRIX.read_text(encoding="utf-8").splitlines() if ROW.match(ln)]
    return [[c.strip() for c in ln.strip().strip("|").split("|")] for ln in lines]


def test_no_placeholders() -> None:
    text = MATRIX.read_text(encoding="utf-8")
    assert "etapa B" not in text
    rows = _rows()
    assert [r[0] for r in rows] == ["P1", "P2", "P3", "P4", "P5", "P6", "C1", "C2", "C3", "C4"]
    for r in rows:
        assert all(cell and cell != "_task_" for cell in r), r[0]
        assert r[4].startswith("0 "), (
            f"{r[0]}: tolerância diferente de 0 exige justificativa na linha"
        )


def test_evidence_present_and_clean() -> None:
    data = json.loads(EVIDENCE.read_text(encoding="utf-8"))
    ids = {r[0] for r in _rows()}
    assert ids <= set(data["linhas"])
    for qid in ids:
        linha = data["linhas"][qid]
        assert linha["obtido"], f"{qid}: sem evidência"
        assert linha["ok"] is True, qid
        assert linha["obtido"] == linha["esperado"], qid
    assert data["linhas"]["C2_depois_da_mudanca"]["ok"] is True
    assert not RAW.search(EVIDENCE.read_text(encoding="utf-8"))
