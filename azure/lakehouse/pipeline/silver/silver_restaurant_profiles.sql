-- Silver: restaurant_profiles (janelas diárias de funcionamento explodidas do MongoDB).
-- SCD1 no perfil atual por restaurante + MATERIALIZED VIEW explodida (1 linha por janela).
-- Cardápio permanece somente na Bronze (D9 / Task 13 ac5).
-- Política de DELETE v1: cdc_operation = 'd' não é aplicado (vai para ctl.deletes_ignorados).

CREATE TEMPORARY STREAMING VIEW silver_restaurant_profiles_stg (
  CONSTRAINT silver_rp_id_not_null EXPECT (restaurant_id IS NOT NULL) ON VIOLATION FAIL UPDATE
)
AS
SELECT
  CAST(_id AS BIGINT)                                          AS restaurant_id,
  service_windows                                              AS service_windows,
  cdc_source_system                                            AS _source_system,
  STRUCT(cdc_sequence, cdc_commit_ts, _ingested_at)            AS _cdc_order_key
FROM STREAM(bronze.bronze_restaurant_profiles)
WHERE cdc_operation <> 'd';

CREATE OR REFRESH STREAMING TABLE silver.silver_restaurant_profiles_current
COMMENT "Silver interna: estado atual (SCD1) das janelas de serviço do MongoDB por restaurante";

CREATE FLOW silver_restaurant_profiles_cdc AS AUTO CDC INTO silver.silver_restaurant_profiles_current
FROM STREAM(silver_restaurant_profiles_stg)
KEYS (restaurant_id)
SEQUENCE BY _cdc_order_key
COLUMNS * EXCEPT (_cdc_order_key)
STORED AS SCD TYPE 1;

CREATE OR REFRESH MATERIALIZED VIEW silver.silver_restaurant_profiles (
  CONSTRAINT silver_rp_pk_not_null EXPECT (
    restaurant_id IS NOT NULL AND window_number IS NOT NULL
  ) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_rp_window_range EXPECT (window_number BETWEEN 1 AND 2) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_rp_start_time_pattern EXPECT (start_time RLIKE '^[0-2][0-9]:[0-5][0-9]$'),
  CONSTRAINT silver_rp_end_time_pattern EXPECT (end_time RLIKE '^[0-2][0-9]:[0-5][0-9]$')
)
COMMENT "Silver: janelas diárias de funcionamento por restaurante (1 linha por janela, sem cardápio)"
AS
-- 1. LEITURA E EXPLOSÃO DAS JANELAS (posexplode 1-based)
WITH exploded_windows AS (
  SELECT
    restaurant_id,
    CAST(pos + 1 AS INT)                                       AS window_number,
    TRIM(CAST(win.start_time AS STRING))                       AS start_time,
    TRIM(CAST(win.end_time AS STRING))                         AS end_time,
    _source_system
  FROM silver.silver_restaurant_profiles_current
  LATERAL VIEW posexplode(service_windows) w AS pos, win
),

-- 2. PROJEÇÃO FINAL E METADADOS (exatamente T2 + metadados técnicos)
final_projection AS (
  SELECT
    restaurant_id                                              AS restaurant_id,
    window_number                                              AS window_number,
    start_time                                                 AS start_time,
    end_time                                                   AS end_time,
    current_timestamp()                                        AS _processed_at,
    _source_system                                             AS _source_system
  FROM exploded_windows
)
SELECT * FROM final_projection;
