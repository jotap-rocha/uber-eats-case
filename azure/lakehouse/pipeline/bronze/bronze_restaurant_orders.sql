-- Bronze: restaurant_orders (Postgres, fiel ao DDL + contrato cdc_*).

CREATE OR REFRESH STREAMING TABLE bronze.bronze_restaurant_orders (
  CONSTRAINT bronze_restaurant_orders_pk_not_null EXPECT (restaurant_order_id IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT bronze_restaurant_orders_rescued_empty EXPECT (_rescued_data IS NULL) ON VIOLATION FAIL UPDATE
)
COMMENT "Bronze fiel à fonte: restaurant_orders (Postgres) com contrato canônico cdc_*"
TBLPROPERTIES ('delta.feature.timestampNtz' = 'supported')
AS
SELECT
  parsed.restaurant_order_id,
  parsed.order_id,
  parsed.restaurant_id,
  parsed.status,
  parsed.estimated_prep_min,
  CAST(parsed.accepted_at AS TIMESTAMP_NTZ) AS accepted_at,
  CAST(parsed.driver_arrived_at AS TIMESTAMP_NTZ) AS driver_arrived_at,
  CAST(parsed.picked_up_at AS TIMESTAMP_NTZ) AS picked_up_at,
  parsed.end_reason,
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
      'restaurant_order_id BIGINT, order_id BIGINT, restaurant_id BIGINT, status STRING, estimated_prep_min INT, accepted_at STRING, driver_arrived_at STRING, picked_up_at STRING, end_reason STRING, created_at STRING, updated_at STRING, _ab_cdc_lsn DECIMAL(20,0), _ab_cdc_updated_at STRING, _ab_cdc_deleted_at STRING, _rescued_data STRING',
      map('mode', 'PERMISSIVE', 'columnNameOfCorruptRecord', '_rescued_data')
    ) AS parsed
  FROM STREAM(${catalog}.${raw_schema}.${raw_prefix}_raw__stream_restaurant_orders)
);
