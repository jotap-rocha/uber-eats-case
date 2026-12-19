-- 02_curated_tables.sql — Serving Layer do Kappa (ADR 025)
-- FINOPS: sempre executar STOP em todos os statements ativos ao fim da sessão.
-- Contrato público: Avro via Schema Registry (compatibilidade BACKWARD). Sem dinheiro e sem PII.

CREATE TABLE IF NOT EXISTS `curated.kappa_alertas` (
  alert_key              STRING,
  alert_id               STRING,
  event_type             STRING,
  alert_type             STRING,
  entity_type            STRING,
  entity_id              STRING,
  entity_name            STRING,
  city_id                INT,
  city_name              STRING,
  rule_version           STRING,
  trigger_metric_value   DOUBLE,
  avoidable_lost_orders  INT,
  event_time             TIMESTAMP_LTZ(3),
  emitted_at             TIMESTAMP_LTZ(3),
  close_reason           STRING,
  details_json           STRING
) DISTRIBUTED BY HASH(alert_key) INTO 6 BUCKETS
WITH (
  'changelog.mode' = 'append',
  'kafka.cleanup-policy' = 'delete',
  'kafka.retention.time' = '7 d',
  'key.format' = 'avro-registry',
  'value.format' = 'avro-registry'
);

CREATE TABLE IF NOT EXISTS `curated.kappa_painel` (
  panel_key              STRING,
  entity_type            STRING,
  city_id                INT,
  city_name              STRING,
  restaurant_id          BIGINT,
  restaurant_name        STRING,
  order_id               BIGINT,
  status                 STRING,
  open_orders_count      INT,
  free_drivers_count     INT,
  waiting_driver_count   INT,
  wait_minutes           DOUBLE,
  symptom_flags          ARRAY<STRING>,
  is_within_window       BOOLEAN,
  late_events_count      BIGINT,
  event_time             TIMESTAMP_LTZ(3),
  data_up_to_ts          TIMESTAMP_LTZ(3),
  emitted_at             TIMESTAMP_LTZ(3),
  PRIMARY KEY (panel_key) NOT ENFORCED
) DISTRIBUTED BY HASH(panel_key) INTO 6 BUCKETS
WITH (
  'changelog.mode' = 'upsert',
  'kafka.cleanup-policy' = 'compact',
  'key.format' = 'avro-registry',
  'value.format' = 'avro-registry'
);
