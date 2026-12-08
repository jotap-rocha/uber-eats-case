-- Silver: stock_movements (append-only, histórico de consumo e reposição de estoque; base de G3).
-- Política de DELETE v1: qualquer cdc_operation = 'd' derruba a execução (ON VIOLATION FAIL UPDATE).

CREATE TEMPORARY STREAMING VIEW silver_sm_cdc_guard (
  CONSTRAINT silver_sm_no_delete EXPECT (cdc_operation <> 'd') ON VIOLATION FAIL UPDATE
)
AS
SELECT *
FROM STREAM(bronze.bronze_stock_movements);

CREATE OR REFRESH STREAMING TABLE silver.silver_stock_movements (
  CONSTRAINT silver_sm_pk_not_null EXPECT (stock_movement_id IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_sm_stock_item_not_null EXPECT (stock_item_id IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_sm_type_valid EXPECT (movement_type IN ('consumption', 'restock')) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_sm_quantity_positive EXPECT (quantity IS NOT NULL AND quantity > 0) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_sm_occurred_at_not_null EXPECT (occurred_at IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_sm_order_coherent EXPECT (
    (movement_type = 'consumption') = (restaurant_order_id IS NOT NULL)
  )
)
COMMENT "Silver: movimentos append-only de consumo e reposição de estoque (base de G3)"
TBLPROPERTIES ('delta.feature.timestampNtz' = 'supported')
AS
-- 1. LEITURA (Bronze via guarda de DELETE)
WITH bronze_table AS (
  SELECT *
  FROM STREAM(silver_sm_cdc_guard)
),

-- 2. TIPAGEM E PADRONIZAÇÃO
standardized_table AS (
  SELECT
    CAST(stock_movement_id AS BIGINT)                          AS stock_movement_id,
    CAST(stock_item_id AS BIGINT)                              AS stock_item_id,
    LOWER(TRIM(CAST(movement_type AS STRING)))                 AS movement_type,
    CAST(quantity AS DECIMAL(12, 3))                           AS quantity,
    CAST(restaurant_order_id AS BIGINT)                        AS restaurant_order_id,
    CAST(occurred_at AS TIMESTAMP_NTZ)                         AS occurred_at,
    cdc_source_system
  FROM bronze_table
),

-- 3. PROJEÇÃO FINAL E METADADOS (exatamente T2 + metadados técnicos)
final_projection AS (
  SELECT
    stock_movement_id                                          AS stock_movement_id,
    stock_item_id                                              AS stock_item_id,
    movement_type                                              AS movement_type,
    quantity                                                   AS quantity,
    restaurant_order_id                                        AS restaurant_order_id,
    occurred_at                                                AS occurred_at,
    current_timestamp()                                        AS _processed_at,
    cdc_source_system                                          AS _source_system
  FROM standardized_table
)
SELECT * FROM final_projection;
