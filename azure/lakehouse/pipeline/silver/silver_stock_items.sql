-- Silver: stock_items (SCD1 via AUTO CDC INTO).
-- Itens de estoque dos restaurantes (saldo e unidade).
-- Política de DELETE v1: cdc_operation = 'd' não é aplicado (vai para ctl.deletes_ignorados).

CREATE TEMPORARY STREAMING VIEW silver_stock_items_stg (
  CONSTRAINT silver_si_pk_not_null EXPECT (stock_item_id IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_si_restaurant_not_null EXPECT (restaurant_id IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_si_name_not_null EXPECT (name IS NOT NULL AND LENGTH(name) > 0) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_si_kind_valid EXPECT (kind IN ('ready', 'prepared', 'ingredient')) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_si_unit_valid EXPECT (unit IN ('unit', 'gram', 'portion')) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_si_on_hand_non_negative EXPECT (
    quantity_on_hand IS NOT NULL AND quantity_on_hand >= 0
  ) ON VIOLATION FAIL UPDATE
)
AS
-- 1. LEITURA (Bronze, excluindo deletes na v1)
WITH bronze_table AS (
  SELECT *
  FROM STREAM(bronze.bronze_stock_items)
  WHERE cdc_operation <> 'd'
),

-- 2. TIPAGEM E PADRONIZAÇÃO
standardized_table AS (
  SELECT
    CAST(stock_item_id AS BIGINT)                              AS stock_item_id,
    CAST(restaurant_id AS BIGINT)                              AS restaurant_id,
    TRIM(CAST(name AS STRING))                                 AS name,
    LOWER(TRIM(CAST(kind AS STRING)))                          AS kind,
    LOWER(TRIM(CAST(unit AS STRING)))                          AS unit,
    CAST(quantity_on_hand AS DECIMAL(12, 3))                   AS quantity_on_hand,
    cdc_source_system,
    STRUCT(cdc_sequence, cdc_commit_ts, _ingested_at)          AS _cdc_order_key
  FROM bronze_table
),

-- 3. PROJEÇÃO FINAL E METADADOS (exatamente T2 + metadados técnicos)
final_projection AS (
  SELECT
    stock_item_id                                              AS stock_item_id,
    restaurant_id                                              AS restaurant_id,
    name                                                       AS name,
    kind                                                       AS kind,
    unit                                                       AS unit,
    quantity_on_hand                                           AS quantity_on_hand,
    current_timestamp()                                        AS _processed_at,
    cdc_source_system                                          AS _source_system,
    _cdc_order_key                                             AS _cdc_order_key
  FROM standardized_table
)
SELECT * FROM final_projection;

CREATE OR REFRESH STREAMING TABLE silver.silver_stock_items
COMMENT "Silver: itens de estoque por restaurante (SCD1)";

CREATE FLOW silver_stock_items_cdc AS AUTO CDC INTO silver.silver_stock_items
FROM STREAM(silver_stock_items_stg)
KEYS (stock_item_id)
SEQUENCE BY _cdc_order_key
COLUMNS * EXCEPT (_cdc_order_key)
STORED AS SCD TYPE 1;
