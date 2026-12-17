-- Bronze: order_items (Postgres, tabela de histórico — DELETE derruba a execução).
-- Monetários (unit_price, total_amount) lidos como STRING e convertidos para DECIMAL(12,2).

CREATE OR REFRESH STREAMING TABLE bronze.bronze_order_items (
  CONSTRAINT bronze_order_items_pk_not_null EXPECT (restaurant_order_id IS NOT NULL AND line_number IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT bronze_order_items_unit_price_exact EXPECT (raw_unit_price IS NOT NULL AND unit_price IS NOT NULL AND unit_price >= 0) ON VIOLATION FAIL UPDATE,
  CONSTRAINT bronze_order_items_total_amount_exact EXPECT (raw_total_amount IS NOT NULL AND total_amount IS NOT NULL AND total_amount >= 0) ON VIOLATION FAIL UPDATE,
  CONSTRAINT bronze_order_items_no_delete EXPECT (cdc_operation <> 'd') ON VIOLATION FAIL UPDATE,
  CONSTRAINT bronze_order_items_rescued_empty EXPECT (_rescued_data IS NULL) ON VIOLATION FAIL UPDATE
)
COMMENT "Bronze fiel à fonte: order_items (Postgres) — monetários via STRING -> DECIMAL(12,2), sem DELETE"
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
  parsed._rescued_data,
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
      'restaurant_order_id BIGINT, line_number INT, product_id BIGINT, product_name STRING, unit_price STRING, quantity INT, total_amount STRING, created_at STRING, _ab_cdc_lsn DECIMAL(20,0), _ab_cdc_updated_at STRING, _ab_cdc_deleted_at STRING, _rescued_data STRING',
      map('mode', 'PERMISSIVE', 'columnNameOfCorruptRecord', '_rescued_data')
    ) AS parsed
  FROM STREAM(${catalog}.${raw_schema}.${raw_prefix}_raw__stream_order_items)
);
