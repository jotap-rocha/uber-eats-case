-- Consultas da referência congelada do Lakehouse (azure-lakehouse, Task 05).
-- Somente leitura (SELECT) sobre o schema `ubereats` do Postgres.
-- Executadas em uma ÚNICA transação `REPEATABLE READ, READ ONLY` pelo exportador
-- (`azure/lakehouse/src/reference_export.py`).
--
-- Convenções:
--   - Cada bloco começa com `-- @id <NOME>`.
--   - Parâmetro `:cutoff_ts` (timestamp sem fuso, hora de Brasília) vale sobre o
--     instante terminal de negócio do atendimento (transição terminal ou
--     `deliveries.finished_at` em entrega entregue/falhada), NUNCA sobre CDC.
--   - Atendimentos em andamento no `cutoff_ts` ficam fora.
--   - Nenhuma consulta retorna `customer_id`, `driver_id`, endereço ou dado cru de pessoa.

-- @id G1_ATENDIMENTOS
WITH motivo_causa(motivo, causa, responsavel, controlavel) AS (
    VALUES
        ('out_of_stock',        'falta_de_estoque',                   'restaurante', true),
        ('restaurant_late',     'atraso_do_restaurante',              'restaurante', true),
        ('restaurant_declined', 'recusa_ou_problema_do_restaurante',  'restaurante', true),
        ('restaurant_issue',    'recusa_ou_problema_do_restaurante',  'restaurante', true),
        ('analysis_timeout',    'restaurante_nao_respondeu',          'restaurante', true),
        ('driver_unable',       'falha_na_entrega',                   'plataforma',  true),
        ('customer_request',    'desistencia',                        'cliente',     false),
        ('customer_absent',     'cliente_ausente',                    'cliente',     false)
),
term_trans AS (
    SELECT
        restaurant_order_id,
        MAX(occurred_at) FILTER (WHERE to_status IN ('rejected', 'cancelled')) AS terminal_ro_at
    FROM restaurant_order_status_transitions
    GROUP BY restaurant_order_id
),
ro_base AS (
    SELECT
        ro.restaurant_order_id,
        ro.order_id,
        ro.restaurant_id,
        o.city_id,
        ro.status,
        d.status AS delivery_status,
        CASE
            WHEN ro.status IN ('rejected', 'cancelled') THEN true
            WHEN ro.status = 'picked_up' AND d.status = 'undelivered' THEN true
            ELSE false
        END AS is_lost,
        CASE
            WHEN ro.status IN ('rejected', 'cancelled') THEN ro.end_reason
            WHEN ro.status = 'picked_up' AND d.status = 'undelivered' THEN d.failure_reason
            ELSE NULL
        END AS raw_reason,
        CASE
            WHEN ro.status IN ('rejected', 'cancelled') THEN tt.terminal_ro_at
            WHEN ro.status = 'picked_up' AND d.status IN ('delivered', 'undelivered') THEN d.finished_at
            ELSE NULL
        END AS terminal_at
    FROM restaurant_orders AS ro
    JOIN orders AS o ON o.order_id = ro.order_id
    LEFT JOIN deliveries AS d ON d.order_id = ro.order_id
    LEFT JOIN term_trans AS tt ON tt.restaurant_order_id = ro.restaurant_order_id
),
ro_resolved AS (
    SELECT
        b.restaurant_order_id,
        b.order_id,
        b.restaurant_id,
        b.city_id,
        b.status,
        b.delivery_status,
        b.is_lost,
        b.raw_reason,
        CASE
            WHEN b.raw_reason = 'other_restaurant_dropped' THEN other_b.raw_reason
            ELSE b.raw_reason
        END AS effective_reason,
        b.terminal_at
    FROM ro_base AS b
    LEFT JOIN ro_base AS other_b
        ON other_b.order_id = b.order_id
       AND other_b.restaurant_order_id <> b.restaurant_order_id
       AND b.raw_reason = 'other_restaurant_dropped'
    WHERE b.terminal_at IS NOT NULL
      AND b.terminal_at <= CAST(:cutoff_ts AS timestamp)
),
items_agg AS (
    SELECT
        restaurant_order_id,
        CAST(SUM(total_amount) AS numeric(12, 2)) AS valor_itens,
        SUM(quantity)::bigint AS qtd_itens
    FROM order_items
    GROUP BY restaurant_order_id
)
SELECT
    r.restaurant_order_id,
    r.order_id,
    r.restaurant_id,
    r.city_id,
    r.status,
    r.delivery_status,
    r.is_lost,
    r.raw_reason,
    r.effective_reason,
    mc.causa,
    mc.responsavel,
    mc.controlavel,
    to_char(r.terminal_at, 'YYYY-MM-DD HH24:MI:SS') AS terminal_at,
    to_char(r.terminal_at, 'YYYY-MM') AS ano_mes,
    COALESCE(ia.valor_itens, CAST(0.00 AS numeric(12, 2))) AS valor_itens,
    COALESCE(ia.qtd_itens, 0) AS qtd_itens
FROM ro_resolved AS r
LEFT JOIN motivo_causa AS mc ON mc.motivo = r.effective_reason
LEFT JOIN items_agg AS ia ON ia.restaurant_order_id = r.restaurant_order_id
ORDER BY r.restaurant_order_id;

-- @id A2_RECEITA_MES_CIDADE_CAUSA
WITH motivo_causa(motivo, causa, responsavel, controlavel) AS (
    VALUES
        ('out_of_stock',        'falta_de_estoque',                   'restaurante', true),
        ('restaurant_late',     'atraso_do_restaurante',              'restaurante', true),
        ('restaurant_declined', 'recusa_ou_problema_do_restaurante',  'restaurante', true),
        ('restaurant_issue',    'recusa_ou_problema_do_restaurante',  'restaurante', true),
        ('analysis_timeout',    'restaurante_nao_respondeu',          'restaurante', true),
        ('driver_unable',       'falha_na_entrega',                   'plataforma',  true),
        ('customer_request',    'desistencia',                        'cliente',     false),
        ('customer_absent',     'cliente_ausente',                    'cliente',     false)
),
term_trans AS (
    SELECT
        restaurant_order_id,
        MAX(occurred_at) FILTER (WHERE to_status IN ('rejected', 'cancelled')) AS terminal_ro_at
    FROM restaurant_order_status_transitions
    GROUP BY restaurant_order_id
),
ro_base AS (
    SELECT
        ro.restaurant_order_id,
        ro.order_id,
        o.city_id,
        CASE
            WHEN ro.status IN ('rejected', 'cancelled') THEN true
            WHEN ro.status = 'picked_up' AND d.status = 'undelivered' THEN true
            ELSE false
        END AS is_lost,
        CASE
            WHEN ro.status IN ('rejected', 'cancelled') THEN ro.end_reason
            WHEN ro.status = 'picked_up' AND d.status = 'undelivered' THEN d.failure_reason
            ELSE NULL
        END AS raw_reason,
        CASE
            WHEN ro.status IN ('rejected', 'cancelled') THEN tt.terminal_ro_at
            WHEN ro.status = 'picked_up' AND d.status IN ('delivered', 'undelivered') THEN d.finished_at
            ELSE NULL
        END AS terminal_at
    FROM restaurant_orders AS ro
    JOIN orders AS o ON o.order_id = ro.order_id
    LEFT JOIN deliveries AS d ON d.order_id = ro.order_id
    LEFT JOIN term_trans AS tt ON tt.restaurant_order_id = ro.restaurant_order_id
),
g1 AS (
    SELECT
        b.restaurant_order_id,
        b.city_id,
        b.is_lost,
        to_char(b.terminal_at, 'YYYY-MM') AS ano_mes,
        mc.causa,
        COALESCE(ia.valor_itens, CAST(0.00 AS numeric(12, 2))) AS valor_itens
    FROM ro_base AS b
    LEFT JOIN ro_base AS other_b
        ON other_b.order_id = b.order_id
       AND other_b.restaurant_order_id <> b.restaurant_order_id
       AND b.raw_reason = 'other_restaurant_dropped'
    LEFT JOIN motivo_causa AS mc
        ON mc.motivo = CASE
            WHEN b.raw_reason = 'other_restaurant_dropped' THEN other_b.raw_reason
            ELSE b.raw_reason
        END
    LEFT JOIN (
        SELECT restaurant_order_id, CAST(SUM(total_amount) AS numeric(12, 2)) AS valor_itens
        FROM order_items
        GROUP BY restaurant_order_id
    ) AS ia ON ia.restaurant_order_id = b.restaurant_order_id
    WHERE b.terminal_at IS NOT NULL
      AND b.terminal_at <= CAST(:cutoff_ts AS timestamp)
)
SELECT
    ano_mes,
    city_id,
    causa,
    COUNT(*)::bigint AS qtd_atendimentos,
    COUNT(*) FILTER (WHERE is_lost)::bigint AS qtd_perdidos,
    CAST(SUM(valor_itens) AS numeric(18, 2)) AS receita_pedida,
    CAST(COALESCE(SUM(valor_itens) FILTER (WHERE is_lost), 0.00) AS numeric(18, 2)) AS receita_perdida
FROM g1
GROUP BY ano_mes, city_id, causa
ORDER BY ano_mes, city_id, causa NULLS FIRST;

-- @id A4_PERDA_CONTROLAVEL_MES
WITH motivo_causa(motivo, causa, responsavel, controlavel) AS (
    VALUES
        ('out_of_stock',        'falta_de_estoque',                   'restaurante', true),
        ('restaurant_late',     'atraso_do_restaurante',              'restaurante', true),
        ('restaurant_declined', 'recusa_ou_problema_do_restaurante',  'restaurante', true),
        ('restaurant_issue',    'recusa_ou_problema_do_restaurante',  'restaurante', true),
        ('analysis_timeout',    'restaurante_nao_respondeu',          'restaurante', true),
        ('driver_unable',       'falha_na_entrega',                   'plataforma',  true),
        ('customer_request',    'desistencia',                        'cliente',     false),
        ('customer_absent',     'cliente_ausente',                    'cliente',     false)
),
term_trans AS (
    SELECT
        restaurant_order_id,
        MAX(occurred_at) FILTER (WHERE to_status IN ('rejected', 'cancelled')) AS terminal_ro_at
    FROM restaurant_order_status_transitions
    GROUP BY restaurant_order_id
),
ro_base AS (
    SELECT
        ro.restaurant_order_id,
        ro.order_id,
        CASE
            WHEN ro.status IN ('rejected', 'cancelled') THEN true
            WHEN ro.status = 'picked_up' AND d.status = 'undelivered' THEN true
            ELSE false
        END AS is_lost,
        CASE
            WHEN ro.status IN ('rejected', 'cancelled') THEN ro.end_reason
            WHEN ro.status = 'picked_up' AND d.status = 'undelivered' THEN d.failure_reason
            ELSE NULL
        END AS raw_reason,
        CASE
            WHEN ro.status IN ('rejected', 'cancelled') THEN tt.terminal_ro_at
            WHEN ro.status = 'picked_up' AND d.status IN ('delivered', 'undelivered') THEN d.finished_at
            ELSE NULL
        END AS terminal_at
    FROM restaurant_orders AS ro
    LEFT JOIN deliveries AS d ON d.order_id = ro.order_id
    LEFT JOIN term_trans AS tt ON tt.restaurant_order_id = ro.restaurant_order_id
),
lost AS (
    SELECT
        to_char(b.terminal_at, 'YYYY-MM') AS ano_mes,
        mc.controlavel,
        COALESCE(ia.valor_itens, CAST(0.00 AS numeric(12, 2))) AS valor_itens
    FROM ro_base AS b
    LEFT JOIN ro_base AS other_b
        ON other_b.order_id = b.order_id
       AND other_b.restaurant_order_id <> b.restaurant_order_id
       AND b.raw_reason = 'other_restaurant_dropped'
    LEFT JOIN motivo_causa AS mc
        ON mc.motivo = CASE
            WHEN b.raw_reason = 'other_restaurant_dropped' THEN other_b.raw_reason
            ELSE b.raw_reason
        END
    LEFT JOIN (
        SELECT restaurant_order_id, CAST(SUM(total_amount) AS numeric(12, 2)) AS valor_itens
        FROM order_items
        GROUP BY restaurant_order_id
    ) AS ia ON ia.restaurant_order_id = b.restaurant_order_id
    WHERE b.is_lost
      AND b.terminal_at IS NOT NULL
      AND b.terminal_at <= CAST(:cutoff_ts AS timestamp)
)
SELECT
    ano_mes,
    CAST(COALESCE(SUM(valor_itens) FILTER (WHERE controlavel IS TRUE), 0.00) AS numeric(18, 2)) AS perda_controlavel,
    CAST(COALESCE(SUM(valor_itens) FILTER (WHERE controlavel IS FALSE), 0.00) AS numeric(18, 2)) AS perda_cliente,
    CAST(COALESCE(SUM(valor_itens), 0.00) AS numeric(18, 2)) AS perda_total,
    CAST(
        COALESCE(SUM(valor_itens), 0.00)
        - COALESCE(SUM(valor_itens) FILTER (WHERE controlavel IS TRUE), 0.00)
        - COALESCE(SUM(valor_itens) FILTER (WHERE controlavel IS FALSE), 0.00)
        AS numeric(18, 2)
    ) AS diferenca
FROM lost
GROUP BY ano_mes
ORDER BY ano_mes;

-- @id G2_RESTAURANTES_MES
WITH motivo_causa(motivo, causa, responsavel, controlavel) AS (
    VALUES
        ('out_of_stock',        'falta_de_estoque',                   'restaurante', true),
        ('restaurant_late',     'atraso_do_restaurante',              'restaurante', true),
        ('restaurant_declined', 'recusa_ou_problema_do_restaurante',  'restaurante', true),
        ('restaurant_issue',    'recusa_ou_problema_do_restaurante',  'restaurante', true),
        ('analysis_timeout',    'restaurante_nao_respondeu',          'restaurante', true),
        ('driver_unable',       'falha_na_entrega',                   'plataforma',  true),
        ('customer_request',    'desistencia',                        'cliente',     false),
        ('customer_absent',     'cliente_ausente',                    'cliente',     false)
),
term_trans AS (
    SELECT
        restaurant_order_id,
        MAX(occurred_at) FILTER (WHERE to_status IN ('rejected', 'cancelled')) AS terminal_ro_at
    FROM restaurant_order_status_transitions
    GROUP BY restaurant_order_id
),
ro_base AS (
    SELECT
        ro.restaurant_order_id,
        ro.order_id,
        ro.restaurant_id,
        CASE
            WHEN ro.status IN ('rejected', 'cancelled') THEN true
            WHEN ro.status = 'picked_up' AND d.status = 'undelivered' THEN true
            ELSE false
        END AS is_lost,
        CASE
            WHEN ro.status IN ('rejected', 'cancelled') THEN ro.end_reason
            WHEN ro.status = 'picked_up' AND d.status = 'undelivered' THEN d.failure_reason
            ELSE NULL
        END AS raw_reason,
        CASE
            WHEN ro.status IN ('rejected', 'cancelled') THEN tt.terminal_ro_at
            WHEN ro.status = 'picked_up' AND d.status IN ('delivered', 'undelivered') THEN d.finished_at
            ELSE NULL
        END AS terminal_at
    FROM restaurant_orders AS ro
    LEFT JOIN deliveries AS d ON d.order_id = ro.order_id
    LEFT JOIN term_trans AS tt ON tt.restaurant_order_id = ro.restaurant_order_id
),
g1 AS (
    SELECT
        b.restaurant_id,
        to_char(b.terminal_at, 'YYYY-MM') AS ano_mes,
        b.is_lost,
        mc.responsavel,
        COALESCE(ia.valor_itens, CAST(0.00 AS numeric(12, 2))) AS valor_itens
    FROM ro_base AS b
    LEFT JOIN ro_base AS other_b
        ON other_b.order_id = b.order_id
       AND other_b.restaurant_order_id <> b.restaurant_order_id
       AND b.raw_reason = 'other_restaurant_dropped'
    LEFT JOIN motivo_causa AS mc
        ON mc.motivo = CASE
            WHEN b.raw_reason = 'other_restaurant_dropped' THEN other_b.raw_reason
            ELSE b.raw_reason
        END
    LEFT JOIN (
        SELECT restaurant_order_id, CAST(SUM(total_amount) AS numeric(12, 2)) AS valor_itens
        FROM order_items
        GROUP BY restaurant_order_id
    ) AS ia ON ia.restaurant_order_id = b.restaurant_order_id
    WHERE b.terminal_at IS NOT NULL
      AND b.terminal_at <= CAST(:cutoff_ts AS timestamp)
)
SELECT
    restaurant_id,
    ano_mes,
    COUNT(*)::bigint AS qtd_atendimentos,
    COUNT(*) FILTER (WHERE is_lost)::bigint AS qtd_perdidos_total,
    COUNT(*) FILTER (WHERE is_lost AND responsavel = 'restaurante')::bigint AS qtd_perdidos_restaurante,
    CAST(SUM(valor_itens) AS numeric(18, 2)) AS receita_pedida,
    CAST(COALESCE(SUM(valor_itens) FILTER (WHERE is_lost), 0.00) AS numeric(18, 2)) AS receita_perdida_total,
    CAST(
        COALESCE(SUM(valor_itens) FILTER (WHERE is_lost AND responsavel = 'restaurante'), 0.00)
        AS numeric(18, 2)
    ) AS receita_perdida_restaurante
FROM g1
GROUP BY restaurant_id, ano_mes
ORDER BY restaurant_id, ano_mes;

-- @id G3_RUPTURAS
WITH oos_events AS (
    SELECT
        ro.restaurant_order_id,
        ro.restaurant_id,
        MAX(t.occurred_at) AS rejected_at
    FROM restaurant_orders AS ro
    JOIN restaurant_order_status_transitions AS t
        ON t.restaurant_order_id = ro.restaurant_order_id
       AND t.to_status = 'rejected'
    WHERE ro.status = 'rejected'
      AND ro.end_reason = 'out_of_stock'
    GROUP BY ro.restaurant_order_id, ro.restaurant_id
    HAVING MAX(t.occurred_at) <= CAST(:cutoff_ts AS timestamp)
),
oos_needed AS (
    SELECT
        e.restaurant_order_id,
        e.restaurant_id,
        e.rejected_at,
        pr.stock_item_id,
        CAST(SUM(pr.quantity * oi.quantity) AS numeric(14, 3)) AS necessario
    FROM oos_events AS e
    JOIN order_items AS oi ON oi.restaurant_order_id = e.restaurant_order_id
    JOIN product_recipes AS pr ON pr.product_id = oi.product_id
    GROUP BY e.restaurant_order_id, e.restaurant_id, e.rejected_at, pr.stock_item_id
),
oos_items AS (
    SELECT DISTINCT stock_item_id FROM oos_needed
),
stock_timeline AS (
    SELECT
        n.stock_item_id,
        n.rejected_at AS event_ts,
        0 AS saldo_kind,
        1 AS restock_kind,
        CAST(0.000 AS numeric(14, 3)) AS delta,
        CAST(NULL AS timestamp) AS restock_ts,
        n.restaurant_order_id,
        n.restaurant_id,
        n.necessario
    FROM oos_needed AS n
    UNION ALL
    SELECT
        sm.stock_item_id,
        sm.occurred_at AS event_ts,
        1 AS saldo_kind,
        0 AS restock_kind,
        CASE WHEN sm.movement_type = 'restock' THEN sm.quantity ELSE -sm.quantity END AS delta,
        CASE WHEN sm.movement_type = 'restock' THEN sm.occurred_at ELSE NULL END AS restock_ts,
        CAST(NULL AS bigint) AS restaurant_order_id,
        CAST(NULL AS bigint) AS restaurant_id,
        CAST(NULL AS numeric(14, 3)) AS necessario
    FROM stock_movements AS sm
    JOIN oos_items AS oi ON oi.stock_item_id = sm.stock_item_id
    WHERE sm.occurred_at <= CAST(:cutoff_ts AS timestamp)
),
stock_swept AS (
    SELECT
        restaurant_order_id,
        restaurant_id,
        stock_item_id,
        event_ts AS rejected_at,
        necessario,
        COALESCE(
            SUM(delta) OVER (
                PARTITION BY stock_item_id
                ORDER BY event_ts ASC, saldo_kind ASC
                ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
            ),
            CAST(0.000 AS numeric(14, 3))
        ) AS saldo_fisico,
        MIN(restock_ts) OVER (
            PARTITION BY stock_item_id
            ORDER BY event_ts ASC, restock_kind ASC
            ROWS BETWEEN 1 FOLLOWING AND UNBOUNDED FOLLOWING
        ) AS next_restock_at
    FROM stock_timeline
),
accepted_windows AS (
    SELECT
        ro.restaurant_order_id,
        ro.accepted_at,
        MIN(t.occurred_at) FILTER (
            WHERE t.to_status IN ('preparing', 'cancelled', 'rejected')
        ) AS left_accepted_at
    FROM restaurant_orders AS ro
    LEFT JOIN restaurant_order_status_transitions AS t
        ON t.restaurant_order_id = ro.restaurant_order_id
    WHERE ro.accepted_at IS NOT NULL
      AND ro.accepted_at <= CAST(:cutoff_ts AS timestamp)
      AND ro.restaurant_id IN (SELECT DISTINCT restaurant_id FROM oos_events)
    GROUP BY ro.restaurant_order_id, ro.accepted_at
),
accepted_item_demand AS (
    SELECT
        aw.accepted_at,
        aw.left_accepted_at,
        pr.stock_item_id,
        CAST(SUM(pr.quantity * oi.quantity) AS numeric(14, 3)) AS qty_committed
    FROM accepted_windows AS aw
    JOIN order_items AS oi ON oi.restaurant_order_id = aw.restaurant_order_id
    JOIN product_recipes AS pr ON pr.product_id = oi.product_id
    JOIN oos_items AS oosi ON oosi.stock_item_id = pr.stock_item_id
    GROUP BY aw.restaurant_order_id, aw.accepted_at, aw.left_accepted_at, pr.stock_item_id
),
commit_timeline AS (
    SELECT
        n.stock_item_id,
        n.rejected_at AS event_ts,
        0 AS kind,
        CAST(0.000 AS numeric(14, 3)) AS delta,
        n.restaurant_order_id
    FROM oos_needed AS n
    UNION ALL
    SELECT
        aid.stock_item_id,
        aid.accepted_at AS event_ts,
        1 AS kind,
        aid.qty_committed AS delta,
        CAST(NULL AS bigint) AS restaurant_order_id
    FROM accepted_item_demand AS aid
    UNION ALL
    SELECT
        aid.stock_item_id,
        aid.left_accepted_at AS event_ts,
        2 AS kind,
        -aid.qty_committed AS delta,
        CAST(NULL AS bigint) AS restaurant_order_id
    FROM accepted_item_demand AS aid
    WHERE aid.left_accepted_at IS NOT NULL
),
commit_swept AS (
    SELECT
        restaurant_order_id,
        stock_item_id,
        COALESCE(
            SUM(delta) OVER (
                PARTITION BY stock_item_id
                ORDER BY event_ts ASC, kind ASC
                ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
            ),
            CAST(0.000 AS numeric(14, 3))
        ) AS comprometido
    FROM commit_timeline
),
evaluated AS (
    SELECT
        ss.restaurant_order_id,
        ss.restaurant_id,
        ss.stock_item_id,
        ss.rejected_at,
        ss.necessario,
        CAST(ss.saldo_fisico AS numeric(14, 3)) AS saldo_fisico,
        CAST(COALESCE(cs.comprometido, 0.000) AS numeric(14, 3)) AS comprometido,
        ss.next_restock_at
    FROM stock_swept AS ss
    LEFT JOIN commit_swept AS cs
        ON cs.restaurant_order_id = ss.restaurant_order_id
       AND cs.stock_item_id = ss.stock_item_id
    WHERE ss.restaurant_order_id IS NOT NULL
)
SELECT
    restaurant_order_id,
    restaurant_id,
    stock_item_id,
    to_char(rejected_at, 'YYYY-MM-DD HH24:MI:SS') AS rejected_at,
    saldo_fisico,
    comprometido,
    CAST(saldo_fisico - comprometido AS numeric(14, 3)) AS saldo_disponivel,
    necessario,
    CASE
        WHEN next_restock_at IS NULL THEN NULL
        ELSE CAST(ROUND(EXTRACT(EPOCH FROM (next_restock_at - rejected_at)) / 60.0, 2) AS numeric(12, 2))
    END AS minutos_ate_reposicao
FROM evaluated
WHERE (saldo_fisico - comprometido) < necessario
ORDER BY restaurant_order_id, stock_item_id;

-- @id A8_STATUS_INTERVALOS_RESUMO
SELECT
    COUNT(*)::bigint AS qtd_transicoes,
    COUNT(DISTINCT restaurant_order_id)::bigint AS qtd_atendimentos_com_transicao,
    to_char(MIN(occurred_at), 'YYYY-MM-DD HH24:MI:SS') AS min_occurred_at,
    to_char(MAX(occurred_at), 'YYYY-MM-DD HH24:MI:SS') AS max_occurred_at
FROM restaurant_order_status_transitions
WHERE occurred_at <= CAST(:cutoff_ts AS timestamp);

-- @id CONTAGENS_RESUMO
WITH motivo_causa(motivo, causa, responsavel, controlavel) AS (
    VALUES
        ('out_of_stock',        'falta_de_estoque',                   'restaurante', true),
        ('restaurant_late',     'atraso_do_restaurante',              'restaurante', true),
        ('restaurant_declined', 'recusa_ou_problema_do_restaurante',  'restaurante', true),
        ('restaurant_issue',    'recusa_ou_problema_do_restaurante',  'restaurante', true),
        ('analysis_timeout',    'restaurante_nao_respondeu',          'restaurante', true),
        ('driver_unable',       'falha_na_entrega',                   'plataforma',  true),
        ('customer_request',    'desistencia',                        'cliente',     false),
        ('customer_absent',     'cliente_ausente',                    'cliente',     false)
),
term_trans AS (
    SELECT
        restaurant_order_id,
        MAX(occurred_at) FILTER (WHERE to_status IN ('rejected', 'cancelled')) AS terminal_ro_at
    FROM restaurant_order_status_transitions
    GROUP BY restaurant_order_id
),
ro_base AS (
    SELECT
        ro.restaurant_order_id,
        ro.order_id,
        ro.status,
        d.status AS delivery_status,
        CASE
            WHEN ro.status IN ('rejected', 'cancelled') THEN true
            WHEN ro.status = 'picked_up' AND d.status = 'undelivered' THEN true
            ELSE false
        END AS is_lost,
        CASE
            WHEN ro.status IN ('rejected', 'cancelled') THEN ro.end_reason
            WHEN ro.status = 'picked_up' AND d.status = 'undelivered' THEN d.failure_reason
            ELSE NULL
        END AS raw_reason,
        CASE
            WHEN ro.status IN ('rejected', 'cancelled') THEN tt.terminal_ro_at
            WHEN ro.status = 'picked_up' AND d.status IN ('delivered', 'undelivered') THEN d.finished_at
            ELSE NULL
        END AS terminal_at
    FROM restaurant_orders AS ro
    LEFT JOIN deliveries AS d ON d.order_id = ro.order_id
    LEFT JOIN term_trans AS tt ON tt.restaurant_order_id = ro.restaurant_order_id
),
items_agg AS (
    SELECT restaurant_order_id, CAST(SUM(total_amount) AS numeric(12, 2)) AS valor_itens
    FROM order_items
    GROUP BY restaurant_order_id
),
joined AS (
    SELECT
        b.restaurant_order_id,
        b.status,
        b.delivery_status,
        b.is_lost,
        b.raw_reason,
        b.terminal_at,
        (b.terminal_at IS NOT NULL AND b.terminal_at <= CAST(:cutoff_ts AS timestamp)) AS in_cutoff,
        mc.controlavel,
        COALESCE(ia.valor_itens, CAST(0.00 AS numeric(12, 2))) AS valor_itens
    FROM ro_base AS b
    LEFT JOIN ro_base AS other_b
        ON other_b.order_id = b.order_id
       AND other_b.restaurant_order_id <> b.restaurant_order_id
       AND b.raw_reason = 'other_restaurant_dropped'
    LEFT JOIN motivo_causa AS mc
        ON mc.motivo = CASE
            WHEN b.raw_reason = 'other_restaurant_dropped' THEN other_b.raw_reason
            ELSE b.raw_reason
        END
    LEFT JOIN items_agg AS ia ON ia.restaurant_order_id = b.restaurant_order_id
)
SELECT
    COUNT(*)::bigint AS total_atendimentos,
    COUNT(*) FILTER (WHERE in_cutoff)::bigint AS encerrados_ate_corte,
    COUNT(*) FILTER (WHERE NOT in_cutoff)::bigint AS excluidos_em_andamento_ou_pos_corte,
    COUNT(*) FILTER (WHERE in_cutoff AND NOT is_lost)::bigint AS concretizados,
    COUNT(*) FILTER (WHERE in_cutoff AND is_lost)::bigint AS perdidos,
    COUNT(*) FILTER (WHERE in_cutoff AND raw_reason = 'other_restaurant_dropped')::bigint AS perdidos_cascata,
    COUNT(*) FILTER (WHERE in_cutoff AND status = 'picked_up' AND delivery_status = 'undelivered')::bigint AS perdidos_entrega_falhada,
    COUNT(*) FILTER (WHERE in_cutoff AND raw_reason = 'out_of_stock')::bigint AS rupturas_out_of_stock,
    CAST(COALESCE(SUM(valor_itens) FILTER (WHERE in_cutoff), 0.00) AS numeric(18, 2)) AS receita_pedida_total,
    CAST(COALESCE(SUM(valor_itens) FILTER (WHERE in_cutoff AND is_lost), 0.00) AS numeric(18, 2)) AS receita_perdida_total,
    CAST(COALESCE(SUM(valor_itens) FILTER (WHERE in_cutoff AND is_lost AND controlavel IS TRUE), 0.00) AS numeric(18, 2)) AS perda_controlavel_total,
    CAST(COALESCE(SUM(valor_itens) FILTER (WHERE in_cutoff AND is_lost AND controlavel IS FALSE), 0.00) AS numeric(18, 2)) AS perda_cliente_total
FROM joined;
