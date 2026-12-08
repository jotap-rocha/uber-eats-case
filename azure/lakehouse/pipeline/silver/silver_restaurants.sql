-- Silver: restaurants (SCD1 via AUTO CDC INTO).
-- CNPJ, telefone, endereço e coordenadas ficam na Bronze e NÃO sobem (contrato ODCS T2).
-- Política de DELETE v1: cdc_operation = 'd' não é aplicado (vai para ctl.deletes_ignorados).

CREATE TEMPORARY STREAMING VIEW silver_restaurants_stg (
  CONSTRAINT silver_restaurants_pk_not_null EXPECT (restaurant_id IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_restaurants_name_not_null EXPECT (name IS NOT NULL AND LENGTH(name) > 0) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_restaurants_city_not_null EXPECT (city_id IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_restaurants_status_valid EXPECT (
    status IN ('active', 'suspended', 'inactive')
  ) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_restaurants_cuisine_pattern EXPECT (cuisine_type IS NOT NULL AND LENGTH(cuisine_type) > 0)
)
AS
-- 1. LEITURA (Bronze, excluindo deletes na v1)
WITH bronze_table AS (
  SELECT *
  FROM STREAM(bronze.bronze_restaurants)
  WHERE cdc_operation <> 'd'
),

-- 2. TIPAGEM E PADRONIZAÇÃO
standardized_table AS (
  SELECT
    CAST(restaurant_id AS BIGINT)                              AS restaurant_id,
    TRIM(CAST(name AS STRING))                                 AS name,
    CAST(city_id AS INT)                                       AS city_id,
    LOWER(TRIM(CAST(cuisine_type AS STRING)))                  AS cuisine_type,
    LOWER(TRIM(CAST(status AS STRING)))                        AS status,
    cdc_source_system,
    STRUCT(cdc_sequence, cdc_commit_ts, _ingested_at)          AS _cdc_order_key
  FROM bronze_table
),

-- 3. PROJEÇÃO FINAL E METADADOS (exatamente T2 + metadados técnicos)
final_projection AS (
  SELECT
    restaurant_id                                              AS restaurant_id,
    name                                                       AS name,
    city_id                                                    AS city_id,
    cuisine_type                                               AS cuisine_type,
    status                                                     AS status,
    current_timestamp()                                        AS _processed_at,
    cdc_source_system                                          AS _source_system,
    _cdc_order_key                                             AS _cdc_order_key
  FROM standardized_table
)
SELECT * FROM final_projection;

CREATE OR REFRESH STREAMING TABLE silver.silver_restaurants
COMMENT "Silver: cadastro analítico de restaurantes (SCD1, contrato ODCS T2)";

CREATE FLOW silver_restaurants_cdc AS AUTO CDC INTO silver.silver_restaurants
FROM STREAM(silver_restaurants_stg)
KEYS (restaurant_id)
SEQUENCE BY _cdc_order_key
COLUMNS * EXCEPT (_cdc_order_key)
STORED AS SCD TYPE 1;
