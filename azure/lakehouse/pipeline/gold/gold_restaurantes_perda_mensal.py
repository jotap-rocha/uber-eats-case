"""Gold G2: `gold.gold_restaurantes_perda_mensal` (Task 16).

Grão: uma linha por (restaurant_id, ano_mes) — somente meses com atendimento (sem meses vazios).
Responde P4 (quais restaurantes têm perda de causa própria acima do acaso no ano).

Agregação em Spark SQL sobre `gold.gold_atendimentos_perdidos` + UDF Python pura
(`math.lgamma`, idêntica a `binomial_gold.py`) para calcular exatamente `p_valor_ano`
e `acima_do_acaso_ano` (teste binomial exato cauda superior com Bonferroni `0.001 / N`,
usando somente `responsavel = 'restaurante'`).
"""

from __future__ import annotations

import math

import dlt
from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import DoubleType

FAMILY_ALPHA = 0.001


def _exact_upper_tail_pvalue_udf(k: int | None, n: int | None, p: float | None) -> float | None:
    if k is None or n is None or p is None or n < 0 or k < 0 or k > n:
        return None
    if k == 0:
        return 1.0
    if p <= 0.0:
        return 0.0
    if p >= 1.0:
        return 1.0
    log_p = math.log(p)
    log_q = math.log1p(-p)
    lg_n1 = math.lgamma(n + 1)
    log_terms = [
        lg_n1 - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * log_p + (n - i) * log_q
        for i in range(k, n + 1)
    ]
    max_log = max(log_terms)
    total = math.exp(max_log) * sum(math.exp(lt - max_log) for lt in log_terms)
    return float(min(1.0, max(0.0, total)))


_binom_pvalue = F.udf(_exact_upper_tail_pvalue_udf, DoubleType())


@dlt.table(
    name="gold.gold_restaurantes_perda_mensal",
    comment=(
        "Gold G2: desempenho mensal por restaurante (volume, taxa de perda e valor perdido por causa) "
        "mais marca anual 'acima do acaso' por teste binomial exato com Bonferroni (causas do restaurante)"
    ),
)
def gold_restaurantes_perda_mensal() -> DataFrame:
    spark = SparkSession.active()
    base_df = spark.sql(
        """
        WITH mensal AS (
          SELECT
            restaurant_id,
            ano_mes,
            COUNT(*) AS qtd_atendimentos,
            SUM(CASE WHEN is_lost THEN 1 ELSE 0 END) AS qtd_perdidos_total,
            SUM(CASE WHEN is_lost AND responsavel = 'restaurante' THEN 1 ELSE 0 END) AS qtd_perdidos_restaurante,
            CAST(SUM(valor_itens) AS DECIMAL(18, 2)) AS receita_pedida,
            CAST(SUM(CASE WHEN is_lost THEN valor_itens ELSE CAST(0.00 AS DECIMAL(12, 2)) END) AS DECIMAL(18, 2))
              AS receita_perdida_total,
            CAST(
              SUM(CASE WHEN is_lost AND responsavel = 'restaurante' THEN valor_itens ELSE CAST(0.00 AS DECIMAL(12, 2)) END)
              AS DECIMAL(18, 2)
            ) AS receita_perdida_restaurante,
            CAST(
              SUM(CASE WHEN is_lost AND responsavel = 'plataforma' THEN valor_itens ELSE CAST(0.00 AS DECIMAL(12, 2)) END)
              AS DECIMAL(18, 2)
            ) AS receita_perdida_plataforma,
            CAST(
              SUM(CASE WHEN is_lost AND responsavel = 'cliente' THEN valor_itens ELSE CAST(0.00 AS DECIMAL(12, 2)) END)
              AS DECIMAL(18, 2)
            ) AS receita_perdida_cliente
          FROM gold.gold_atendimentos_perdidos
          GROUP BY restaurant_id, ano_mes
        ),
        anual_restaurante AS (
          SELECT
            restaurant_id,
            SUM(qtd_atendimentos) AS qtd_atendimentos_ano,
            SUM(qtd_perdidos_restaurante) AS qtd_perdidos_restaurante_ano
          FROM mensal
          GROUP BY restaurant_id
        ),
        populacao_ano AS (
          SELECT
            COUNT(*) AS n_restaurantes_ano,
            CAST(SUM(qtd_perdidos_restaurante_ano) AS DOUBLE) / CAST(SUM(qtd_atendimentos_ano) AS DOUBLE)
              AS taxa_populacional_restaurante_ano
          FROM anual_restaurante
        )
        SELECT
          m.restaurant_id,
          m.ano_mes,
          m.qtd_atendimentos,
          m.qtd_perdidos_total,
          m.qtd_perdidos_restaurante,
          CAST(m.qtd_perdidos_total AS DOUBLE) / CAST(m.qtd_atendimentos AS DOUBLE) AS taxa_perda_total,
          CAST(m.qtd_perdidos_restaurante AS DOUBLE) / CAST(m.qtd_atendimentos AS DOUBLE) AS taxa_perda_restaurante,
          m.receita_pedida,
          m.receita_perdida_total,
          m.receita_perdida_restaurante,
          m.receita_perdida_plataforma,
          m.receita_perdida_cliente,
          a.qtd_atendimentos_ano,
          a.qtd_perdidos_restaurante_ano,
          p.n_restaurantes_ano,
          p.taxa_populacional_restaurante_ano,
          CAST(a.qtd_atendimentos_ano AS DOUBLE) * p.taxa_populacional_restaurante_ano AS esperado_ano
        FROM mensal AS m
        INNER JOIN anual_restaurante AS a
          ON a.restaurant_id = m.restaurant_id
        INNER JOIN populacao_ano AS p
          ON 1 = 1
        """
    )

    with_pvalue = base_df.withColumn(
        "p_valor_ano",
        _binom_pvalue(
            F.col("qtd_perdidos_restaurante_ano").cast("int"),
            F.col("qtd_atendimentos_ano").cast("int"),
            F.col("taxa_populacional_restaurante_ano").cast("double"),
        ),
    )

    return with_pvalue.withColumn(
        "acima_do_acaso_ano",
        F.col("p_valor_ano") < (F.lit(FAMILY_ALPHA) / F.col("n_restaurantes_ano").cast("double")),
    )
