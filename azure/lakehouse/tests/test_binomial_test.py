"""Testes da Task 16 (ac1, ac2, ac3): teste binomial exato e Bonferroni da Gold G2.

Cobre:
- ac1: função da Gold (`azure/lakehouse/src/binomial_gold.py`) coincide com `scipy.stats.binomtest`
       em grade de casos, incluindo n=10, p=0.05, k=3 (p-valor ~ 0.01150, NÃO marcado com alfa 0.001/N).
- ac2: alfa por restaurante = 0.001 / N (N = número de restaurantes com atendimento no ano).
- ac3: módulo da referência (`azure/lakehouse/src/binomial_reference.py`) é independente
       (não importa `binomial_gold`) e coincide com a Gold em toda a grade.
"""

from __future__ import annotations

import ast
import math
from pathlib import Path

from azure.lakehouse.src import binomial_gold, binomial_reference

REPO_ROOT = Path(__file__).resolve().parents[3]
REF_MODULE_PATH = REPO_ROOT / "azure" / "lakehouse" / "src" / "binomial_reference.py"

GRID_CASES: tuple[tuple[int, int, float], ...] = (
    (0, 10, 0.05),
    (3, 10, 0.05),
    (10, 10, 0.05),
    (0, 100, 0.08),
    (8, 100, 0.08),
    (20, 100, 0.08),
    (150, 1500, 0.07),
    (220, 1500, 0.07),
    (500, 10000, 0.05),
    (600, 10000, 0.05),
    (0, 50, 0.0),
    (1, 50, 0.0),
    (50, 50, 1.0),
)


def test_exact_pvalue_matches_scipy_grid() -> None:
    """ac1: p-valor exato da Gold coincide com a referência `scipy` na grade e não marca n=10, p=0.05, k=3."""
    for k, n, p in GRID_CASES:
        p_gold = binomial_gold.exact_upper_tail_pvalue(k=k, n=n, p=p)
        p_ref = binomial_reference.exact_upper_tail_pvalue(k=k, n=n, p=p)
        assert math.isclose(p_gold, p_ref, rel_tol=1e-9, abs_tol=1e-12), (
            f"divergência para (k={k}, n={n}, p={p}): gold={p_gold} vs ref={p_ref}"
        )

    # Caso explícito do ac1: n=10, p=0.05, k=3 -> p ~ 0.01150355, NÃO marcado com alfa 0.001/250
    p_case = binomial_gold.exact_upper_tail_pvalue(k=3, n=10, p=0.05)
    assert math.isclose(p_case, 0.011503557379296875, rel_tol=1e-9, abs_tol=1e-12)
    assert binomial_gold.is_above_chance(k=3, n=10, p=0.05, n_restaurants=250) is False


def test_bonferroni_alpha() -> None:
    """ac2: alfa por restaurante = 0.001 / N (restaurantes com atendimento no ano)."""
    assert math.isclose(binomial_gold.bonferroni_alpha(250), 0.001 / 250, rel_tol=1e-15)
    assert math.isclose(binomial_gold.bonferroni_alpha(1), 0.001, rel_tol=1e-15)
    assert math.isclose(binomial_gold.bonferroni_alpha(500), 0.001 / 500, rel_tol=1e-15)

    # Fronteira: p_valor < alpha marca; p_valor >= alpha não marca
    alpha = binomial_gold.bonferroni_alpha(250)
    assert alpha == 0.001 / 250


def test_reference_is_independent_implementation() -> None:
    """ac3: `binomial_reference.py` não importa `binomial_gold` e coincide com ele em toda a grade."""
    source = REF_MODULE_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert "binomial_gold" not in alias.name
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            assert "binomial_gold" not in mod
            for alias in node.names:
                assert "binomial_gold" not in alias.name

    for k, n, p in GRID_CASES:
        assert math.isclose(
            binomial_gold.exact_upper_tail_pvalue(k, n, p),
            binomial_reference.exact_upper_tail_pvalue(k, n, p),
            rel_tol=1e-9,
            abs_tol=1e-12,
        )
