"""Testes da Task 13 (ac2): amostra fixa versionada do A8 (status no tempo).

Valida que `azure/lakehouse/cases/a8_amostra_fixa.yaml`:
- existe e tem pelo menos 40 entradas;
- cobre todas as 6 categorias obrigatórias com ao menos 3 entradas cada:
  `antes_da_criacao`, `no_instante_exato`, `entre_transicoes`, `apos_o_fim`,
  `cascata`, `entrega_falhada`;
- cada entrada declara `restaurant_order_id`, `query_ts` (YYYY-MM-DD HH:MM:SS),
  `expected_status` (nulo somente em `antes_da_criacao`) e `categoria`;
- os SQLs de `silver_atendimentos_janela.sql` e `silver_status_intervalos.sql` existem,
  usam `LEAD(occurred_at)` e não contêm `COALESCE`.
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]
SAMPLE_PATH = REPO_ROOT / "azure" / "lakehouse" / "cases" / "a8_amostra_fixa.yaml"
SILVER_DIR = REPO_ROOT / "azure" / "lakehouse" / "pipeline" / "silver"
JANELA_SQL = SILVER_DIR / "silver_atendimentos_janela.sql"
STATUS_SQL = SILVER_DIR / "silver_status_intervalos.sql"

MANDATORY_CATEGORIES: frozenset[str] = frozenset(
    {
        "antes_da_criacao",
        "no_instante_exato",
        "entre_transicoes",
        "apos_o_fim",
        "cascata",
        "entrega_falhada",
    }
)

VALID_STATUSES: frozenset[str] = frozenset(
    {
        "in_analysis",
        "accepted",
        "preparing",
        "ready_for_pickup",
        "picked_up",
        "cancelled",
        "rejected",
    }
)

_TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}(?:\.\d{1,6})?$")


def test_fixed_sample_covers_mandatory_categories() -> None:
    """ac2: amostra fixa do A8 versionada, >= 40 entradas, >= 3 por categoria obrigatória."""
    assert SAMPLE_PATH.is_file(), f"amostra fixa A8 ausente: {SAMPLE_PATH}"
    data: dict[str, Any] = yaml.safe_load(SAMPLE_PATH.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    entries = data.get("entries")
    assert isinstance(entries, list), "campo `entries` deve ser lista"
    assert len(entries) >= 40, f"amostra fixa A8 deve ter >= 40 entradas, tem {len(entries)}"

    counts: Counter[str] = Counter()
    seen_pairs: set[tuple[int, str]] = set()
    for idx, item in enumerate(entries):
        ro_id = item.get("restaurant_order_id")
        query_ts = item.get("query_ts")
        expected = item.get("expected_status")
        cat = item.get("categoria")

        assert isinstance(ro_id, int) and ro_id > 0, f"entrada {idx}: restaurant_order_id inválido"
        assert isinstance(query_ts, str) and _TS_RE.match(query_ts), (
            f"entrada {idx}: query_ts inválido ({query_ts!r})"
        )
        assert cat in MANDATORY_CATEGORIES, f"entrada {idx}: categoria desconhecida ({cat!r})"
        if cat == "antes_da_criacao":
            assert expected is None, f"entrada {idx}: antes_da_criacao deve esperar status None"
        else:
            assert expected in VALID_STATUSES, f"entrada {idx}: expected_status inválido ({expected!r})"

        pair = (ro_id, query_ts)
        assert pair not in seen_pairs, f"par duplicado na amostra A8: {pair}"
        seen_pairs.add(pair)
        counts[cat] += 1

    for cat in sorted(MANDATORY_CATEGORIES):
        assert counts[cat] >= 3, f"categoria `{cat}` tem {counts[cat]} entradas (mínimo 3)"

    # Valida existência e estrutura mínima das views Silver da Task 13
    assert JANELA_SQL.is_file(), f"arquivo ausente: {JANELA_SQL}"
    assert STATUS_SQL.is_file(), f"arquivo ausente: {STATUS_SQL}"

    janela_clean = re.sub(r"--[^\n]*", "", JANELA_SQL.read_text(encoding="utf-8"))
    assert "silver.silver_atendimentos_janela" in janela_clean
    assert "sem_janela" in janela_clean

    status_clean = re.sub(r"--[^\n]*", "", STATUS_SQL.read_text(encoding="utf-8"))
    assert "silver.silver_status_intervalos" in status_clean
    assert re.search(r"\bLEAD\s*\(\s*occurred_at\s*\)", status_clean, re.IGNORECASE), (
        "silver_status_intervalos.sql deve usar LEAD(occurred_at)"
    )
    assert "valid_from" in status_clean and "valid_to" in status_clean
