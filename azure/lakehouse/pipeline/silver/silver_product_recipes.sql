-- Silver: product_recipes (SCD1 via AUTO CDC INTO).
-- Ficha técnica por produto e item de estoque (premissa: imutável no ano).
-- Política de DELETE v1: cdc_operation = 'd' não é aplicado (vai para ctl.deletes_ignorados).

CREATE TEMPORARY STREAMING VIEW silver_product_recipes_stg (
  CONSTRAINT silver_pr_pk_not_null EXPECT (
    product_id IS NOT NULL AND stock_item_id IS NOT NULL
  ) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_pr_quantity_positive EXPECT (
    quantity IS NOT NULL AND quantity > 0
  ) ON VIOLATION FAIL UPDATE
)
AS
-- 1. LEITURA (Bronze, excluindo deletes na v1)
WITH bronze_table AS (
  SELECT *
  FROM STREAM(bronze.bronze_product_recipes)
  WHERE cdc_operation <> 'd'
),

-- 2. TIPAGEM E PADRONIZAÇÃO
standardized_table AS (
  SELECT
    CAST(product_id AS BIGINT)                                 AS product_id,
    CAST(stock_item_id AS BIGINT)                              AS stock_item_id,
    CAST(quantity AS DECIMAL(12, 3))                           AS quantity,
    cdc_source_system,
    STRUCT(cdc_sequence, cdc_commit_ts, _ingested_at)          AS _cdc_order_key
  FROM bronze_table
),

-- 3. PROJEÇÃO FINAL E METADADOS (exatamente T2 + metadados técnicos)
final_projection AS (
  SELECT
    product_id                                                 AS product_id,
    stock_item_id                                              AS stock_item_id,
    quantity                                                   AS quantity,
    current_timestamp()                                        AS _processed_at,
    cdc_source_system                                          AS _source_system,
    _cdc_order_key                                             AS _cdc_order_key
  FROM standardized_table
)
SELECT * FROM final_projection;

CREATE OR REFRESH STREAMING TABLE silver.silver_product_recipes
COMMENT "Silver: ficha técnica por produto e item de estoque (SCD1)";

CREATE FLOW silver_product_recipes_cdc AS AUTO CDC INTO silver.silver_product_recipes
FROM STREAM(silver_product_recipes_stg)
KEYS (product_id, stock_item_id)
SEQUENCE BY _cdc_order_key
COLUMNS * EXCEPT (_cdc_order_key)
STORED AS SCD TYPE 1;
