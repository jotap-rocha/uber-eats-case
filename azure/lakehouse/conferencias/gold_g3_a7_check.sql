-- Conferência da Task 15 (ac1, ac3): premissa do saldo reconstruído e A7 (rupturas G3 vs referência).
-- Grava resultados agregados em `${catalog}.ctl.conferencias`.

INSERT INTO ${catalog}.ctl.conferencias
-- ac1: premissa do saldo — soma de movimentos reconstruída == stock_items.quantity_on_hand
WITH saldo_reconstruido AS (
  SELECT
    stock_item_id,
    CAST(SUM(CASE WHEN movement_type = 'restock' THEN quantity ELSE -quantity END) AS DECIMAL(14, 3)) AS saldo_calc
  FROM ${catalog}.silver.silver_stock_movements
  GROUP BY stock_item_id
),
premissa_diff AS (
  SELECT COUNT(*) AS n_divergencias
  FROM ${catalog}.silver.silver_stock_items AS si
  LEFT JOIN saldo_reconstruido AS sr
    ON sr.stock_item_id = si.stock_item_id
  WHERE CAST(si.quantity_on_hand AS DECIMAL(14, 3)) IS DISTINCT FROM CAST(
    CASE WHEN sr.saldo_calc IS NOT NULL THEN sr.saldo_calc ELSE CAST(0.000 AS DECIMAL(14, 3)) END
    AS DECIMAL(14, 3)
  )
),
-- ac3: A7 — conjunto (restaurant_order_id, stock_item_id) e minutos_ate_reposicao (nulo = nulo)
a7_diff AS (
  SELECT COUNT(*) AS n_divergencias
  FROM ${catalog}.gold.gold_rupturas_estoque AS g
  FULL OUTER JOIN ${catalog}.ctl.ref_g3_rupturas AS r
    ON g.restaurant_order_id = r.restaurant_order_id
   AND g.stock_item_id = r.stock_item_id
  WHERE g.restaurant_order_id IS NULL
     OR r.restaurant_order_id IS NULL
     OR g.saldo_disponivel IS DISTINCT FROM CAST(r.saldo_disponivel AS DECIMAL(14, 3))
     OR g.necessario IS DISTINCT FROM CAST(r.necessario AS DECIMAL(14, 3))
     OR g.minutos_ate_reposicao IS DISTINCT FROM CAST(NULLIF(r.minutos_ate_reposicao, '') AS DECIMAL(12, 2))
)
SELECT
  'gold_g3_a7_check' AS run_id,
  current_timestamp() AS executado_em,
  'gold_g3' AS etapa,
  'premissa_saldo_reconstruido' AS check_nome,
  '0 divergencias' AS esperado,
  CAST(n_divergencias AS STRING) AS obtido,
  (n_divergencias = 0) AS passou,
  'Task 15 ac1: saldo reconstruído pelos movimentos igual a stock_items.quantity_on_hand' AS detalhe
FROM premissa_diff

UNION ALL

SELECT
  'gold_g3_a7_check',
  current_timestamp(),
  'gold_g3',
  'A7_rupturas_e_reposicao',
  '0 divergencias',
  CAST(n_divergencias AS STRING),
  (n_divergencias = 0),
  'Task 15 ac3: A7 — 100% das rupturas e minutos_ate_reposicao (nulo=nulo) iguais à referência'
FROM a7_diff;
