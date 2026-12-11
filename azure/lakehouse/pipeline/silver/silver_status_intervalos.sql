-- Silver: silver_status_intervalos (Task 13 ac3 — base de A8).
-- Materializa intervalos semi-abertos `[valid_from, valid_to)` de status por atendimento
-- a partir de `silver.silver_restaurant_order_status_transitions` usando `LEAD(occurred_at)`.
-- `valid_to IS NULL` indica o intervalo final vigente após a última transição.

CREATE OR REFRESH MATERIALIZED VIEW silver.silver_status_intervalos (
  CONSTRAINT silver_si_pk_not_null EXPECT (
    restaurant_order_id IS NOT NULL AND sequence_number IS NOT NULL
  ) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_si_valid_from_not_null EXPECT (valid_from IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_si_interval_ordered EXPECT (
    valid_to IS NULL OR valid_to >= valid_from
  ) ON VIOLATION FAIL UPDATE
)
COMMENT "Silver: intervalos [valid_from, valid_to) de status por atendimento para consulta temporal (A8)"
TBLPROPERTIES ('delta.feature.timestampNtz' = 'supported')
AS
SELECT
  restaurant_order_id,
  sequence_number,
  to_status AS status,
  actor,
  reason,
  occurred_at AS valid_from,
  LEAD(occurred_at) OVER (
    PARTITION BY restaurant_order_id
    ORDER BY sequence_number ASC
  ) AS valid_to,
  current_timestamp() AS _processed_at
FROM silver.silver_restaurant_order_status_transitions;
