-- Bronze: stock_movements (Postgres, histórico append-only — DELETE derruba a execução).

CREATE OR REFRESH STREAMING TABLE bronze.bronze_stock_movements (
  CONSTRAINT bronze_stock_movements_pk_not_null EXPECT (stock_movement_id IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT bronze_stock_movements_no_delete EXPECT (cdc_operation <> 'd') ON VIOLATION FAIL UPDATE,
  CONSTRAINT bronze_stock_movements_rescued_empty EXPECT (_rescued_data IS NULL) ON VIOLATION FAIL UPDATE
)
COMMENT "Bronze fiel à fonte: stock_movements (Postgres, histórico append-only)"
TBLPROPERTIES ('delta.feature.timestampNtz' = 'supported')
AS
SELECT
  parsed.stock_movement_id,
  parsed.stock_item_id,
  parsed.movement_type,
  CAST(parsed.quantity AS DECIMAL(12, 3)) AS quantity,
  parsed.restaurant_order_id,
  CAST(parsed.occurred_at AS TIMESTAMP_NTZ) AS occurred_at,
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
      'stock_movement_id BIGINT, stock_item_id BIGINT, movement_type STRING, quantity STRING, restaurant_order_id BIGINT, occurred_at STRING, created_at STRING, _ab_cdc_lsn DECIMAL(20,0), _ab_cdc_updated_at STRING, _ab_cdc_deleted_at STRING, _rescued_data STRING',
      map('mode', 'PERMISSIVE', 'columnNameOfCorruptRecord', '_rescued_data')
    ) AS parsed
  FROM STREAM(${catalog}.${raw_schema}.${raw_prefix}_raw__stream_stock_movements)
);
