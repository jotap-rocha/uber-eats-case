-- Bronze: cities (Postgres, fiel ao DDL + contrato cdc_*).

CREATE OR REFRESH STREAMING TABLE bronze.bronze_cities (
  CONSTRAINT bronze_cities_pk_not_null EXPECT (city_id IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT bronze_cities_rescued_empty EXPECT (_rescued_data IS NULL) ON VIOLATION FAIL UPDATE
)
COMMENT "Bronze fiel à fonte: cities (Postgres) com contrato canônico cdc_*"
TBLPROPERTIES ('delta.feature.timestampNtz' = 'supported')
AS
SELECT
  parsed.city_id,
  parsed.name,
  parsed.state_code,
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
      'city_id INT, name STRING, state_code STRING, created_at STRING, updated_at STRING, _ab_cdc_lsn DECIMAL(20,0), _ab_cdc_updated_at STRING, _ab_cdc_deleted_at STRING, _rescued_data STRING',
      map('mode', 'PERMISSIVE', 'columnNameOfCorruptRecord', '_rescued_data')
    ) AS parsed
  FROM STREAM(${catalog}.${raw_schema}.${raw_prefix}_raw__stream_cities)
);
