-- Fatia vertical de prova no Databricks DEV (Task 09 — Gate 2).
-- Exercita landing (airbyte_internal) -> Bronze (schema explícito, contrato cdc_*, decimal
-- via STRING -> DECIMAL(12,2)) -> Silver (AUTO CDC INTO, chave simples e chave composta,
-- quarentena de DELETE em cadastro e falha explícita em histórico) -> Gold mínima.

-- =============================================================================
-- 1. BRONZE (fiel à fonte, schema explícito, contrato cdc_*)
-- =============================================================================

CREATE OR REFRESH STREAMING TABLE ${schema_prefix}bronze.prova_cities (
  CONSTRAINT bronze_cities_payload_present EXPECT (city_id IS NOT NULL) ON VIOLATION FAIL UPDATE
)
COMMENT "Bronze da prova vertical: cities com contrato canônico cdc_*"
TBLPROPERTIES ('delta.feature.timestampNtz' = 'supported')
AS
SELECT
  parsed.city_id,
  parsed.name,
  parsed.state_code,
  CAST(parsed.created_at AS TIMESTAMP_NTZ) AS created_at,
  CAST(parsed.updated_at AS TIMESTAMP_NTZ) AS updated_at,
  CASE WHEN parsed._ab_cdc_deleted_at IS NOT NULL THEN 'd' ELSE 'u' END AS cdc_operation,
  CAST(parsed._ab_cdc_updated_at AS TIMESTAMP) AS cdc_commit_ts,
  CAST(parsed._ab_cdc_lsn AS DECIMAL(20, 0)) AS cdc_sequence,
  'postgres-ubereats' AS cdc_source_system,
  _airbyte_extracted_at AS _ingested_at
FROM (
  SELECT
    _airbyte_extracted_at,
    from_json(
      _airbyte_data,
      'city_id INT, name STRING, state_code STRING, created_at STRING, updated_at STRING, _ab_cdc_lsn DECIMAL(20,0), _ab_cdc_updated_at STRING, _ab_cdc_deleted_at STRING'
    ) AS parsed
  FROM STREAM(${catalog}.${raw_schema}.prova_raw__stream_cities)
);

CREATE OR REFRESH STREAMING TABLE ${schema_prefix}bronze.prova_order_items (
  CONSTRAINT bronze_items_pk_present EXPECT (restaurant_order_id IS NOT NULL AND line_number IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT bronze_items_unit_price_exact EXPECT (raw_unit_price IS NOT NULL AND unit_price IS NOT NULL AND unit_price >= 0) ON VIOLATION FAIL UPDATE,
  CONSTRAINT bronze_items_total_exact EXPECT (raw_total_amount IS NOT NULL AND total_amount IS NOT NULL AND total_amount >= 0) ON VIOLATION FAIL UPDATE,
  CONSTRAINT bronze_items_no_delete EXPECT (cdc_operation <> 'd') ON VIOLATION FAIL UPDATE
)
COMMENT "Bronze da prova vertical: order_items (chave composta, monetário lido como STRING -> DECIMAL(12,2), proibido DELETE)"
TBLPROPERTIES ('delta.feature.timestampNtz' = 'supported')
AS
SELECT
  parsed.restaurant_order_id,
  CAST(parsed.line_number AS SMALLINT) AS line_number,
  parsed.product_id,
  parsed.product_name,
  parsed.unit_price AS raw_unit_price,
  parsed.total_amount AS raw_total_amount,
  CAST(parsed.unit_price AS DECIMAL(12, 2)) AS unit_price,
  parsed.quantity,
  CAST(parsed.total_amount AS DECIMAL(12, 2)) AS total_amount,
  CAST(parsed.created_at AS TIMESTAMP_NTZ) AS created_at,
  CASE WHEN parsed._ab_cdc_deleted_at IS NOT NULL THEN 'd' ELSE 'u' END AS cdc_operation,
  CAST(parsed._ab_cdc_updated_at AS TIMESTAMP) AS cdc_commit_ts,
  CAST(parsed._ab_cdc_lsn AS DECIMAL(20, 0)) AS cdc_sequence,
  'postgres-ubereats' AS cdc_source_system,
  _airbyte_extracted_at AS _ingested_at
FROM (
  SELECT
    _airbyte_extracted_at,
    from_json(
      _airbyte_data,
      'restaurant_order_id BIGINT, line_number INT, product_id BIGINT, product_name STRING, unit_price STRING, quantity INT, total_amount STRING, created_at STRING, _ab_cdc_lsn DECIMAL(20,0), _ab_cdc_updated_at STRING, _ab_cdc_deleted_at STRING'
    ) AS parsed
  FROM STREAM(${catalog}.${raw_schema}.prova_raw__stream_order_items)
);

-- =============================================================================
-- 2. QUARENTENA DE DELETES EM CADASTROS + SILVER (AUTO CDC INTO)
-- =============================================================================

CREATE OR REFRESH STREAMING TABLE ${schema_prefix}ctl.deletes_ignorados
COMMENT "Quarentena contada de operações DELETE em tabelas de cadastro/estado (nenhum d é aplicado na Silver)"
AS
SELECT
  'cities' AS table_name,
  CAST(city_id AS STRING) AS record_key,
  cdc_commit_ts,
  cdc_sequence,
  cdc_source_system
FROM STREAM(${schema_prefix}bronze.prova_cities)
WHERE cdc_operation = 'd';

CREATE OR REFRESH STREAMING TABLE ${schema_prefix}silver.prova_cities
COMMENT "Silver da prova vertical: cities deduplicada por AUTO CDC INTO (sem aplicar DELETE)";

CREATE FLOW prova_cities_cdc AS AUTO CDC INTO
  ${schema_prefix}silver.prova_cities
FROM (
  SELECT city_id, name, state_code, cdc_sequence, cdc_commit_ts
  FROM STREAM(${schema_prefix}bronze.prova_cities)
  WHERE cdc_operation <> 'd'
)
KEYS (city_id)
SEQUENCE BY struct(cdc_sequence, cdc_commit_ts)
COLUMNS * EXCEPT (cdc_sequence, cdc_commit_ts)
STORED AS SCD TYPE 1;

CREATE OR REFRESH STREAMING TABLE ${schema_prefix}silver.prova_order_items
COMMENT "Silver da prova vertical: order_items com chave composta e DECIMAL(12,2) exato";

CREATE FLOW prova_order_items_cdc AS AUTO CDC INTO
  ${schema_prefix}silver.prova_order_items
FROM (
  SELECT
    restaurant_order_id,
    line_number,
    product_id,
    unit_price,
    quantity,
    total_amount,
    cdc_sequence,
    cdc_commit_ts
  FROM STREAM(${schema_prefix}bronze.prova_order_items)
)
KEYS (restaurant_order_id, line_number)
SEQUENCE BY struct(cdc_sequence, cdc_commit_ts)
COLUMNS * EXCEPT (cdc_sequence, cdc_commit_ts)
STORED AS SCD TYPE 1;

-- =============================================================================
-- 3. GOLD MÍNIMA DA PROVA VERTICAL
-- =============================================================================

CREATE OR REFRESH MATERIALIZED VIEW ${schema_prefix}gold.prova_resumo (
  restaurant_order_id BIGINT COMMENT "Identificador do atendimento na fatia vertical",
  qtd_linhas BIGINT COMMENT "Quantidade de linhas distintas na chave composta",
  qtd_unidades BIGINT COMMENT "Soma de unidades compradas no atendimento",
  valor_itens DECIMAL(12, 2) COMMENT "Soma exata em centavos dos itens do atendimento"
)
COMMENT "Gold mínima da prova vertical (Gate 2) para validar agregação DECIMAL(12,2) e chave composta"
AS
SELECT
  restaurant_order_id,
  COUNT(*) AS qtd_linhas,
  CAST(SUM(quantity) AS BIGINT) AS qtd_unidades,
  CAST(SUM(total_amount) AS DECIMAL(12, 2)) AS valor_itens
FROM ${schema_prefix}silver.prova_order_items
GROUP BY restaurant_order_id;
