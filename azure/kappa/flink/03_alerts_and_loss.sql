-- 03_alerts_and_loss.sql — 4 Alertas Stateful + Perda Evitável (Perguntas 1, 2 e 9 — ADR 021 + ADR 025)
-- FINOPS: sempre executar STOP em todos os statements ativos ao fim da sessão.
-- Nota: usa Temporal Joins (FOR SYSTEM_TIME AS OF) contra tabelas compactadas (MongoDB local desligado).

-- Alerta 1: RESTAURANT_UNRESPONSIVE (2+ rejeições seguidas por analysis_timeout em até 15 min sem resposta entre elas)
INSERT INTO `curated.kappa_alertas`
WITH dedup_transitions AS (
  SELECT
    restaurant_order_id,
    sequence_number,
    to_status,
    reason,
    event_time
  FROM (
    SELECT
      restaurant_order_id,
      sequence_number,
      to_status,
      reason,
      event_time,
      ROW_NUMBER() OVER (
        PARTITION BY restaurant_order_id, sequence_number
        ORDER BY event_time ASC
      ) AS rn
    FROM `raw.pg.ubereats.restaurant_order_status_transitions`
  )
  WHERE rn = 1
),
enriched_ro AS (
  SELECT
    t.restaurant_order_id,
    ro.order_id,
    ro.restaurant_id,
    r.name AS restaurant_name,
    r.city_id,
    CONCAT(c.name, ' - ', c.state_code) AS city_name,
    t.to_status,
    t.reason,
    t.event_time
  FROM dedup_transitions AS t
  INNER JOIN `raw.pg.ubereats.restaurant_orders` AS ro
    ON t.restaurant_order_id = ro.restaurant_order_id
  LEFT JOIN `raw.pg.ubereats.restaurants` FOR SYSTEM_TIME AS OF t.event_time AS r
    ON ro.restaurant_id = r.restaurant_id
  LEFT JOIN `raw.pg.ubereats.cities` FOR SYSTEM_TIME AS OF t.event_time AS c
    ON r.city_id = c.city_id
  LEFT JOIN `ref.mongo.restaurant_profiles` FOR SYSTEM_TIME AS OF t.event_time AS mp
    ON ro.restaurant_id = mp.restaurant_id
),
timeout_windows AS (
  SELECT
    restaurant_id,
    MAX(restaurant_name) AS restaurant_name,
    MAX(city_id) AS city_id,
    MAX(city_name) AS city_name,
    COUNT(*) FILTER (WHERE to_status = 'rejected' AND reason = 'analysis_timeout') AS timeout_count,
    COUNT(*) FILTER (WHERE to_status = 'accepted' OR (to_status = 'rejected' AND reason = 'restaurant_declined')) AS response_count,
    MAX(event_time) AS event_time
  FROM TABLE(
    HOP(TABLE enriched_ro, DESCRIPTOR(event_time), INTERVAL '1' MINUTE, INTERVAL '15' MINUTE)
  )
  GROUP BY window_start, window_end, restaurant_id
)
SELECT
  CONCAT('RESTAURANT_UNRESPONSIVE:', CAST(restaurant_id AS STRING)) AS alert_key,
  CONCAT('RESTAURANT_UNRESPONSIVE:', CAST(restaurant_id AS STRING), ':', CAST(UNIX_TIMESTAMP(CAST(event_time AS STRING)) AS STRING)) AS alert_id,
  'ALERT_OPENED' AS event_type,
  'RESTAURANT_UNRESPONSIVE' AS alert_type,
  'restaurant' AS entity_type,
  CAST(restaurant_id AS STRING) AS entity_id,
  restaurant_name AS entity_name,
  city_id,
  city_name,
  'v1' AS rule_version,
  CAST(timeout_count AS DOUBLE) AS trigger_metric_value,
  CAST(timeout_count AS INT) AS avoidable_lost_orders,
  event_time,
  CURRENT_TIMESTAMP AS emitted_at,
  CAST(NULL AS STRING) AS close_reason,
  CONCAT('{"timeout_count":', CAST(timeout_count AS STRING), ',"response_count":', CAST(response_count AS STRING), '}') AS details_json
FROM timeout_windows
WHERE timeout_count >= 2
  AND response_count = 0;

-- Alerta 2: CITY_NO_DRIVERS (5+ entregas esperando motorista há > 3 min; encerra quando fila < 3)
INSERT INTO `curated.kappa_alertas`
WITH waiting_deliveries AS (
  SELECT
    o.city_id,
    CONCAT(c.name, ' - ', c.state_code) AS city_name,
    d.delivery_id,
    d.event_time
  FROM `raw.pg.ubereats.deliveries` AS d
  INNER JOIN `raw.pg.ubereats.orders` AS o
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
  CASE WHEN waiting_count >= 5 THEN 'ALERT_OPENED' ELSE 'ALERT_CLOSED' END AS event_type,
  'CITY_NO_DRIVERS' AS alert_type,
  'city' AS entity_type,
  CAST(city_id AS STRING) AS entity_id,
  city_name AS entity_name,
  city_id,
  city_name,
  'v1' AS rule_version,
  CAST(waiting_count AS DOUBLE) AS trigger_metric_value,
  CAST(NULL AS INT) AS avoidable_lost_orders,
  event_time,
  CURRENT_TIMESTAMP AS emitted_at,
  CASE WHEN waiting_count < 3 THEN 'queue_normalized' ELSE CAST(NULL AS STRING) END AS close_reason,
  CONCAT('{"waiting_count":', CAST(waiting_count AS STRING), ',"threshold":5}') AS details_json
FROM city_queue
WHERE waiting_count >= 5 OR waiting_count < 3;

-- Alerta 3: RESTAURANT_PREP_DELAY_SERIES (3+ atendimentos passando de estimated_prep_min * 1.5 em 30 min)
INSERT INTO `curated.kappa_alertas`
WITH late_preps AS (
  SELECT
    ro.restaurant_id,
    r.name AS restaurant_name,
    r.city_id,
    CONCAT(c.name, ' - ', c.state_code) AS city_name,
    ro.restaurant_order_id,
    ro.event_time
  FROM `raw.pg.ubereats.restaurant_orders` AS ro
  LEFT JOIN `raw.pg.ubereats.restaurants` FOR SYSTEM_TIME AS OF ro.event_time AS r
    ON ro.restaurant_id = r.restaurant_id
  LEFT JOIN `raw.pg.ubereats.cities` FOR SYSTEM_TIME AS OF ro.event_time AS c
    ON r.city_id = c.city_id
  WHERE ro.status = 'preparing'
    AND ro.estimated_prep_min IS NOT NULL
    AND ro.accepted_at IS NOT NULL
    AND TIMESTAMPDIFF(MINUTE, TO_TIMESTAMP_LTZ(ro.accepted_at, 3), ro.event_time) > (ro.estimated_prep_min * 1.5)
),
delay_windows AS (
  SELECT
    restaurant_id,
    MAX(restaurant_name) AS restaurant_name,
    MAX(city_id) AS city_id,
    MAX(city_name) AS city_name,
    COUNT(DISTINCT restaurant_order_id) AS late_prep_count,
    MAX(event_time) AS event_time
  FROM TABLE(
    HOP(TABLE late_preps, DESCRIPTOR(event_time), INTERVAL '1' MINUTE, INTERVAL '30' MINUTE)
  )
  GROUP BY window_start, window_end, restaurant_id
)
SELECT
  CONCAT('RESTAURANT_PREP_DELAY_SERIES:', CAST(restaurant_id AS STRING)) AS alert_key,
  CONCAT('RESTAURANT_PREP_DELAY_SERIES:', CAST(restaurant_id AS STRING), ':', CAST(UNIX_TIMESTAMP(CAST(event_time AS STRING)) AS STRING)) AS alert_id,
  'ALERT_OPENED' AS event_type,
  'RESTAURANT_PREP_DELAY_SERIES' AS alert_type,
  'restaurant' AS entity_type,
  CAST(restaurant_id AS STRING) AS entity_id,
  restaurant_name AS entity_name,
  city_id,
  city_name,
  'v1' AS rule_version,
  CAST(late_prep_count AS DOUBLE) AS trigger_metric_value,
  CAST(NULL AS INT) AS avoidable_lost_orders,
  event_time,
  CURRENT_TIMESTAMP AS emitted_at,
  CAST(NULL AS STRING) AS close_reason,
  CONCAT('{"late_prep_count":', CAST(late_prep_count AS STRING), ',"window_min":30}') AS details_json
FROM delay_windows
WHERE late_prep_count >= 3;

-- Alerta 4: DRIVER_STALE_SHIFT (turno open há > 4 horas sem atribuição — prova de estado longo no Flink)
INSERT INTO `curated.kappa_alertas`
SELECT
  CONCAT('DRIVER_STALE_SHIFT:', CAST(s.shift_id AS STRING)) AS alert_key,
  CONCAT('DRIVER_STALE_SHIFT:', CAST(s.shift_id AS STRING), ':', CAST(UNIX_TIMESTAMP(CAST(s.event_time AS STRING)) AS STRING)) AS alert_id,
  'ALERT_OPENED' AS event_type,
  'DRIVER_STALE_SHIFT' AS alert_type,
  'driver_shift' AS entity_type,
  CAST(s.shift_id AS STRING) AS entity_id,
  CAST(s.driver_id AS STRING) AS entity_name,
  s.city_id,
  CONCAT(c.name, ' - ', c.state_code) AS city_name,
  'v1' AS rule_version,
  CAST(TIMESTAMPDIFF(HOUR, TO_TIMESTAMP_LTZ(s.opened_at, 3), s.event_time) AS DOUBLE) AS trigger_metric_value,
  CAST(NULL AS INT) AS avoidable_lost_orders,
  s.event_time,
  CURRENT_TIMESTAMP AS emitted_at,
  CAST(NULL AS STRING) AS close_reason,
  CONCAT('{"shift_id":', CAST(s.shift_id AS STRING), ',"stale_hours_threshold":4}') AS details_json
FROM `raw.pg.ubereats.shifts` AS s
LEFT JOIN `raw.pg.ubereats.driver_assignments` AS da
  ON s.shift_id = da.shift_id
LEFT JOIN `raw.pg.ubereats.cities` FOR SYSTEM_TIME AS OF s.event_time AS c
  ON s.city_id = c.city_id
WHERE s.status = 'open'
  AND da.delivery_id IS NULL
  AND TIMESTAMPDIFF(HOUR, TO_TIMESTAMP_LTZ(s.opened_at, 3), s.event_time) >= 4;
