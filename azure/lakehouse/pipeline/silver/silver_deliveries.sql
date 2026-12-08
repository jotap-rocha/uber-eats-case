-- Silver: deliveries (SCD1 via AUTO CDC INTO).
-- Endereço e coordenadas (dropoff_address, dropoff_latitude, dropoff_longitude) ficam na Bronze e NÃO sobem.
-- Política de DELETE v1: cdc_operation = 'd' não é aplicado (vai para ctl.deletes_ignorados).

CREATE TEMPORARY STREAMING VIEW silver_deliveries_stg (
  CONSTRAINT silver_deliveries_pk_not_null EXPECT (delivery_id IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_deliveries_order_id_not_null EXPECT (order_id IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_deliveries_status_valid EXPECT (
    status IN (
      'awaiting_assignment', 'assigned', 'in_transit',
      'delivered', 'undelivered', 'cancelled'
    )
  ) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_deliveries_failure_coherent EXPECT (
    (status = 'undelivered' AND failure_reason IN ('customer_absent', 'driver_unable'))
    OR (status <> 'undelivered' AND failure_reason IS NULL)
  ) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_deliveries_finished_coherent EXPECT (
    (status IN ('delivered', 'undelivered')) = (finished_at IS NOT NULL)
  ),
  CONSTRAINT silver_deliveries_distance_non_negative EXPECT (distance_km IS NULL OR distance_km >= 0)
)
AS
-- 1. LEITURA (Bronze, excluindo deletes na v1)
WITH bronze_table AS (
  SELECT *
  FROM STREAM(bronze.bronze_deliveries)
  WHERE cdc_operation <> 'd'
),

-- 2. TIPAGEM E PADRONIZAÇÃO (sem dropoff_address / coordenadas)
standardized_table AS (
  SELECT
    CAST(delivery_id AS BIGINT)                                AS delivery_id,
    CAST(order_id AS BIGINT)                                   AS order_id,
    LOWER(TRIM(CAST(status AS STRING)))                        AS status,
    CAST(distance_km AS DECIMAL(6, 2))                         AS distance_km,
    CAST(promised_at AS TIMESTAMP_NTZ)                         AS promised_at,
    CAST(finished_at AS TIMESTAMP_NTZ)                         AS finished_at,
    CASE
      WHEN failure_reason IS NOT NULL THEN LOWER(TRIM(CAST(failure_reason AS STRING)))
      ELSE NULL
    END                                                        AS failure_reason,
    cdc_source_system,
    STRUCT(cdc_sequence, cdc_commit_ts, _ingested_at)          AS _cdc_order_key
  FROM bronze_table
),

-- 3. PROJEÇÃO FINAL E METADADOS (exatamente T2 + metadados técnicos)
final_projection AS (
  SELECT
    delivery_id                                                AS delivery_id,
    order_id                                                   AS order_id,
    status                                                     AS status,
    distance_km                                                AS distance_km,
    promised_at                                                AS promised_at,
    finished_at                                                AS finished_at,
    failure_reason                                             AS failure_reason,
    current_timestamp()                                        AS _processed_at,
    cdc_source_system                                          AS _source_system,
    _cdc_order_key                                             AS _cdc_order_key
  FROM standardized_table
)
SELECT * FROM final_projection;

CREATE OR REFRESH STREAMING TABLE silver.silver_deliveries
COMMENT "Silver: entregas por pedido (SCD1), sem endereço nem coordenadas (contrato ODCS T2)"
TBLPROPERTIES ('delta.feature.timestampNtz' = 'supported');

CREATE FLOW silver_deliveries_cdc AS AUTO CDC INTO silver.silver_deliveries
FROM STREAM(silver_deliveries_stg)
KEYS (delivery_id)
SEQUENCE BY _cdc_order_key
COLUMNS * EXCEPT (_cdc_order_key)
STORED AS SCD TYPE 1;
