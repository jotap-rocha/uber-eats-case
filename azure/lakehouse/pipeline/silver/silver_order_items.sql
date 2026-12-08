-- Silver: order_items (append-only, histórico imutável de itens do atendimento).
-- Política de DELETE v1: qualquer cdc_operation = 'd' derruba a execução (ON VIOLATION FAIL UPDATE).
-- Monetários em DECIMAL(12,2), sem COALESCE inventivo.

CREATE TEMPORARY STREAMING VIEW silver_order_items_cdc_guard (
  CONSTRAINT silver_order_items_no_delete EXPECT (cdc_operation <> 'd') ON VIOLATION FAIL UPDATE
)
AS
SELECT *
FROM STREAM(bronze.bronze_order_items);

CREATE OR REFRESH STREAMING TABLE silver.silver_order_items (
  CONSTRAINT silver_order_items_pk_not_null EXPECT (
    restaurant_order_id IS NOT NULL AND line_number IS NOT NULL
  ) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_order_items_product_not_null EXPECT (product_id IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_order_items_unit_price_valid EXPECT (
    unit_price IS NOT NULL AND unit_price >= 0
  ) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_order_items_total_amount_valid EXPECT (
    total_amount IS NOT NULL AND total_amount >= 0
  ) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_order_items_quantity_valid EXPECT (
    quantity IS NOT NULL AND quantity >= 1
  ) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_order_items_line_positive EXPECT (line_number >= 1) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_order_items_math_consistent EXPECT (total_amount = unit_price * quantity)
)
COMMENT "Silver: itens de cada atendimento (append-only, preços congelados em DECIMAL(12,2))"
AS
-- 1. LEITURA (Bronze via guarda de DELETE)
WITH bronze_table AS (
  SELECT *
  FROM STREAM(silver_order_items_cdc_guard)
),

-- 2. TIPAGEM E PADRONIZAÇÃO
standardized_table AS (
  SELECT
    CAST(restaurant_order_id AS BIGINT)                        AS restaurant_order_id,
    CAST(line_number AS SMALLINT)                              AS line_number,
    CAST(product_id AS BIGINT)                                 AS product_id,
    CAST(unit_price AS DECIMAL(12, 2))                         AS unit_price,
    CAST(quantity AS INT)                                      AS quantity,
    CAST(total_amount AS DECIMAL(12, 2))                       AS total_amount,
    cdc_source_system
  FROM bronze_table
),

-- 3. PROJEÇÃO FINAL E METADADOS (exatamente T2 + metadados técnicos)
final_projection AS (
  SELECT
    restaurant_order_id                                        AS restaurant_order_id,
    line_number                                                AS line_number,
    product_id                                                 AS product_id,
    unit_price                                                 AS unit_price,
    quantity                                                   AS quantity,
    total_amount                                               AS total_amount,
    current_timestamp()                                        AS _processed_at,
    cdc_source_system                                          AS _source_system
  FROM standardized_table
)
SELECT * FROM final_projection;
