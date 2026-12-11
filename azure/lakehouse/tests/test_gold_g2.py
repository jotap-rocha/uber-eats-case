"""Testes da Task 16 (ac4, ac5): Gold G2 (`gold.gold_restaurantes_perda_mensal`).

Cobre:
- ac4: `p` populacional e a contagem do teste binomial usam SOMENTE causas do restaurante
       (`responsavel = 'restaurante'`), deixando plataforma e cliente fora do teste.
- ac5: colunas anuais têm sufixo `_ano`, mês sem atendimento não gera linha,
       e a conferência A6 compara `p_valor_ano` com tolerância explícita.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
G2_PY = REPO_ROOT / "azure" / "lakehouse" / "pipeline" / "gold" / "gold_restaurantes_perda_mensal.py"
CONF_A6 = REPO_ROOT / "azure" / "lakehouse" / "conferencias" / "gold_g2_a6_check.sql"

ANNUAL_COLUMNS: tuple[str, ...] = (
    "qtd_atendimentos_ano",
    "qtd_perdidos_restaurante_ano",
    "esperado_ano",
    "p_valor_ano",
    "acima_do_acaso_ano",
)


def test_base_only_restaurant_causes() -> None:
    """ac4: taxa `p` e contagem do teste binomial usam somente `responsavel = 'restaurante'`."""
    assert G2_PY.is_file(), f"arquivo Gold G2 ausente: {G2_PY}"
    src = G2_PY.read_text(encoding="utf-8")

    assert "gold_restaurantes_perda_mensal" in src
    assert "responsavel = 'restaurante'" in src or 'responsavel == "restaurante"' in src, (
        "G2 deve filtrar `responsavel = 'restaurante'` para p e contagem do teste binomial"
    )
    assert "0.001" in src, "G2 deve aplicar família alfa = 0.001 com correção de Bonferroni"
    assert "gold.gold_atendimentos_perdidos" in src, "G2 deve derivar de gold.gold_atendimentos_perdidos"


def test_annual_columns_and_no_empty_months() -> None:
    """ac5: colunas anuais com sufixo `_ano`, sem meses vazios, e A6 com tolerância explícita."""
    assert G2_PY.is_file(), f"arquivo Gold G2 ausente: {G2_PY}"
    src = G2_PY.read_text(encoding="utf-8")

    for col in ANNUAL_COLUMNS:
        assert col in src, f"coluna anual obrigatória ausente na G2: {col}"
        assert col.endswith("_ano")

    # Sem CROSS JOIN / calendar explode que invente meses vazios
    assert not re.search(r"\bCROSS\s+JOIN\b", src, re.IGNORECASE), (
        "G2 não deve fazer CROSS JOIN de calendário (mês sem atendimento não gera linha)"
    )

    assert CONF_A6.is_file(), f"conferência A6 ausente: {CONF_A6}"
    conf_sql = CONF_A6.read_text(encoding="utf-8")
    assert "p_valor_ano" in conf_sql
    assert "acima_do_acaso_ano" in conf_sql
    assert re.search(r"1e-9|0\.000000001", conf_sql, re.IGNORECASE), (
        "conferência A6 deve declarar tolerância numérica explícita para p_valor_ano"
    )
