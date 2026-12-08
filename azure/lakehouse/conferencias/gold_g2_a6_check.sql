-- Conferência da Task 16 (ac6): A6 — Gold G2 (`gold.gold_restaurantes_perda_mensal`) vs referência.
-- Compara volume, receitas, `p_valor_ano` (tolerância explícita 1e-9) e `acima_do_acaso_ano`.
-- "Nenhum restaurante marcado" é registrado explicitamente como resultado válido.

INSERT INTO ${catalog}.ctl.conferencias
WITH a6_diff AS (
  SELECT COUNT(*) AS n_divergencias
  FROM ${catalog}.gold.gold_restaurantes_perda_mensal AS g
  FULL OUTER JOIN ${catalog}.ctl.ref_g2_restaurantes_mes AS r
    ON g.restaurant_id = r.restaurant_id
   AND g.ano_mes = r.ano_mes
  WHERE g.restaurant_id IS NULL
     OR r.restaurant_id IS NULL
     OR g.qtd_atendimentos IS DISTINCT FROM CAST(r.qtd_atendimentos AS BIGINT)
     OR g.qtd_perdidos_restaurante IS DISTINCT FROM CAST(r.qtd_perdidos_restaurante AS BIGINT)
     OR g.receita_pedida IS DISTINCT FROM CAST(r.receita_pedida AS DECIMAL(18, 2))
     OR g.receita_perdida_restaurante IS DISTINCT FROM CAST(r.receita_perdida_restaurante AS DECIMAL(18, 2))
     OR ABS(g.p_valor_ano - CAST(r.p_valor_ano AS DOUBLE)) > 1e-9
     OR g.acima_do_acaso_ano IS DISTINCT FROM CAST(r.acima_do_acaso_ano AS BOOLEAN)
),
marcados AS (
  SELECT COUNT(DISTINCT restaurant_id) AS n_marcados
  FROM ${catalog}.gold.gold_restaurantes_perda_mensal
  WHERE acima_do_acaso_ano = true
)
SELECT
  'gold_g2_a6_check' AS run_id,
  current_timestamp() AS executado_em,
  'gold_g2' AS etapa,
  'A6_marca_binomial_bonferroni' AS check_nome,
  '0 divergencias (tol p_valor_ano <= 1e-9)' AS esperado,
  CAST(n_divergencias AS STRING) AS obtido,
  (n_divergencias = 0) AS passou,
  'Task 16 ac6: A6 — G2 igual à referência independente (scipy); tol p_valor_ano <= 1e-9' AS detalhe
FROM a6_diff

UNION ALL

SELECT
  'gold_g2_a6_check',
  current_timestamp(),
  'gold_g2',
  'A6_contagem_restaurantes_marcados',
  'contagem >= 0 (0 e resultado valido)',
  CAST(n_marcados AS STRING),
  true,
  'Task 16 ac6: contagem explícita de restaurantes marcados acima do acaso no ano (0 é válido)'
FROM marcados;
