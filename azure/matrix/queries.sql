-- Consultas da matriz do veredito do cliente-financeiro (azure/docs/MATRIZ_VEREDITO_FINANCEIRO.md).
-- Cada bloco começa com `-- @id <ID>`. Variáveis declaradas por quem executa (task 16: teste local; task 22: sqlcmd no Synapse):
--   @date_key INT (AAAAMMDD, dia de Brasília; D-1), @month INT (AAAAMM), @restaurant_id BIGINT, @driver_id BIGINT.
-- Só leitura sobre `dw` e só agregados: nenhuma consulta devolve linha de customers/drivers.
-- Margem do pedido (RN-29) = comissão + taxa de serviço + (taxa de entrega - repasse do motorista) - custo do meio de
-- pagamento - estornos assumidos (origin_type incident ou driver_unable). Atribuída ao dia e à cidade do PEDIDO.

-- @id P1
WITH m AS (
    SELECT o.city_id, o.date_key,
           COALESCE(rp.commission, 0) + COALESCE(sf.fee, 0) + COALESCE(dv.fee, 0) - COALESCE(dp.payout, 0)
             - p.payment_fee_amount - COALESCE(rf.assumed, 0) AS margin
    FROM dw.fact_payment AS p
    JOIN dw.fact_order AS o ON o.order_id = p.order_id
    LEFT JOIN (SELECT ro.order_id, SUM(x.commission_amount) AS commission
               FROM dw.fact_restaurant_payout AS x
               JOIN dw.fact_restaurant_order AS ro ON ro.restaurant_order_id = x.restaurant_order_id
               GROUP BY ro.order_id) AS rp ON rp.order_id = p.order_id
    LEFT JOIN (SELECT payment_id, SUM(gross_amount) AS fee FROM dw.fact_payment_component
               WHERE component_type = 'service_fee' GROUP BY payment_id) AS sf ON sf.payment_id = p.payment_id
    LEFT JOIN (SELECT payment_id, SUM(gross_amount) AS fee FROM dw.fact_payment_component
               WHERE component_type = 'delivery_fee' GROUP BY payment_id) AS dv ON dv.payment_id = p.payment_id
    LEFT JOIN (SELECT order_id, SUM(payout_amount) AS payout FROM dw.fact_driver_payout GROUP BY order_id) AS dp
           ON dp.order_id = p.order_id
    LEFT JOIN (SELECT payment_id, SUM(total_amount) AS assumed FROM dw.fact_refund
               WHERE origin_type IN ('incident', 'driver_unable') GROUP BY payment_id) AS rf ON rf.payment_id = p.payment_id
)
SELECT 'dia' AS period_kind, city_id, CAST(SUM(margin) AS DECIMAL(18, 2)) AS margin FROM m WHERE date_key = @date_key GROUP BY city_id
UNION ALL
SELECT 'mes', city_id, CAST(SUM(margin) AS DECIMAL(18, 2)) FROM m WHERE date_key / 100 = @month GROUP BY city_id
ORDER BY 1, 2;

-- @id P2
SELECT r.origin_type, COUNT(*) AS refunds, CAST(SUM(r.total_amount) AS DECIMAL(18, 2)) AS total,
       CAST(CASE WHEN r.origin_type IN ('incident', 'driver_unable') THEN SUM(r.total_amount) ELSE 0 END AS DECIMAL(18, 2)) AS assumed
FROM dw.fact_refund AS r
WHERE r.date_key / 100 = @month
GROUP BY r.origin_type
ORDER BY r.origin_type;

-- @id P3
SELECT restaurant_id, CAST(SUM(items_amount) AS DECIMAL(18, 2)) AS items, CAST(SUM(commission_amount) AS DECIMAL(18, 2)) AS commission,
       CAST(SUM(payout_amount) AS DECIMAL(18, 2)) AS payout
FROM dw.v_restaurant_statement
WHERE restaurant_id = @restaurant_id AND date_key / 100 = @month
GROUP BY restaurant_id;

-- @id P4
SELECT driver_id, CAST(SUM(delivery_payout) AS DECIMAL(18, 2)) AS delivery_payout, CAST(SUM(tips) AS DECIMAL(18, 2)) AS tips,
       CAST(SUM(total_amount) AS DECIMAL(18, 2)) AS total
FROM dw.v_driver_statement
WHERE driver_id = @driver_id AND date_key / 100 = @month
GROUP BY driver_id;

-- @id P5
SELECT * FROM (
    SELECT TOP 10 'margem' AS ranking, restaurant_id, CAST(SUM(commission_amount) AS DECIMAL(18, 2)) AS amount
    FROM dw.fact_restaurant_payout GROUP BY restaurant_id ORDER BY SUM(commission_amount) DESC, restaurant_id
) AS a
UNION ALL
SELECT * FROM (
    SELECT TOP 10 'estorno' AS ranking, ro.restaurant_id, CAST(SUM(r.total_amount) AS DECIMAL(18, 2)) AS amount
    FROM dw.fact_refund AS r JOIN dw.fact_restaurant_order AS ro ON ro.restaurant_order_id = r.restaurant_order_id
    GROUP BY ro.restaurant_id ORDER BY SUM(r.total_amount) DESC, ro.restaurant_id
) AS b;

-- @id P6
SELECT COUNT(*) AS violations FROM dw.v_rn33_violations WHERE rule_name IN ('components_not_total', 'refund_exceeds_paid');

-- @id C1
SELECT COUNT(*) AS violations FROM dw.v_rn33_violations;

-- @id C2
SELECT CAST(SUM(total_amount) AS DECIMAL(18, 2)) AS order_items_total FROM dw.fact_order_item WHERE restaurant_order_id = 8001;

-- @id C3
SELECT
    CAST(COALESCE((SELECT SUM(payout_amount) FROM dw.v_restaurant_statement), 0)
       - COALESCE((SELECT SUM(payout_amount) FROM dw.fact_restaurant_payout), 0) AS DECIMAL(18, 2)) AS restaurant_diff,
    CAST(COALESCE((SELECT SUM(total_amount) FROM dw.v_driver_statement), 0)
       - COALESCE((SELECT SUM(payout_amount) FROM dw.fact_driver_payout), 0)
       - COALESCE((SELECT SUM(amount) FROM dw.fact_tip), 0) AS DECIMAL(18, 2)) AS driver_diff;

-- @id C4
SELECT date_key, version, gmv, refunds, tips, net_revenue FROM dw.v_official_period WHERE date_key = @date_key;
