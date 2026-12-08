-- Silver: orders (SCD1 via AUTO CDC INTO).
-- Estilo pl_ubereats_silver (leitura -> tipagem/padronização -> projeção/metadados).
-- Sem customer_id, tracking_code nem checkout_id (contrato ODCS T2).
-- Política de DELETE v1: cdc_operation = 'd' não é aplicado (vai para ctl.deletes_ignorados).

CREATE TEMPORARY STREAMING VIEW silver_orders_stg (
  CONSTRAINT silver_orders_pk_not_null EXPECT (order_id IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_orders_city_not_null EXPECT (city_id IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_orders_placed_at_not_null EXPECT (placed_at IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_orders_status_valid EXPECT (
    status IN (
      'in_analysis', 'preparing', 'partially_ready', 'ready_for_pickup',
      'partially_picked_up', 'out_for_delivery', 'delivered', 'completed',
      'undelivered', 'cancelled'
    )
  ) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_orders_city_id_pattern EXPECT (city_id BETWEEN 1000000 AND 5999999)
)
AS
-- 1. LEITURA (Bronze, excluindo deletes na v1)
WITH bronze_table AS (
  SELECT *
  FROM STREAM(bronze.bronze_orders)
  WHERE cdc_operation <> 'd'
),

-- 2. TIPAGEM E PADRONIZAÇÃO (sem COALESCE inventivo)
standardized_table AS (
  SELECT
    CAST(order_id AS BIGINT)                                   AS order_id,
    CAST(city_id AS INT)                                       AS city_id,
    LOWER(TRIM(CAST(status AS STRING)))                        AS status,
    CAST(placed_at AS TIMESTAMP_NTZ)                           AS placed_at,
    cdc_source_system,
    STRUCT(cdc_sequence, cdc_commit_ts, _ingested_at)          AS _cdc_order_key
  FROM bronze_table
),

-- 3. PROJEÇÃO FINAL E METADADOS (exatamente T2 + metadados técnicos)
final_projection AS (
  SELECT
    order_id                                                   AS order_id,
    city_id                                                    AS city_id,
    status                                                     AS status,
    placed_at                                                  AS placed_at,
    current_timestamp()                                        AS _processed_at,
    cdc_source_system                                          AS _source_system,
    _cdc_order_key                                             AS _cdc_order_key
  FROM standardized_table
)
SELECT * FROM final_projection;

CREATE OR REFRESH STREAMING TABLE silver.silver_orders
COMMENT "Silver: pedidos aprovados deduplicados (SCD1), sem dados de cliente (contrato ODCS T2)"
TBLPROPERTIES ('delta.feature.timestampNtz' = 'supported');

CREATE FLOW silver_orders_cdc AS AUTO CDC INTO silver.silver_orders
FROM STREAM(silver_orders_stg)
KEYS (order_id)
SEQUENCE BY _cdc_order_key
COLUMNS * EXCEPT (_cdc_order_key)
STORED AS SCD TYPE 1;
