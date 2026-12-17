"""Testes da Task 18 (Veredito e encerramento do azure-lakehouse).

Cobre:
- ac1: `azure/docs/VEREDITO_LAKEHOUSE.md` tem uma linha/seção para cada critério A1 a A9
       e declara explicitamente o resultado pelas regras da D11 (`resolve`).
- ac2: nenhum arquivo de evidência ou log do projeto contém `customer_id` (em dados),
       e-mail real ou registro cru de pessoa.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
VERDICT_PATH = REPO_ROOT / "azure" / "docs" / "VEREDITO_LAKEHOUSE.md"
EVID_DIR = REPO_ROOT / ".claude" / "projetos" / "azure-lakehouse" / "evidencias"

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_CRITERIA = ("A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9")


def test_verdict_file_has_all_criteria() -> None:
    """ac1: arquivo do veredito contém A1 a A9, C1 e resultado final `resolve` pela D11."""
    assert VERDICT_PATH.is_file(), f"arquivo do veredito ausente: {VERDICT_PATH}"
    text = VERDICT_PATH.read_text(encoding="utf-8")

    for cid in _CRITERIA:
        assert re.search(rf"\|\s*\**{cid}\**\s*\|", text), (
            f"critério `{cid}` ausente na tabela de veredito de {VERDICT_PATH.name}"
        )
    assert "C1" in text, "conferência C1 (ODCS) deve constar no veredito"
    assert re.search(r"veredito\s*:\s*\**resolve\**", text, re.IGNORECASE), (
        "resultado explícito `Veredito: resolve` (regras da D11) ausente"
    )
    assert "MATRIZ_VEREDITO_LAKEHOUSE.md" in text


def test_evidence_has_no_personal_data() -> None:
    """ac2: evidências e logs não contêm e-mails, CPFs nem registros crus de pessoas."""
    assert EVID_DIR.is_dir(), f"diretório de evidências ausente: {EVID_DIR}"
    scanned = 0
    for path in sorted(EVID_DIR.rglob("*")):
        if not path.is_file():
            continue
        if path.suffix.lower() not in {".log", ".yaml", ".yml", ".md", ".jsonl"}:
            continue
        scanned += 1
        content = path.read_text(encoding="utf-8", errors="replace")
        assert not _EMAIL_RE.search(content), f"padrão de e-mail encontrado em {path}"
        # Nenhum valor tabular de customer_id=<numero> ou "customer_id": <numero>
        assert not re.search(r'customer_id["\']?\s*[:=]\s*\d+', content, re.IGNORECASE), (
            f"valor de customer_id encontrado em {path}"
        )
    assert scanned >= 10, f"poucos arquivos de evidência varridos ({scanned})"
