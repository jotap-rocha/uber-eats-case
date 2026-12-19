-- 01_sources_and_watermarks.sql — Confluent Cloud for Apache Flink Serverless (ADR 025)
-- FINOPS: sempre executar STOP em todos os statements ativos ao fim da sessão.
-- FUSO (L0 #4): colunas timestamp do Postgres são TIMESTAMP WITHOUT TIME ZONE em America/Sao_Paulo (UTC-3 fixo).
-- Tolerância a evento atrasado (ADR 021): WATERMARK de 30 segundos.

SET 'table.local-time-zone' = 'America/Sao_Paulo';

-- 1. Tabelas de referência compactadas (versionadas para Temporal Join determinístico em replay A10)
ALTER TABLE `ref.mongo.restaurant_profiles`
MODIFY (
  event_time AS TO_TIMESTAMP_LTZ(updated_at_ms, 3),
  WATERMARK FOR event_time AS event_time - INTERVAL '30' SECOND,
  PRIMARY KEY (restaurant_id) NOT ENFORCED
)
SET ('changelog.mode' = 'upsert');

ALTER TABLE `raw.pg.ubereats.restaurants`
MODIFY (
  event_time AS TO_TIMESTAMP_LTZ(updated_at, 3),
  WATERMARK FOR event_time AS event_time - INTERVAL '30' SECOND,
  PRIMARY KEY (restaurant_id) NOT ENFORCED
)
SET ('changelog.mode' = 'upsert');

ALTER TABLE `raw.pg.ubereats.cities`
MODIFY (
  event_time AS TO_TIMESTAMP_LTZ(updated_at, 3),
  WATERMARK FOR event_time AS event_time - INTERVAL '30' SECOND,
  PRIMARY KEY (city_id) NOT ENFORCED
)
SET ('changelog.mode' = 'upsert');

-- 2. Streams transacionais do Postgres (6 tabelas da ADR 021) com Watermark de 30 s
ALTER TABLE `raw.pg.ubereats.orders`
MODIFY (
  event_time AS TO_TIMESTAMP_LTZ(updated_at, 3),
  WATERMARK FOR event_time AS event_time - INTERVAL '30' SECOND
);

ALTER TABLE `raw.pg.ubereats.restaurant_orders`
MODIFY (
  event_time AS TO_TIMESTAMP_LTZ(updated_at, 3),
  WATERMARK FOR event_time AS event_time - INTERVAL '30' SECOND
);

ALTER TABLE `raw.pg.ubereats.restaurant_order_status_transitions`
MODIFY (
  event_time AS TO_TIMESTAMP_LTZ(occurred_at, 3),
  WATERMARK FOR event_time AS event_time - INTERVAL '30' SECOND
);

ALTER TABLE `raw.pg.ubereats.deliveries`
MODIFY (
  event_time AS TO_TIMESTAMP_LTZ(updated_at, 3),
  WATERMARK FOR event_time AS event_time - INTERVAL '30' SECOND
);

ALTER TABLE `raw.pg.ubereats.driver_assignments`
MODIFY (
  event_time AS TO_TIMESTAMP_LTZ(updated_at, 3),
  WATERMARK FOR event_time AS event_time - INTERVAL '30' SECOND
);

ALTER TABLE `raw.pg.ubereats.shifts`
MODIFY (
  event_time AS TO_TIMESTAMP_LTZ(updated_at, 3),
  WATERMARK FOR event_time AS event_time - INTERVAL '30' SECOND
);
