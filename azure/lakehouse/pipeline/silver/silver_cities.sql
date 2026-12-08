-- Silver: cities (SCD1 via AUTO CDC INTO).
-- Referência geográfica canônica (código IBGE e UF padronizada em 2 letras maiúsculas).
-- Política de DELETE v1: cdc_operation = 'd' não é aplicado (vai para ctl.deletes_ignorados).

CREATE TEMPORARY STREAMING VIEW silver_cities_stg (
  CONSTRAINT silver_cities_pk_not_null EXPECT (city_id IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_cities_name_not_null EXPECT (name IS NOT NULL AND LENGTH(name) > 0) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_cities_state_not_null EXPECT (state_code IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_cities_ibge_range EXPECT (city_id BETWEEN 1000000 AND 5999999),
  CONSTRAINT silver_cities_state_code_pattern EXPECT (state_code RLIKE '^[A-Z]{2}$')
)
AS
-- 1. LEITURA (Bronze, excluindo deletes na v1)
WITH bronze_table AS (
  SELECT *
  FROM STREAM(bronze.bronze_cities)
  WHERE cdc_operation <> 'd'
),

-- 2. TIPAGEM E PADRONIZAÇÃO
standardized_table AS (
  SELECT
    CAST(city_id AS INT)                                       AS city_id,
    TRIM(CAST(name AS STRING))                                 AS name,
    UPPER(TRIM(CAST(state_code AS STRING)))                    AS state_code,
    cdc_source_system,
    STRUCT(cdc_sequence, cdc_commit_ts, _ingested_at)          AS _cdc_order_key
  FROM bronze_table
),

-- 3. PROJEÇÃO FINAL E METADADOS (exatamente T2 + metadados técnicos)
final_projection AS (
  SELECT
    city_id                                                    AS city_id,
    name                                                       AS name,
    state_code                                                 AS state_code,
    current_timestamp()                                        AS _processed_at,
    cdc_source_system                                          AS _source_system,
    _cdc_order_key                                             AS _cdc_order_key
  FROM standardized_table
)
SELECT * FROM final_projection;

CREATE OR REFRESH STREAMING TABLE silver.silver_cities
COMMENT "Silver: referência geográfica canônica (código IBGE e UF, SCD1)";

CREATE FLOW silver_cities_cdc AS AUTO CDC INTO silver.silver_cities
FROM STREAM(silver_cities_stg)
KEYS (city_id)
SEQUENCE BY _cdc_order_key
COLUMNS * EXCEPT (_cdc_order_key)
STORED AS SCD TYPE 1;
