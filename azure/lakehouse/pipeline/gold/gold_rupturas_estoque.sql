-- Gold G3: gold.gold_rupturas_estoque (Task 15).
-- Grão: uma linha por (atendimento rejeitado por falta de estoque, item de estoque faltante).
-- Responde P5 (quais itens causam ruptura e quanto tempo até a reposição).
-- Algoritmo sweep-line O(N log N) idêntico à referência congelada (`G3_RUPTURAS`).
-- Fichas técnicas imutáveis no ano; atendimento rejeitado não entra no próprio comprometido;
-- fronteira estrita `(saldo_fisico - comprometido) < necessario`; `minutos_ate_reposicao` nulo quando não há restock.

CREATE OR REFRESH MATERIALIZED VIEW gold.gold_rupturas_estoque (
  restaurant_order_id BIGINT COMMENT 'Identificador do atendimento rejeitado por falta de estoque (out_of_stock)',
  restaurant_id BIGINT COMMENT 'Identificador do restaurante que rejeitou o atendimento',
  stock_item_id BIGINT COMMENT 'Identificador do item de estoque faltante que provocou a ruptura',
  rejected_at TIMESTAMP_NTZ COMMENT 'Instante da rejeição do atendimento em hora local de Brasília',
  saldo_fisico DECIMAL(14, 3) COMMENT 'Saldo físico acumulado pelos movimentos até o instante anterior à rejeição',
  comprometido DECIMAL(14, 3) COMMENT 'Quantidade comprometida por outros atendimentos aceitos ainda em aberto no instante da rejeição',
  saldo_disponivel DECIMAL(14, 3) COMMENT 'Saldo disponível para aceite (saldo_fisico menos comprometido)',
  necessario DECIMAL(14, 3) COMMENT 'Quantidade total necessária do item de estoque somando todos os produtos do atendimento',
  minutos_ate_reposicao DECIMAL(12, 2) COMMENT 'Minutos até o próximo movimento de reposição (restock) após a rejeição; nulo quando não há reposição posterior'
)
COMMENT "Gold G3: rupturas de estoque por atendimento rejeitado e item faltante, com saldo disponível e tempo até reposição"
TBLPROPERTIES ('delta.feature.timestampNtz' = 'supported')
AS
-- 1. REJEIÇÕES POR OUT_OF_STOCK ATÉ O CORTE
WITH oos_events AS (
  SELECT
    ro.restaurant_order_id,
    ro.restaurant_id,
    MAX(t.occurred_at) AS rejected_at
  FROM silver.silver_restaurant_orders AS ro
  INNER JOIN silver.silver_restaurant_order_status_transitions AS t
    ON t.restaurant_order_id = ro.restaurant_order_id
   AND t.to_status = 'rejected'
  WHERE ro.status = 'rejected'
    AND ro.end_reason = 'out_of_stock'
  GROUP BY ro.restaurant_order_id, ro.restaurant_id
  HAVING MAX(t.occurred_at) <= CAST('${cutoff_ts}' AS TIMESTAMP_NTZ)
),

-- 2. DEMANDA NECESSÁRIA POR (ATENDIMENTO, ITEM DE ESTOQUE) — agrega mesmo insumo em 2+ produtos
oos_needed AS (
  SELECT
    e.restaurant_order_id,
    e.restaurant_id,
    e.rejected_at,
    pr.stock_item_id,
    CAST(SUM(pr.quantity * oi.quantity) AS DECIMAL(14, 3)) AS necessario
  FROM oos_events AS e
  INNER JOIN silver.silver_order_items AS oi
    ON oi.restaurant_order_id = e.restaurant_order_id
  INNER JOIN silver.silver_product_recipes AS pr
    ON pr.product_id = oi.product_id
  GROUP BY e.restaurant_order_id, e.restaurant_id, e.rejected_at, pr.stock_item_id
),

oos_items AS (
  SELECT DISTINCT stock_item_id FROM oos_needed
),

-- 3. SWEEP-LINE DE SALDO FÍSICO E PRÓXIMA REPOSIÇÃO
stock_timeline AS (
  SELECT
    n.stock_item_id,
    n.rejected_at AS event_ts,
    0 AS saldo_kind,
    1 AS restock_kind,
    CAST(0.000 AS DECIMAL(14, 3)) AS delta,
    CAST(NULL AS TIMESTAMP_NTZ) AS restock_ts,
    n.restaurant_order_id,
    n.restaurant_id,
    n.necessario
  FROM oos_needed AS n
  UNION ALL
  SELECT
    sm.stock_item_id,
    sm.occurred_at AS event_ts,
    1 AS saldo_kind,
    0 AS restock_kind,
    CASE WHEN sm.movement_type = 'restock' THEN sm.quantity ELSE -sm.quantity END AS delta,
    CASE WHEN sm.movement_type = 'restock' THEN sm.occurred_at ELSE NULL END AS restock_ts,
    CAST(NULL AS BIGINT) AS restaurant_order_id,
    CAST(NULL AS BIGINT) AS restaurant_id,
    CAST(NULL AS DECIMAL(14, 3)) AS necessario
  FROM silver.silver_stock_movements AS sm
  INNER JOIN oos_items AS oi
    ON oi.stock_item_id = sm.stock_item_id
  WHERE sm.occurred_at <= CAST('${cutoff_ts}' AS TIMESTAMP_NTZ)
),

stock_swept AS (
  SELECT
    restaurant_order_id,
    restaurant_id,
    stock_item_id,
    event_ts AS rejected_at,
    necessario,
    CASE
      WHEN SUM(delta) OVER (
        PARTITION BY stock_item_id
        ORDER BY event_ts ASC, saldo_kind ASC
        ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
      ) IS NOT NULL
      THEN SUM(delta) OVER (
        PARTITION BY stock_item_id
        ORDER BY event_ts ASC, saldo_kind ASC
        ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
      )
      ELSE CAST(0.000 AS DECIMAL(14, 3))
    END AS saldo_fisico,
    MIN(restock_ts) OVER (
      PARTITION BY stock_item_id
      ORDER BY event_ts ASC, restock_kind ASC
      ROWS BETWEEN 1 FOLLOWING AND UNBOUNDED FOLLOWING
    ) AS next_restock_at
  FROM stock_timeline
),

-- 4. SWEEP-LINE DE ESTOQUE COMPROMETIDO POR ATENDIMENTOS ACEITOS EM ABERTO
accepted_windows AS (
  SELECT
    ro.restaurant_order_id,
    ro.accepted_at,
    MIN(CASE WHEN t.to_status IN ('preparing', 'cancelled', 'rejected') THEN t.occurred_at ELSE NULL END) AS left_accepted_at
  FROM silver.silver_restaurant_orders AS ro
  LEFT JOIN silver.silver_restaurant_order_status_transitions AS t
    ON t.restaurant_order_id = ro.restaurant_order_id
  WHERE ro.accepted_at IS NOT NULL
    AND ro.accepted_at <= CAST('${cutoff_ts}' AS TIMESTAMP_NTZ)
    AND ro.restaurant_id IN (SELECT DISTINCT restaurant_id FROM oos_events)
  GROUP BY ro.restaurant_order_id, ro.accepted_at
),

accepted_item_demand AS (
  SELECT
    aw.accepted_at,
    aw.left_accepted_at,
    pr.stock_item_id,
    CAST(SUM(pr.quantity * oi.quantity) AS DECIMAL(14, 3)) AS qty_committed
  FROM accepted_windows AS aw
  INNER JOIN silver.silver_order_items AS oi
    ON oi.restaurant_order_id = aw.restaurant_order_id
  INNER JOIN silver.silver_product_recipes AS pr
    ON pr.product_id = oi.product_id
  INNER JOIN oos_items AS oosi
    ON oosi.stock_item_id = pr.stock_item_id
  GROUP BY aw.restaurant_order_id, aw.accepted_at, aw.left_accepted_at, pr.stock_item_id
),

commit_timeline AS (
  SELECT
    n.stock_item_id,
    n.rejected_at AS event_ts,
    0 AS kind,
    CAST(0.000 AS DECIMAL(14, 3)) AS delta,
    n.restaurant_order_id
  FROM oos_needed AS n
  UNION ALL
  SELECT
    aid.stock_item_id,
    aid.accepted_at AS event_ts,
    1 AS kind,
    aid.qty_committed AS delta,
    CAST(NULL AS BIGINT) AS restaurant_order_id
  FROM accepted_item_demand AS aid
  UNION ALL
  SELECT
    aid.stock_item_id,
    aid.left_accepted_at AS event_ts,
    2 AS kind,
    -aid.qty_committed AS delta,
    CAST(NULL AS BIGINT) AS restaurant_order_id
  FROM accepted_item_demand AS aid
  WHERE aid.left_accepted_at IS NOT NULL
),

commit_swept AS (
  SELECT
    restaurant_order_id,
    stock_item_id,
    CASE
      WHEN SUM(delta) OVER (
        PARTITION BY stock_item_id
        ORDER BY event_ts ASC, kind ASC
        ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
      ) IS NOT NULL
      THEN SUM(delta) OVER (
        PARTITION BY stock_item_id
        ORDER BY event_ts ASC, kind ASC
        ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
      )
      ELSE CAST(0.000 AS DECIMAL(14, 3))
    END AS comprometido
  FROM commit_timeline
),

evaluated AS (
  SELECT
    ss.restaurant_order_id,
    ss.restaurant_id,
    ss.stock_item_id,
    ss.rejected_at,
    CAST(ss.saldo_fisico AS DECIMAL(14, 3)) AS saldo_fisico,
    CAST(CASE WHEN cs.comprometido IS NOT NULL THEN cs.comprometido ELSE CAST(0.000 AS DECIMAL(14, 3)) END AS DECIMAL(14, 3)) AS comprometido,
    ss.necessario,
    ss.next_restock_at
  FROM stock_swept AS ss
  LEFT JOIN commit_swept AS cs
    ON cs.restaurant_order_id = ss.restaurant_order_id
   AND cs.stock_item_id = ss.stock_item_id
  WHERE ss.restaurant_order_id IS NOT NULL
)

SELECT
  restaurant_order_id,
  restaurant_id,
  stock_item_id,
  rejected_at,
  saldo_fisico,
  comprometido,
  CAST(saldo_fisico - comprometido AS DECIMAL(14, 3)) AS saldo_disponivel,
  necessario,
  CASE
    WHEN next_restock_at IS NULL THEN NULL
    ELSE CAST(
      ROUND(
        (UNIX_TIMESTAMP(CAST(next_restock_at AS TIMESTAMP)) - UNIX_TIMESTAMP(CAST(rejected_at AS TIMESTAMP))) / 60.0,
        2
      ) AS DECIMAL(12, 2)
    )
  END AS minutos_ate_reposicao
FROM evaluated
WHERE (saldo_fisico - comprometido) < necessario;
