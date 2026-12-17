-- Silver: restaurant_order_status_transitions (append-only, histórico de transições; base de A8).
-- Política de DELETE v1: qualquer cdc_operation = 'd' derruba a execução (ON VIOLATION FAIL UPDATE).

CREATE TEMPORARY VIEW silver_rost_cdc_guard (
  CONSTRAINT silver_rost_no_delete EXPECT (cdc_operation <> 'd') ON VIOLATION FAIL UPDATE
)
AS
SELECT *
FROM bronze.bronze_restaurant_order_status_transitions;

CREATE OR REFRESH MATERIALIZED VIEW silver.silver_restaurant_order_status_transitions (
  CONSTRAINT silver_rost_pk_not_null EXPECT (
    restaurant_order_id IS NOT NULL AND sequence_number IS NOT NULL
  ) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_rost_to_status_valid EXPECT (
    to_status IN (
      'in_analysis', 'accepted', 'preparing', 'ready_for_pickup',
      'picked_up', 'cancelled', 'rejected'
    )
  ) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_rost_actor_valid EXPECT (
    actor IN ('customer', 'restaurant', 'driver', 'platform')
  ) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_rost_occurred_at_not_null EXPECT (occurred_at IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_rost_from_status_pattern EXPECT (
    from_status IS NULL OR from_status IN ('in_analysis', 'accepted', 'preparing', 'ready_for_pickup')
  )
)
COMMENT "Silver: histórico append-only de transições de status dos atendimentos (deduplicado contra retries de ingestão; base A8)"
TBLPROPERTIES ('delta.feature.timestampNtz' = 'supported')
AS
-- 1. LEITURA (Bronze via guarda de DELETE, deduplicando retries de snapshot do Airbyte por PK)
WITH bronze_table AS (
  SELECT *
  FROM silver_rost_cdc_guard
  QUALIFY ROW_NUMBER() OVER (
    PARTITION BY restaurant_order_id, sequence_number
    ORDER BY cdc_sequence DESC, cdc_commit_ts DESC, _ingested_at DESC
  ) = 1
),

-- 2. TIPAGEM E PADRONIZAÇÃO
standardized_table AS (
  SELECT
    CAST(restaurant_order_id AS BIGINT)                        AS restaurant_order_id,
    CAST(sequence_number AS SMALLINT)                          AS sequence_number,
    CASE
      WHEN from_status IS NOT NULL THEN LOWER(TRIM(CAST(from_status AS STRING)))
      ELSE NULL
    END                                                        AS from_status,
    LOWER(TRIM(CAST(to_status AS STRING)))                     AS to_status,
    LOWER(TRIM(CAST(actor AS STRING)))                         AS actor,
    CASE
      WHEN reason IS NOT NULL THEN LOWER(TRIM(CAST(reason AS STRING)))
      ELSE NULL
    END                                                        AS reason,
    CAST(occurred_at AS TIMESTAMP_NTZ)                         AS occurred_at,
    cdc_source_system
  FROM bronze_table
),

-- 3. PROJEÇÃO FINAL E METADADOS (exatamente T2 + metadados técnicos)
final_projection AS (
  SELECT
    restaurant_order_id                                        AS restaurant_order_id,
    sequence_number                                            AS sequence_number,
    from_status                                                AS from_status,
    to_status                                                  AS to_status,
    actor                                                      AS actor,
    reason                                                     AS reason,
    occurred_at                                                AS occurred_at,
    current_timestamp()                                        AS _processed_at,
    cdc_source_system                                          AS _source_system
  FROM standardized_table
)
SELECT * FROM final_projection;
