"""Implementação da Gold G2 para o teste binomial exato (cauda superior) com Bonferroni.

Usa apenas a biblioteca padrão Python (`math.lgamma` em log-espaço) para rodar de forma
idêntica e sem dependências externas tanto em testes locais quanto em UDF serverless
do Databricks Lakeflow.
"""

from __future__ import annotations

import math

DEFAULT_FAMILY_ALPHA: float = 0.001


def bonferroni_alpha(n_restaurants: int, family_alpha: float = DEFAULT_FAMILY_ALPHA) -> float:
    """Retorna o nível de significância por restaurante: family_alpha / N."""
    if n_restaurants <= 0:
        raise ValueError(f"n_restaurants deve ser positivo, recebido {n_restaurants}")
    if not (0.0 < family_alpha < 1.0):
        raise ValueError(f"family_alpha inválido: {family_alpha}")
    return family_alpha / float(n_restaurants)


def exact_upper_tail_pvalue(k: int, n: int, p: float) -> float:
    """Calcula exatamente P(X >= k) para X ~ Binomial(n, p) via log-PMF (`math.lgamma`)."""
    if n < 0 or k < 0 or k > n:
        raise ValueError(f"parâmetros inválidos: k={k}, n={n}")
    if not (0.0 <= p <= 1.0):
        raise ValueError(f"probabilidade p inválida: {p}")

    if k == 0:
        return 1.0
    if p == 0.0:
        return 0.0
    if p == 1.0:
        return 1.0

    log_p = math.log(p)
    log_q = math.log1p(-p)
    lg_n1 = math.lgamma(n + 1)

    # Soma dos log-termos de i = k até n usando log-sum-exp para estabilidade numérica.
    log_terms: list[float] = []
    for i in range(k, n + 1):
        log_pmf = lg_n1 - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * log_p + (n - i) * log_q
        log_terms.append(log_pmf)

    max_log = max(log_terms)
    total = math.exp(max_log) * sum(math.exp(lt - max_log) for lt in log_terms)
    return min(1.0, max(0.0, total))


def is_above_chance(
    k: int,
    n: int,
    p: float,
    n_restaurants: int,
    family_alpha: float = DEFAULT_FAMILY_ALPHA,
) -> bool:
    """Marca True se P(X >= k | n, p) < family_alpha / n_restaurants."""
    return exact_upper_tail_pvalue(k=k, n=n, p=p) < bonferroni_alpha(n_restaurants, family_alpha)
