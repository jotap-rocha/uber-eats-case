-- Bronze: product_recipes (Postgres, fiel ao DDL + contrato cdc_*).

CREATE OR REFRESH STREAMING TABLE bronze.bronze_product_recipes (
  CONSTRAINT bronze_product_recipes_pk_not_null EXPECT (product_id IS NOT NULL AND stock_item_id IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT bronze_product_recipes_rescued_empty EXPECT (_rescued_data IS NULL) ON VIOLATION FAIL UPDATE
)
COMMENT "Bronze fiel à fonte: product_recipes (Postgres) com contrato canônico cdc_*"
TBLPROPERTIES ('delta.feature.timestampNtz' = 'supported')
AS
SELECT
  parsed.product_id,
  parsed.stock_item_id,
  CAST(parsed.quantity AS DECIMAL(12, 3)) AS quantity,
  CAST(parsed.created_at AS TIMESTAMP_NTZ) AS created_at,
  CAST(parsed.updated_at AS TIMESTAMP_NTZ) AS updated_at,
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
      'product_id BIGINT, stock_item_id BIGINT, quantity STRING, created_at STRING, updated_at STRING, _ab_cdc_lsn DECIMAL(20,0), _ab_cdc_updated_at STRING, _ab_cdc_deleted_at STRING, _rescued_data STRING',
      map('mode', 'PERMISSIVE', 'columnNameOfCorruptRecord', '_rescued_data')
    ) AS parsed
  FROM STREAM(${catalog}.${raw_schema}.${raw_prefix}_raw__stream_product_recipes)
);
