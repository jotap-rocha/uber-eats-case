-- Consultas de referência somente leitura no Postgres local (schema ubereats)
-- Uso: conferir A1–A7, A10 e C3 na Etapa B (task 12). NUNCA alimenta o Kappa.
-- Sempre executar dentro de: BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;

SET search_path TO ubereats;

-- REF-P3: Pedidos abertos e motoristas livres por cidade num instante de corte (:cutoff_ts)
SELECT
  c.city_id,
  c.name || ' - ' || c.state_code AS city_name,
  COUNT(DISTINCT o.order_id) FILTER (
    WHERE o.placed_at <= :cutoff_ts
      AND o.status NOT IN ('delivered', 'completed', 'undelivered', 'cancelled')
  ) AS open_orders_count,
  (
    SELECT COUNT(DISTINCT s.driver_id)
    FROM shifts AS s
    WHERE s.city_id = c.city_id
      AND s.opened_at <= :cutoff_ts
      AND (s.closed_at IS NULL OR s.closed_at > :cutoff_ts)
      AND NOT EXISTS (
        SELECT 1
        FROM driver_assignments AS da
        WHERE da.driver_id = s.driver_id
          AND da.assigned_at <= :cutoff_ts
          AND (da.released_at IS NULL OR da.released_at > :cutoff_ts)
      )
  ) AS free_drivers_count
FROM cities AS c
LEFT JOIN orders AS o ON o.city_id = c.city_id
GROUP BY c.city_id, c.name, c.state_code
ORDER BY c.city_id;

-- REF-A1: Rejeições por analysis_timeout por restaurante na janela da rodada (:start_ts .. :end_ts)
SELECT
  ro.restaurant_id,
  r.name AS restaurant_name,
  COUNT(*) AS timeout_rejections
FROM restaurant_order_status_transitions AS t
JOIN restaurant_orders AS ro ON ro.restaurant_order_id = t.restaurant_order_id
JOIN restaurants AS r ON r.restaurant_id = ro.restaurant_id
WHERE t.occurred_at BETWEEN :start_ts AND :end_ts
  AND t.to_status = 'rejected'
  AND t.reason = 'analysis_timeout'
GROUP BY ro.restaurant_id, r.name
ORDER BY timeout_rejections DESC, ro.restaurant_id;

-- REF-A2 / REF-P4: Entregas aguardando motorista há > 3 min num instante (:cutoff_ts)
SELECT
  o.city_id,
  c.name || ' - ' || c.state_code AS city_name,
  COUNT(DISTINCT d.delivery_id) AS waiting_gt_3m
FROM deliveries AS d
JOIN orders AS o ON o.order_id = d.order_id
JOIN cities AS c ON c.city_id = o.city_id
WHERE d.status = 'awaiting_assignment'
  AND d.created_at <= :cutoff_ts - INTERVAL '3 minutes'
GROUP BY o.city_id, c.name, c.state_code
ORDER BY o.city_id;

-- REF-C3a: Atrasos de preparo (> estimated_prep_min * 1.5) por restaurante na janela (:start_ts .. :end_ts)
SELECT
  ro.restaurant_id,
  r.name AS restaurant_name,
  COUNT(DISTINCT ro.restaurant_order_id) AS late_prep_count
FROM restaurant_orders AS ro
JOIN restaurants AS r ON r.restaurant_id = ro.restaurant_id
WHERE ro.status = 'preparing'
  AND ro.accepted_at IS NOT NULL
  AND ro.estimated_prep_min IS NOT NULL
  AND ro.updated_at BETWEEN :start_ts AND :end_ts
  AND EXTRACT(EPOCH FROM (ro.updated_at - ro.accepted_at)) / 60.0 > (ro.estimated_prep_min * 1.5)
GROUP BY ro.restaurant_id, r.name
ORDER BY late_prep_count DESC, ro.restaurant_id;

-- REF-C3b: Turnos abertos há >= 4 horas sem atribuição num instante (:cutoff_ts)
SELECT
  s.shift_id,
  s.city_id,
  c.name || ' - ' || c.state_code AS city_name,
  EXTRACT(EPOCH FROM (:cutoff_ts - s.opened_at)) / 3600.0 AS open_hours
FROM shifts AS s
JOIN cities AS c ON c.city_id = s.city_id
WHERE s.status = 'open'
  AND s.opened_at <= :cutoff_ts - INTERVAL '4 hours'
  AND NOT EXISTS (
    SELECT 1 FROM driver_assignments AS da WHERE da.shift_id = s.shift_id
  )
ORDER BY s.shift_id;
