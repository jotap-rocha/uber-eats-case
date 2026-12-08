-- Bronze: deliveries (Postgres, fiel ao DDL + contrato cdc_*).
-- dropoff_address, dropoff_latitude e dropoff_longitude ficam aqui e NÃO passam para a Silver.

CREATE OR REFRESH STREAMING TABLE bronze.bronze_deliveries (
  CONSTRAINT bronze_deliveries_pk_not_null EXPECT (delivery_id IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT bronze_deliveries_rescued_empty EXPECT (_rescued_data IS NULL) ON VIOLATION FAIL UPDATE
)
COMMENT "Bronze fiel à fonte: deliveries (Postgres) — inclui endereço e coordenadas (restrito à Bronze)"
TBLPROPERTIES ('delta.feature.timestampNtz' = 'supported')
AS
SELECT
  parsed.delivery_id,
  parsed.order_id,
  parsed.status,
  parsed.dropoff_address,
  CAST(parsed.dropoff_latitude AS DECIMAL(9, 6)) AS dropoff_latitude,
  CAST(parsed.dropoff_longitude AS DECIMAL(9, 6)) AS dropoff_longitude,
  CAST(parsed.distance_km AS DECIMAL(6, 2)) AS distance_km,
  CAST(parsed.promised_at AS TIMESTAMP_NTZ) AS promised_at,
  CAST(parsed.finished_at AS TIMESTAMP_NTZ) AS finished_at,
  parsed.failure_reason,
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
      'delivery_id BIGINT, order_id BIGINT, status STRING, dropoff_address STRING, dropoff_latitude STRING, dropoff_longitude STRING, distance_km STRING, promised_at STRING, finished_at STRING, failure_reason STRING, created_at STRING, updated_at STRING, _ab_cdc_lsn DECIMAL(20,0), _ab_cdc_updated_at STRING, _ab_cdc_deleted_at STRING, _rescued_data STRING',
      map('mode', 'PERMISSIVE', 'columnNameOfCorruptRecord', '_rescued_data')
    ) AS parsed
  FROM STREAM(${catalog}.${raw_schema}.${raw_prefix}_raw__stream_deliveries)
);
