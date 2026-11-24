-- 012_dw_views.sql
-- Pergunta que responde: "o dinheiro do dw fecha? (RN-33), os extratos conferem e o período fechado é reproduzível?"
--   dw.v_rn33_violations     = invariantes da RN-33 violadas, uma linha por (pagamento, rule_name). Vazio = tudo certo.
--   dw.v_restaurant_statement / dw.v_driver_statement = extratos por dia de Brasília (soma dos repasses; o motorista
--                              soma o repasse de entrega e as gorjetas, que ficam fora do pagamento, RN-22).
--   dw.period_close + dw.sp_close_period + dw.v_official_period = fechamento por versão (ADR 018).
-- O resultado financeiro NÃO depende da ordem dos cancelamentos porque o dw é reconstruído do ledger por chave (estado final
-- por PK), não por ordem de chegada. Premissa: o refund_component aponta para o componente do pagamento de mesmo número
-- (`component_number`, na mesma payment_id): a conferir com o dado real na primeira carga.
-- A confirmar no teste do Synapse (D19): FULL OUTER JOIN, subconsultas escalares correlacionadas, COALESCE em SUM.
-- Idempotente: recria views e procedures; nunca toca nos dados.

IF OBJECT_ID('dw.v_rn33_violations', 'V') IS NOT NULL DROP VIEW dw.v_rn33_violations;
GO
CREATE VIEW dw.v_rn33_violations
AS
-- (1) soma dos reembolsos nunca excede o valor pago
SELECT p.payment_id, 'refund_exceeds_paid' AS rule_name
FROM dw.fact_payment AS p
WHERE COALESCE((SELECT SUM(r.total_amount) FROM dw.fact_refund AS r WHERE r.payment_id = p.payment_id), 0) > p.total_amount
UNION ALL
-- (2) cancelamento de TODOS os atendimentos reembolsa exatamente o pagamento original
SELECT p.payment_id, 'full_cancel_not_exact'
FROM dw.fact_payment AS p
WHERE EXISTS (SELECT 1 FROM dw.fact_restaurant_order AS ro WHERE ro.order_id = p.order_id)
  AND NOT EXISTS (SELECT 1 FROM dw.fact_restaurant_order AS ro WHERE ro.order_id = p.order_id AND ro.status <> 'cancelled')
  AND COALESCE((SELECT SUM(r.total_amount) FROM dw.fact_refund AS r WHERE r.payment_id = p.payment_id), 0) <> p.total_amount
UNION ALL
-- (3) o reembolsado acumulado por componente nunca excede o valor alocado a ele
SELECT pc.payment_id, 'component_over_refunded'
FROM dw.fact_payment_component AS pc
WHERE COALESCE((SELECT SUM(rc.gross_amount) FROM dw.fact_refund_component AS rc
                WHERE rc.payment_id = pc.payment_id AND rc.component_number = pc.component_number), 0) > pc.gross_amount
UNION ALL
-- (4) o imposto é decomposição do bruto, nunca acréscimo
SELECT pc.payment_id, 'tax_exceeds_gross'
FROM dw.fact_payment_component AS pc
WHERE pc.tax_amount > pc.gross_amount
UNION ALL
SELECT rc.payment_id, 'refund_tax_exceeds_gross'
FROM dw.fact_refund_component AS rc
WHERE rc.tax_amount > rc.gross_amount
UNION ALL
-- (5) a soma dos componentes é o total pago (parcelas somam o total, a última absorve a diferença)
SELECT p.payment_id, 'components_not_total'
FROM dw.fact_payment AS p
WHERE COALESCE((SELECT SUM(pc.gross_amount) FROM dw.fact_payment_component AS pc WHERE pc.payment_id = p.payment_id), 0) <> p.total_amount;
GO

IF OBJECT_ID('dw.v_restaurant_statement', 'V') IS NOT NULL DROP VIEW dw.v_restaurant_statement;
GO
CREATE VIEW dw.v_restaurant_statement
AS
SELECT restaurant_id, date_key,
       SUM(items_amount) AS items_amount, SUM(commission_amount) AS commission_amount, SUM(payout_amount) AS payout_amount
FROM dw.fact_restaurant_payout
GROUP BY restaurant_id, date_key;
GO

IF OBJECT_ID('dw.v_driver_statement', 'V') IS NOT NULL DROP VIEW dw.v_driver_statement;
GO
CREATE VIEW dw.v_driver_statement
AS
SELECT COALESCE(a.driver_id, b.driver_id) AS driver_id, COALESCE(a.date_key, b.date_key) AS date_key,
       COALESCE(a.delivery_payout, 0) AS delivery_payout, COALESCE(b.tips, 0) AS tips,
       COALESCE(a.delivery_payout, 0) + COALESCE(b.tips, 0) AS total_amount
FROM (SELECT driver_id, date_key, SUM(payout_amount) AS delivery_payout FROM dw.fact_driver_payout GROUP BY driver_id, date_key) AS a
FULL OUTER JOIN (SELECT driver_id, date_key, SUM(amount) AS tips FROM dw.fact_tip GROUP BY driver_id, date_key) AS b
  ON a.driver_id = b.driver_id AND a.date_key = b.date_key;
GO

IF OBJECT_ID('dw.v_official_period', 'V') IS NOT NULL DROP VIEW dw.v_official_period;
GO
-- Consulta oficial: a última versão FECHADA de cada dia (uma versão `reaberto` ainda não vale como oficial).
CREATE VIEW dw.v_official_period
AS
SELECT p.date_key, p.version, p.gmv, p.refunds, p.tips, p.gmv - p.refunds AS net_revenue
FROM dw.period_close AS p
WHERE p.status = 'fechado'
  AND p.version = (SELECT MAX(q.version) FROM dw.period_close AS q WHERE q.date_key = p.date_key AND q.status = 'fechado');
GO

IF OBJECT_ID('dw.sp_close_period', 'P') IS NOT NULL DROP PROCEDURE dw.sp_close_period;
GO
-- Fecha o dia (@date_key = AAAAMMDD de Brasília). Sem mudança nos totais, repetir não faz nada (reprodutível). Dado tardio
-- que muda os totais de um dia fechado cria uma versão `reaberto` (a oficial continua a anterior); a chamada seguinte
-- fecha a versão recalculada.
CREATE PROCEDURE dw.sp_close_period
    @date_key INT
AS
BEGIN
    DECLARE @gmv DECIMAL(38, 2);
    DECLARE @refunds DECIMAL(38, 2);
    DECLARE @tips DECIMAL(38, 2);
    DECLARE @version INT;
    DECLARE @status VARCHAR(10);
    DECLARE @last_gmv DECIMAL(38, 2);
    DECLARE @last_refunds DECIMAL(38, 2);
    DECLARE @last_tips DECIMAL(38, 2);

    SET @gmv = COALESCE((SELECT SUM(total_amount) FROM dw.fact_payment WHERE date_key = @date_key), 0);
    SET @refunds = COALESCE((SELECT SUM(total_amount) FROM dw.fact_refund WHERE date_key = @date_key), 0);
    SET @tips = COALESCE((SELECT SUM(amount) FROM dw.fact_tip WHERE date_key = @date_key), 0);
    SET @version = (SELECT MAX(version) FROM dw.period_close WHERE date_key = @date_key);

    IF @version IS NULL
    BEGIN
        INSERT INTO dw.period_close (date_key, version, status, gmv, refunds, tips, created_at)
        VALUES (@date_key, 1, 'fechado', @gmv, @refunds, @tips, SYSUTCDATETIME());
        RETURN;
    END;

    SET @status = (SELECT status FROM dw.period_close WHERE date_key = @date_key AND version = @version);
    SET @last_gmv = (SELECT gmv FROM dw.period_close WHERE date_key = @date_key AND version = @version);
    SET @last_refunds = (SELECT refunds FROM dw.period_close WHERE date_key = @date_key AND version = @version);
    SET @last_tips = (SELECT tips FROM dw.period_close WHERE date_key = @date_key AND version = @version);

    IF @status = 'fechado' AND @last_gmv = @gmv AND @last_refunds = @refunds AND @last_tips = @tips
        RETURN;

    INSERT INTO dw.period_close (date_key, version, status, gmv, refunds, tips, created_at)
    VALUES (@date_key, @version + 1, CASE WHEN @status = 'fechado' THEN 'reaberto' ELSE 'fechado' END,
            @gmv, @refunds, @tips, SYSUTCDATETIME());
END;
GO
