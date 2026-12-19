-- 04_panel_projection.sql — Projeção Upsert em curated.kappa_painel (Perguntas 3 a 8 + data_up_to_ts A8)
-- FINOPS: sempre executar STOP em todos os statements ativos ao fim da sessão.
-- Sem valores monetários; enriquecido com nomes via Temporal Join (restaurants, cities, MongoDB).

-- 1. Projeção de atendimentos (Perguntas 5, 6 e 8: em análise >= 4 min, atraso > 50%, motorista esperando retirada)
INSERT INTO `curated.kappa_painel`
SELECT
  CONCAT('ro:', CAST(ro.restaurant_order_id AS STRING)) AS panel_key,
  'restaurant_order_state' AS entity_type,
  r.city_id,
  CONCAT(c.name, ' - ', c.state_code) AS city_name,
  ro.restaurant_id,
  r.name AS restaurant_name,
  ro.order_id,
  ro.status,
  CAST(NULL AS INT) AS open_orders_count,
  CAST(NULL AS INT) AS free_drivers_count,
  CAST(NULL AS INT) AS waiting_driver_count,
  CASE
    WHEN ro.status = 'in_analysis' THEN CAST(TIMESTAMPDIFF(SECOND, TO_TIMESTAMP_LTZ(ro.created_at, 3), ro.event_time) AS DOUBLE) / 60.0
    WHEN ro.status = 'ready_for_pickup' AND ro.driver_arrived_at IS NOT NULL AND ro.picked_up_at IS NULL
      THEN CAST(TIMESTAMPDIFF(SECOND, TO_TIMESTAMP_LTZ(ro.driver_arrived_at, 3), ro.event_time) AS DOUBLE) / 60.0
    ELSE CAST(NULL AS DOUBLE)
  END AS wait_minutes,
  ARRAY[
    CASE WHEN ro.status = 'in_analysis' AND TIMESTAMPDIFF(MINUTE, TO_TIMESTAMP_LTZ(ro.created_at, 3), ro.event_time) >= 4 THEN 'IN_ANALYSIS_4M' ELSE '' END,
    CASE WHEN ro.status = 'preparing' AND ro.estimated_prep_min IS NOT NULL AND ro.accepted_at IS NOT NULL
              AND TIMESTAMPDIFF(MINUTE, TO_TIMESTAMP_LTZ(ro.accepted_at, 3), ro.event_time) > (ro.estimated_prep_min * 1.5)
         THEN 'PREP_LATE_50PCT' ELSE '' END,
    CASE WHEN ro.driver_arrived_at IS NOT NULL AND ro.picked_up_at IS NULL THEN 'DRIVER_WAITING_PICKUP' ELSE '' END
  ] AS symptom_flags,
  (mp.restaurant_id IS NOT NULL) AS is_within_window,
  CAST(0 AS BIGINT) AS late_events_count,
  ro.event_time,
  ro.event_time AS data_up_to_ts,
  CURRENT_TIMESTAMP AS emitted_at
FROM `raw.pg.ubereats.restaurant_orders` AS ro
LEFT JOIN `raw.pg.ubereats.restaurants` FOR SYSTEM_TIME AS OF ro.event_time AS r
  ON ro.restaurant_id = r.restaurant_id
LEFT JOIN `raw.pg.ubereats.cities` FOR SYSTEM_TIME AS OF ro.event_time AS c
  ON r.city_id = c.city_id
LEFT JOIN `ref.mongo.restaurant_profiles` FOR SYSTEM_TIME AS OF ro.event_time AS mp
  ON ro.restaurant_id = mp.restaurant_id;

-- 2. Projeção de entregas (Perguntas 4 e 7: esperando motorista; risco de estouro de prazo <= 10 min ou vencido)
INSERT INTO `curated.kappa_painel`
SELECT
  CONCAT('delivery:', CAST(d.delivery_id AS STRING)) AS panel_key,
  'delivery_state' AS entity_type,
  o.city_id,
  CONCAT(c.name, ' - ', c.state_code) AS city_name,
  CAST(NULL AS BIGINT) AS restaurant_id,
  CAST(NULL AS STRING) AS restaurant_name,
  d.order_id,
  d.status,
  CAST(NULL AS INT) AS open_orders_count,
  CAST(NULL AS INT) AS free_drivers_count,
  CAST(NULL AS INT) AS waiting_driver_count,
  CASE
    WHEN d.status = 'awaiting_assignment' THEN CAST(TIMESTAMPDIFF(SECOND, TO_TIMESTAMP_LTZ(d.created_at, 3), d.event_time) AS DOUBLE) / 60.0
    ELSE CAST(NULL AS DOUBLE)
  END AS wait_minutes,
  ARRAY[
    CASE WHEN d.status = 'awaiting_assignment' AND TIMESTAMPDIFF(MINUTE, TO_TIMESTAMP_LTZ(d.created_at, 3), d.event_time) >= 3 THEN 'WAITING_DRIVER_3M' ELSE '' END,
    CASE WHEN d.finished_at IS NULL AND d.promised_at IS NOT NULL AND TIMESTAMPDIFF(MINUTE, d.event_time, TO_TIMESTAMP_LTZ(d.promised_at, 3)) <= 10 THEN 'SLA_RISK_10M' ELSE '' END,
    CASE WHEN d.finished_at IS NULL AND d.promised_at IS NOT NULL AND d.event_time > TO_TIMESTAMP_LTZ(d.promised_at, 3) THEN 'SLA_BREACHED' ELSE '' END
  ] AS symptom_flags,
  CAST(NULL AS BOOLEAN) AS is_within_window,
  CAST(0 AS BIGINT) AS late_events_count,
  d.event_time,
  d.event_time AS data_up_to_ts,
  CURRENT_TIMESTAMP AS emitted_at
FROM `raw.pg.ubereats.deliveries` AS d
INNER JOIN `raw.pg.ubereats.orders` AS o
  ON d.order_id = o.order_id
LEFT JOIN `raw.pg.ubereats.cities` FOR SYSTEM_TIME AS OF d.event_time AS c
  ON o.city_id = c.city_id;
