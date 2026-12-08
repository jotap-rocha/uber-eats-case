"""Implementação INDEPENDENTE de referência do teste binomial exato (Task 16 ac3).

Não importa nem compartilha código com `binomial_gold.py`; delega diretamente ao
`scipy.stats.binomtest` (cauda superior `alternative='greater'`) e serve também como
script para enriquecer `g2_restaurantes_mes.csv` na conferência A6.
"""

from __future__ import annotations

from scipy.stats import binomtest

FAMILY_ALPHA: float = 0.001


def exact_upper_tail_pvalue(k: int, n: int, p: float) -> float:
    """Calcula P(X >= k) via `scipy.stats.binomtest` independente da Gold."""
    if n < 0 or k < 0 or k > n:
        raise ValueError(f"parâmetros inválidos: k={k}, n={n}")
    if not (0.0 <= p <= 1.0):
        raise ValueError(f"probabilidade p inválida: {p}")
    return float(binomtest(k=k, n=n, p=p, alternative="greater").pvalue)


def bonferroni_alpha(n_restaurants: int, family_alpha: float = FAMILY_ALPHA) -> float:
    if n_restaurants <= 0:
        raise ValueError(f"n_restaurants deve ser positivo, recebido {n_restaurants}")
    return family_alpha / float(n_restaurants)


def is_above_chance(
    k: int,
    n: int,
    p: float,
    n_restaurants: int,
    family_alpha: float = FAMILY_ALPHA,
) -> bool:
    return exact_upper_tail_pvalue(k=k, n=n, p=p) < bonferroni_alpha(n_restaurants, family_alpha)
