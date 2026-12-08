-- Bronze: orders (Postgres, fiel ao DDL + contrato cdc_*).
-- customer_id entra na Bronze por fidelidade à fonte e NÃO passa para a Silver.

CREATE OR REFRESH STREAMING TABLE bronze.bronze_orders (
  CONSTRAINT bronze_orders_pk_not_null EXPECT (order_id IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT bronze_orders_rescued_empty EXPECT (_rescued_data IS NULL) ON VIOLATION FAIL UPDATE
)
COMMENT "Bronze fiel à fonte: orders (Postgres) com contrato canônico cdc_*"
TBLPROPERTIES ('delta.feature.timestampNtz' = 'supported')
AS
SELECT
  parsed.order_id,
  parsed.tracking_code,
  parsed.checkout_id,
  parsed.customer_id,
  parsed.city_id,
  parsed.status,
  CAST(parsed.placed_at AS TIMESTAMP_NTZ) AS placed_at,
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
      'order_id BIGINT, tracking_code STRING, checkout_id BIGINT, customer_id BIGINT, city_id INT, status STRING, placed_at STRING, created_at STRING, updated_at STRING, _ab_cdc_lsn DECIMAL(20,0), _ab_cdc_updated_at STRING, _ab_cdc_deleted_at STRING, _rescued_data STRING',
      map('mode', 'PERMISSIVE', 'columnNameOfCorruptRecord', '_rescued_data')
    ) AS parsed
  FROM STREAM(${catalog}.${raw_schema}.${raw_prefix}_raw__stream_orders)
);
