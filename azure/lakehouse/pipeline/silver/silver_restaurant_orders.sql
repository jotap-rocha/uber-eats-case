-- Silver: restaurant_orders (SCD1 via AUTO CDC INTO).
-- Grão base do Lakehouse (atendimento por restaurante dentro de um pedido).
-- Política de DELETE v1: cdc_operation = 'd' não é aplicado (vai para ctl.deletes_ignorados).

CREATE TEMPORARY STREAMING VIEW silver_restaurant_orders_stg (
  CONSTRAINT silver_ro_pk_not_null EXPECT (restaurant_order_id IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_ro_order_id_not_null EXPECT (order_id IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_ro_restaurant_id_not_null EXPECT (restaurant_id IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_ro_status_valid EXPECT (
    status IN (
      'in_analysis', 'accepted', 'preparing', 'ready_for_pickup',
      'picked_up', 'cancelled', 'rejected'
    )
  ) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_ro_end_reason_coherent EXPECT (
    (status = 'rejected'  AND end_reason IN ('restaurant_declined', 'out_of_stock', 'analysis_timeout'))
    OR (status = 'cancelled' AND end_reason IN ('customer_request', 'restaurant_late', 'other_restaurant_dropped', 'restaurant_issue'))
    OR (status NOT IN ('rejected', 'cancelled') AND end_reason IS NULL)
  ) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_ro_prep_positive EXPECT (estimated_prep_min IS NULL OR estimated_prep_min > 0),
  CONSTRAINT silver_ro_picked_up_coherent EXPECT ((status = 'picked_up') = (picked_up_at IS NOT NULL))
)
AS
-- 1. LEITURA (Bronze, excluindo deletes na v1)
WITH bronze_table AS (
  SELECT *
  FROM STREAM(bronze.bronze_restaurant_orders)
  WHERE cdc_operation <> 'd'
),

-- 2. TIPAGEM E PADRONIZAÇÃO (sem COALESCE inventivo; nulos preservados)
standardized_table AS (
  SELECT
    CAST(restaurant_order_id AS BIGINT)                        AS restaurant_order_id,
    CAST(order_id AS BIGINT)                                   AS order_id,
    CAST(restaurant_id AS BIGINT)                              AS restaurant_id,
    LOWER(TRIM(CAST(status AS STRING)))                        AS status,
    CAST(estimated_prep_min AS INT)                            AS estimated_prep_min,
    CAST(accepted_at AS TIMESTAMP_NTZ)                         AS accepted_at,
    CAST(driver_arrived_at AS TIMESTAMP_NTZ)                   AS driver_arrived_at,
    CAST(picked_up_at AS TIMESTAMP_NTZ)                        AS picked_up_at,
    CASE
      WHEN end_reason IS NOT NULL THEN LOWER(TRIM(CAST(end_reason AS STRING)))
      ELSE NULL
    END                                                        AS end_reason,
    cdc_source_system,
    STRUCT(cdc_sequence, cdc_commit_ts, _ingested_at)          AS _cdc_order_key
  FROM bronze_table
),

-- 3. PROJEÇÃO FINAL E METADADOS (exatamente T2 + metadados técnicos)
final_projection AS (
  SELECT
    restaurant_order_id                                        AS restaurant_order_id,
    order_id                                                   AS order_id,
    restaurant_id                                              AS restaurant_id,
    status                                                     AS status,
    estimated_prep_min                                         AS estimated_prep_min,
    accepted_at                                                AS accepted_at,
    driver_arrived_at                                          AS driver_arrived_at,
    picked_up_at                                               AS picked_up_at,
    end_reason                                                 AS end_reason,
    current_timestamp()                                        AS _processed_at,
    cdc_source_system                                          AS _source_system,
    _cdc_order_key                                             AS _cdc_order_key
  FROM standardized_table
)
SELECT * FROM final_projection;

CREATE OR REFRESH STREAMING TABLE silver.silver_restaurant_orders
COMMENT "Silver: atendimentos por restaurante dentro de cada pedido (SCD1, grão base do Lakehouse)"
TBLPROPERTIES ('delta.feature.timestampNtz' = 'supported');

CREATE FLOW silver_restaurant_orders_cdc AS AUTO CDC INTO silver.silver_restaurant_orders
FROM STREAM(silver_restaurant_orders_stg)
KEYS (restaurant_order_id)
SEQUENCE BY _cdc_order_key
COLUMNS * EXCEPT (_cdc_order_key)
STORED AS SCD TYPE 1;
