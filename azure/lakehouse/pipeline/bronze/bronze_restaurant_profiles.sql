-- Bronze: restaurant_profiles (MongoDB, fiel ao documento F3 + contrato cdc_*).
-- Com source-mongodb-v2 (schema_enforced=false), o documento vem em `_airbyte_data.data`.
-- `menu_items` permanece na Bronze e NÃO sobe para a Silver (D9).

CREATE OR REFRESH STREAMING TABLE bronze.bronze_restaurant_profiles (
  CONSTRAINT bronze_restaurant_profiles_pk_not_null EXPECT (_id IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT bronze_restaurant_profiles_rescued_empty EXPECT (_rescued_data IS NULL) ON VIOLATION FAIL UPDATE
)
COMMENT "Bronze fiel à fonte: restaurant_profiles (MongoDB) — inclui service_windows e menu_items"
TBLPROPERTIES ('delta.feature.timestampNtz' = 'supported')
AS
SELECT
  CAST(parsed.data._id AS BIGINT) AS _id,
  parsed.data.service_windows AS service_windows,
  parsed.data.menu_items AS menu_items,
  CAST(from_utc_timestamp(CAST(parsed.data.created_at AS TIMESTAMP), 'America/Sao_Paulo') AS TIMESTAMP_NTZ) AS created_at,
  CAST(from_utc_timestamp(CAST(parsed.data.updated_at AS TIMESTAMP), 'America/Sao_Paulo') AS TIMESTAMP_NTZ) AS updated_at,
  parsed._rescued_data,
  CASE WHEN parsed._ab_cdc_deleted_at IS NOT NULL THEN 'd' ELSE 'u' END AS cdc_operation,
  CASE
    WHEN parsed._ab_cdc_updated_at IS NOT NULL THEN CAST(parsed._ab_cdc_updated_at AS TIMESTAMP)
    ELSE _airbyte_extracted_at
  END AS cdc_commit_ts,
  CASE
    WHEN parsed._ab_cdc_cursor IS NOT NULL THEN CAST(parsed._ab_cdc_cursor AS DECIMAL(20, 0))
    ELSE CAST(unix_micros(_airbyte_extracted_at) AS DECIMAL(20, 0))
  END AS cdc_sequence,
  'mongodb-ubereats' AS cdc_source_system,
  _airbyte_extracted_at AS _ingested_at
FROM (
  SELECT
    _airbyte_extracted_at,
    from_json(
      _airbyte_data,
      '_id BIGINT, data STRUCT<_id: BIGINT, service_windows: ARRAY<STRUCT<start_time: STRING, end_time: STRING>>, menu_items: STRING, created_at: STRING, updated_at: STRING>, _ab_cdc_cursor DECIMAL(20,0), _ab_cdc_updated_at STRING, _ab_cdc_deleted_at STRING, _rescued_data STRING',
      map('mode', 'PERMISSIVE', 'columnNameOfCorruptRecord', '_rescued_data')
    ) AS parsed
  FROM STREAM(${catalog}.${raw_schema}.${raw_prefix}_raw__stream_restaurant_profiles)
);
