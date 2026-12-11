-- Silver: silver_atendimentos_causa (Task 12).
-- Classifica cada atendimento com:
--   - perda por rejeição/cancelamento ou por entrega falhada (somente status = 'picked_up', ac5)
--   - herança de causa na cascata RN-34 (`other_restaurant_dropped`, no máximo 2 atendimentos/pedido, RN-03)
--   - resolução de causa/responsável/controlável EXCLUSIVAMENTE via JOIN com `ctl.motivo_causa` (ac2)
--   - bloqueio (`ON VIOLATION FAIL UPDATE`) se cascata ficar sem causa válida ou perda sem motivo mapeado (ac4)

CREATE OR REFRESH MATERIALIZED VIEW silver.silver_atendimentos_causa (
  CONSTRAINT silver_ac_pk_not_null EXPECT (restaurant_order_id IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_ac_cascade_has_valid_cause EXPECT (
    NOT is_cascata
    OR (
      effective_reason IS NOT NULL
      AND effective_reason <> 'other_restaurant_dropped'
      AND causa IS NOT NULL
    )
  ) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_ac_lost_has_mapped_cause EXPECT (
    NOT is_lost
    OR (causa IS NOT NULL AND responsavel IS NOT NULL AND controlavel IS NOT NULL)
  ) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_ac_failed_delivery_only_picked_up EXPECT (
    NOT is_entrega_falhada OR status = 'picked_up'
  ) ON VIOLATION FAIL UPDATE
)
COMMENT "Silver: atendimentos enriquecidos com perda, cascata RN-34, entrega falhada e causa via ctl.motivo_causa"
TBLPROPERTIES ('delta.feature.timestampNtz' = 'supported')
AS
-- 1. INSTANTE TERMINAL DAS TRANSIÇÕES (rejeição ou cancelamento)
WITH term_trans AS (
  SELECT
    restaurant_order_id,
    MAX(CASE WHEN to_status IN ('rejected', 'cancelled') THEN occurred_at ELSE NULL END) AS terminal_ro_at
  FROM silver.silver_restaurant_order_status_transitions
  GROUP BY restaurant_order_id
),

-- 2. BASE POR ATENDIMENTO (junta pedido, entrega e transição terminal)
ro_base AS (
  SELECT
    ro.restaurant_order_id,
    ro.order_id,
    ro.restaurant_id,
    o.city_id,
    o.placed_at,
    ro.status,
    d.status AS delivery_status,
    CASE
      WHEN ro.status IN ('rejected', 'cancelled') THEN true
      WHEN ro.status = 'picked_up' AND d.status = 'undelivered' THEN true
      ELSE false
    END AS is_lost,
    CASE
      WHEN ro.status = 'picked_up' AND d.status = 'undelivered' THEN true
      ELSE false
    END AS is_entrega_falhada,
    CASE
      WHEN ro.status IN ('rejected', 'cancelled') THEN ro.end_reason
      WHEN ro.status = 'picked_up' AND d.status = 'undelivered' THEN d.failure_reason
      ELSE NULL
    END AS raw_reason,
    CASE
      WHEN ro.status IN ('rejected', 'cancelled') THEN tt.terminal_ro_at
      WHEN ro.status = 'picked_up' AND d.status IN ('delivered', 'undelivered') THEN d.finished_at
      ELSE NULL
    END AS terminal_at
  FROM silver.silver_restaurant_orders AS ro
  INNER JOIN silver.silver_orders AS o
    ON o.order_id = ro.order_id
  LEFT JOIN silver.silver_deliveries AS d
    ON d.order_id = ro.order_id
  LEFT JOIN term_trans AS tt
    ON tt.restaurant_order_id = ro.restaurant_order_id
),

-- 3. RESOLUÇÃO DA CASCATA RN-34 (herda raw_reason do outro atendimento do mesmo pedido)
ro_resolved AS (
  SELECT
    b.restaurant_order_id,
    b.order_id,
    b.restaurant_id,
    b.city_id,
    b.placed_at,
    b.status,
    b.delivery_status,
    b.is_lost,
    b.is_entrega_falhada,
    CASE WHEN b.raw_reason = 'other_restaurant_dropped' THEN true ELSE false END AS is_cascata,
    b.raw_reason,
    CASE
      WHEN b.raw_reason = 'other_restaurant_dropped' THEN other_b.raw_reason
      ELSE b.raw_reason
    END AS effective_reason,
    b.terminal_at
  FROM ro_base AS b
  LEFT JOIN ro_base AS other_b
    ON other_b.order_id = b.order_id
   AND other_b.restaurant_order_id <> b.restaurant_order_id
   AND b.raw_reason = 'other_restaurant_dropped'
)

-- 4. CAUSA, RESPONSÁVEL E CONTROLÁVEL EXCLUSIVAMENTE VIA ctl.motivo_causa
SELECT
  r.restaurant_order_id,
  r.order_id,
  r.restaurant_id,
  r.city_id,
  r.placed_at,
  r.status,
  r.delivery_status,
  r.is_lost,
  r.is_entrega_falhada,
  r.is_cascata,
  r.raw_reason,
  r.effective_reason,
  mc.causa,
  mc.responsavel,
  mc.controlavel,
  r.terminal_at,
  current_timestamp() AS _processed_at
FROM ro_resolved AS r
LEFT JOIN ctl.motivo_causa AS mc
  ON mc.motivo = r.effective_reason;
