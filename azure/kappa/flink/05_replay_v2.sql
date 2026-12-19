-- 05_replay_v2.sql — Prova Real da Arquitetura Kappa (Reprocessamento A10)
-- FINOPS: sempre executar STOP em todos os statements ativos ao fim da sessão.
-- Pré-condição: MongoDB local DESLIGADO (prova uso exclusivo de ref.mongo.restaurant_profiles compactado + raw.pg.*).
-- Alteração de regra (A10): limiar da fila CITY_NO_DRIVERS alterado de 5 para 3, gravando em curated.kappa_alertas_v2.

CREATE TABLE IF NOT EXISTS `curated.kappa_alertas_v2` (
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

INSERT INTO `curated.kappa_alertas_v2`
WITH waiting_deliveries AS (
  SELECT
    o.city_id,
    CONCAT(c.name, ' - ', c.state_code) AS city_name,
    d.delivery_id,
    d.event_time
  FROM `raw.pg.ubereats.deliveries` /*+ OPTIONS('scan.startup.mode' = 'earliest-offset') */ AS d
  INNER JOIN `raw.pg.ubereats.orders` /*+ OPTIONS('scan.startup.mode' = 'earliest-offset') */ AS o
    ON d.order_id = o.order_id
  LEFT JOIN `raw.pg.ubereats.cities` FOR SYSTEM_TIME AS OF d.event_time AS c
    ON o.city_id = c.city_id
  WHERE d.status = 'awaiting_assignment'
),
city_queue AS (
  SELECT
    city_id,
    MAX(city_name) AS city_name,
    COUNT(DISTINCT delivery_id) AS waiting_count,
    MAX(event_time) AS event_time
  FROM TABLE(
    HOP(TABLE waiting_deliveries, DESCRIPTOR(event_time), INTERVAL '1' MINUTE, INTERVAL '5' MINUTE)
  )
  GROUP BY window_start, window_end, city_id
)
SELECT
  CONCAT('CITY_NO_DRIVERS:', CAST(city_id AS STRING)) AS alert_key,
  CONCAT('CITY_NO_DRIVERS:', CAST(city_id AS STRING), ':', CAST(UNIX_TIMESTAMP(CAST(event_time AS STRING)) AS STRING)) AS alert_id,
  CASE WHEN waiting_count >= 3 THEN 'ALERT_OPENED' ELSE 'ALERT_CLOSED' END AS event_type,
  'CITY_NO_DRIVERS' AS alert_type,
  'city' AS entity_type,
  CAST(city_id AS STRING) AS entity_id,
  city_name AS entity_name,
  city_id,
  city_name,
  'v2-replay' AS rule_version,
  CAST(waiting_count AS DOUBLE) AS trigger_metric_value,
  CAST(NULL AS INT) AS avoidable_lost_orders,
  event_time,
  CURRENT_TIMESTAMP AS emitted_at,
  CASE WHEN waiting_count < 2 THEN 'queue_normalized' ELSE CAST(NULL AS STRING) END AS close_reason,
  CONCAT('{"waiting_count":', CAST(waiting_count AS STRING), ',"threshold":3}') AS details_json
FROM city_queue
WHERE waiting_count >= 3 OR waiting_count < 2;
