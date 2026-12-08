"""Teste da Task 17 (ac7): procedimento de recuperação cobre os 6 cenários do PRD."""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
RECOVERY_DOC = REPO_ROOT / "azure" / "docs" / "RECUPERACAO_LAKEHOUSE.md"

REQUIRED_SCENARIOS: tuple[tuple[str, str], ...] = (
    ("tabela_isolada", r"tabela\s+isolada"),
    ("jsonl_malformado", r"json(?:l)?\s+malformado|_rescued_data"),
    ("minio_indisponivel", r"minio.*indispon[ií]vel|indispon[ií]vel"),
    ("mudanca_schema", r"mudan[cç]a\s+de\s+schema"),
    ("reexecucao_codigo", r"reexecu[cç][aã]o\s+ap[oó]s\s+mudan[cç]a\s+de\s+c[oó]digo"),
    ("falha_conferencias", r"falha\s+nas\s+confer[eê]ncias"),
)


def test_recovery_covers_six_scenarios() -> None:
    """ac7: `RECUPERACAO_LAKEHOUSE.md` cobre explicitamente todos os 6 cenários operacionais do PRD."""
    assert RECOVERY_DOC.is_file(), f"documento de recuperação ausente: {RECOVERY_DOC}"
    text = RECOVERY_DOC.read_text(encoding="utf-8")

    for name, pattern in REQUIRED_SCENARIOS:
        assert re.search(pattern, text, re.IGNORECASE), (
            f"cenário obrigatório `{name}` ausente em {RECOVERY_DOC.name}"
        )
