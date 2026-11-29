-- 011_dw_build.sql
-- Pergunta que responde: "como o dw vira dimensões SCD2 e fatos tipados a partir do ledger de eventos?"
-- dw.sp_build_model apaga e recria o conteúdo das dimensões e dos fatos a partir de dw.v_event_version (SCD2) e
-- dw.v_current_state (fatos): o mesmo ledger sempre dá o mesmo modelo (reprodutível). No Synapse isso equivale a um CTAS por
-- tabela; aqui é DELETE + INSERT...SELECT, que roda igual no SQL Server local.
--
-- SCD2: a PRIMEIRA versão de cada chave vale desde 1900-01-01 (o instante do CDC do snapshot não é o da vigência no
-- negócio); as seguintes valem desde o cdc_commit_ts; um delete fecha a versão anterior e não vira linha. A chave
-- substituta é ROW_NUMBER sobre (chave natural, início da vigência). O fato aponta para a versão vigente no instante do
-- evento (placed_at, paid_at...), não para a corrente: o valor de um pedido antigo não muda (RN-32).
-- Tempo: os `timestamp` do Postgres e do Oracle chegam sem fuso e são hora de Brasília (premissa da task 10); viram UTC com
-- AT TIME ZONE 'E. South America Standard Time' e o `date_key` é o dia de Brasília de volta, também com AT TIME ZONE.
-- Chave órfã (fato sem dimensão vigente, ou sem o pedido-pai) faz THROW 50040 com a lista (fato.chave=n) no fim, e a
-- procedure inteira roda numa transação: o THROW desfaz o DELETE + INSERT e o dw fica como estava antes do lote (nunca
-- publicado pela metade, nem vazio entre o DELETE e o INSERT). Data ilegível num fato com `date_key NOT NULL` falha na
-- inserção (erro alto, também desfeito); nas colunas que aceitam NULL o v_orphan_keys cobre o pai ausente.
-- O repasse do motorista guarda o order_id (vem de `deliveries`): sem ele não há margem por pedido/cidade (RN-29); repasse
-- cuja entrega não chegou é órfão.
-- Chave substituta: ROW_NUMBER renumera quando entra versão ou id novo; só vale dentro do mesmo modelo reconstruído
-- (fatos e dimensões saem juntos). Consumidor externo deve unir pela chave natural + vigência, não guardar a chave.
-- Vigência: o fato de pedido usa o placed_at do pedido; os repasses e a gorjeta usam o due_at/paid_at do próprio evento,
-- então um restaurante alterado entre o pedido e o repasse pode ter restaurant_key diferente nos dois fatos (decisão).
-- Fuso: a hora ambígua do horário de verão (até 2019) não é tratada; os dados são de 1 ano recente (limite registrado).
--
-- A confirmar no teste do Synapse (D19): OPENJSON ... WITH correlacionado, LEAD, AT TIME ZONE encadeado, DELETE sem WHERE
-- (TRUNCATE no Dedicated), INSERT...SELECT com ROW_NUMBER, CROSS APPLY (SELECT ...) com AT TIME ZONE dentro da subconsulta,
-- BEGIN TRY/CATCH com BEGIN TRANSACTION sem XACT_ABORT, STRING_AGG sobre a view de órfãs, e o WHILE linha a linha do
-- dw.sp_fill_dim_date (lento no Dedicated).

IF OBJECT_ID('dw.v_orphan_keys', 'V') IS NOT NULL DROP VIEW dw.v_orphan_keys;
GO
-- Fato sem dimensão vigente no instante do evento, ou sem o pedido/pagamento-pai: uma linha por (fato, chave) com a contagem.
CREATE VIEW dw.v_orphan_keys
AS
SELECT t.fact, t.key_name, t.n
FROM (
    SELECT 'fact_order' AS fact, 'customer_key' AS key_name, COUNT(*) AS n FROM dw.fact_order WHERE customer_key IS NULL
    UNION ALL SELECT 'fact_restaurant_order', 'restaurant_key', COUNT(*) FROM dw.fact_restaurant_order WHERE restaurant_key IS NULL
    UNION ALL SELECT 'fact_order_item', 'product_key', COUNT(*) FROM dw.fact_order_item WHERE product_key IS NULL
    UNION ALL SELECT 'fact_order_item', 'restaurant_key', COUNT(*) FROM dw.fact_order_item WHERE restaurant_key IS NULL
    UNION ALL SELECT 'fact_order_item', 'placed_at_utc (pedido-pai)', COUNT(*) FROM dw.fact_order_item WHERE placed_at_utc IS NULL
    UNION ALL SELECT 'fact_payment_component', 'date_key (pagamento-pai)', COUNT(*) FROM dw.fact_payment_component WHERE date_key IS NULL
    UNION ALL SELECT 'fact_refund_component', 'payment_id (reembolso-pai)', COUNT(*) FROM dw.fact_refund_component WHERE payment_id IS NULL
    UNION ALL SELECT 'fact_restaurant_payout', 'restaurant_key', COUNT(*) FROM dw.fact_restaurant_payout WHERE restaurant_key IS NULL
    UNION ALL SELECT 'fact_driver_payout', 'driver_key', COUNT(*) FROM dw.fact_driver_payout WHERE driver_key IS NULL
    UNION ALL SELECT 'fact_driver_payout', 'order_id (entrega)', COUNT(*) FROM dw.fact_driver_payout WHERE order_id IS NULL
    UNION ALL SELECT 'fact_tip', 'driver_key', COUNT(*) FROM dw.fact_tip WHERE driver_key IS NULL
) AS t
WHERE t.n > 0;
GO

IF OBJECT_ID('dw.sp_fill_dim_date', 'P') IS NOT NULL DROP PROCEDURE dw.sp_fill_dim_date;
GO
CREATE PROCEDURE dw.sp_fill_dim_date
    @from_date DATE,
    @to_date   DATE
AS
BEGIN
    DECLARE @d DATE;
    SET @d = @from_date;
    WHILE @d <= @to_date
    BEGIN
        IF NOT EXISTS (SELECT 1 FROM dw.dim_date WHERE date_value = @d)
            INSERT INTO dw.dim_date (date_key, date_value, year_num, month_num, day_num)
            VALUES (CONVERT(INT, CONVERT(CHAR(8), @d, 112)), @d, YEAR(@d), MONTH(@d), DAY(@d));
        SET @d = DATEADD(DAY, 1, @d);
    END;
END;
GO

IF OBJECT_ID('dw.sp_build_model', 'P') IS NOT NULL DROP PROCEDURE dw.sp_build_model;
GO
CREATE PROCEDURE dw.sp_build_model
AS
BEGIN
    DECLARE @orphans NVARCHAR(1500);
    BEGIN TRY
    BEGIN TRANSACTION;
    -- ===== Dimensões =====
    DELETE FROM dw.dim_city;
    INSERT INTO dw.dim_city (city_id, name, state_code)
    SELECT j.city_id, j.name, j.state_code
    FROM dw.v_current_state AS s
    CROSS APPLY OPENJSON(s.payload) WITH (
        city_id INT '$.city_id', name NVARCHAR(100) '$.name', state_code CHAR(2) '$.state_code') AS j
    WHERE s.table_name = 'postgres-ubereats.cities';

    DELETE FROM dw.dim_restaurant;
    INSERT INTO dw.dim_restaurant
        (restaurant_key, restaurant_id, name, cuisine_type, status, city_id, attr_hash, valid_from, valid_to, is_current)
    SELECT ROW_NUMBER() OVER (ORDER BY x.restaurant_id, x.valid_from), x.restaurant_id, x.name, x.cuisine_type,
           x.status, x.city_id, x.attr_hash, x.valid_from, x.valid_to, CASE WHEN x.valid_to IS NULL THEN 1 ELSE 0 END
    FROM (
        SELECT j.restaurant_id, j.name, j.cuisine_type, j.status, j.city_id, e.attr_hash, e.cdc_operation,
               CASE WHEN ROW_NUMBER() OVER (PARTITION BY e.pk_value ORDER BY e.cdc_sequence) = 1
                    THEN CAST('1900-01-01' AS DATETIME2(6)) ELSE e.cdc_commit_ts END AS valid_from,
               LEAD(e.cdc_commit_ts) OVER (PARTITION BY e.pk_value ORDER BY e.cdc_sequence) AS valid_to
        FROM dw.v_event_version AS e
        CROSS APPLY OPENJSON(e.payload) WITH (
            restaurant_id BIGINT '$.restaurant_id', name NVARCHAR(200) '$.name', cuisine_type VARCHAR(40) '$.cuisine_type',
            status VARCHAR(20) '$.status', city_id INT '$.city_id') AS j
        WHERE e.table_name = 'postgres-ubereats.restaurants' AND e.is_new_version = 1
    ) AS x
    WHERE x.cdc_operation <> 'd';

    DELETE FROM dw.dim_product;
    INSERT INTO dw.dim_product
        (product_key, product_id, restaurant_id, name, product_type, price, is_active, attr_hash, valid_from, valid_to,
         is_current)
    SELECT ROW_NUMBER() OVER (ORDER BY x.product_id, x.valid_from), x.product_id, x.restaurant_id, x.name,
           x.product_type, x.price, x.is_active, x.attr_hash, x.valid_from, x.valid_to,
           CASE WHEN x.valid_to IS NULL THEN 1 ELSE 0 END
    FROM (
        SELECT j.product_id, j.restaurant_id, j.name, j.product_type, j.price, j.is_active, e.attr_hash, e.cdc_operation,
               CASE WHEN ROW_NUMBER() OVER (PARTITION BY e.pk_value ORDER BY e.cdc_sequence) = 1
                    THEN CAST('1900-01-01' AS DATETIME2(6)) ELSE e.cdc_commit_ts END AS valid_from,
               LEAD(e.cdc_commit_ts) OVER (PARTITION BY e.pk_value ORDER BY e.cdc_sequence) AS valid_to
        FROM dw.v_event_version AS e
        CROSS APPLY OPENJSON(e.payload) WITH (
            product_id BIGINT '$.product_id', restaurant_id BIGINT '$.restaurant_id', name NVARCHAR(200) '$.name',
            product_type VARCHAR(40) '$.product_type', price DECIMAL(12, 2) '$.price', is_active BIT '$.is_active') AS j
        WHERE e.table_name = 'postgres-ubereats.products' AND e.is_new_version = 1
    ) AS x
    WHERE x.cdc_operation <> 'd';

    DELETE FROM dw.dim_driver;
    INSERT INTO dw.dim_driver
        (driver_key, driver_id, city_id, status, vehicle_type, attr_hash, valid_from, valid_to, is_current)
    SELECT ROW_NUMBER() OVER (ORDER BY x.driver_id, x.valid_from), x.driver_id, x.city_id, x.status, x.vehicle_type,
           x.attr_hash, x.valid_from, x.valid_to, CASE WHEN x.valid_to IS NULL THEN 1 ELSE 0 END
    FROM (
        SELECT j.driver_id, j.city_id, j.status, j.vehicle_type, e.attr_hash, e.cdc_operation,
               CASE WHEN ROW_NUMBER() OVER (PARTITION BY e.pk_value ORDER BY e.cdc_sequence) = 1
                    THEN CAST('1900-01-01' AS DATETIME2(6)) ELSE e.cdc_commit_ts END AS valid_from,
               LEAD(e.cdc_commit_ts) OVER (PARTITION BY e.pk_value ORDER BY e.cdc_sequence) AS valid_to
        FROM dw.v_event_version AS e
        CROSS APPLY OPENJSON(e.payload) WITH (
            driver_id BIGINT '$.DRIVER_ID', city_id INT '$.CITY_ID', status VARCHAR(20) '$.STATUS',
            vehicle_type VARCHAR(30) '$.VEHICLE_TYPE') AS j
        WHERE e.table_name = 'oracle-ubereats.DRIVERS' AND e.is_new_version = 1
    ) AS x
    WHERE x.cdc_operation <> 'd';

    DELETE FROM dw.dim_customer;
    INSERT INTO dw.dim_customer (customer_key, customer_id, city_id, status, attr_hash, valid_from, valid_to, is_current)
    SELECT ROW_NUMBER() OVER (ORDER BY x.customer_id, x.valid_from), x.customer_id, x.city_id, x.status, x.attr_hash,
           x.valid_from, x.valid_to, CASE WHEN x.valid_to IS NULL THEN 1 ELSE 0 END
    FROM (
        SELECT j.customer_id, j.city_id, j.status, e.attr_hash, e.cdc_operation,
               CASE WHEN ROW_NUMBER() OVER (PARTITION BY e.pk_value ORDER BY e.cdc_sequence) = 1
                    THEN CAST('1900-01-01' AS DATETIME2(6)) ELSE e.cdc_commit_ts END AS valid_from,
               LEAD(e.cdc_commit_ts) OVER (PARTITION BY e.pk_value ORDER BY e.cdc_sequence) AS valid_to
        FROM dw.v_event_version AS e
        CROSS APPLY OPENJSON(e.payload) WITH (
            customer_id BIGINT '$.CUSTOMER_ID', city_id INT '$.CITY_ID', status VARCHAR(20) '$.STATUS') AS j
        WHERE e.table_name = 'oracle-ubereats.CUSTOMERS' AND e.is_new_version = 1
    ) AS x
    WHERE x.cdc_operation <> 'd';

    -- ===== Fatos =====
    DELETE FROM dw.fact_order;
    INSERT INTO dw.fact_order (order_id, customer_id, customer_key, city_id, status, placed_at_utc, date_key)
    SELECT j.order_id, j.customer_id, c.customer_key, j.city_id, j.status, u.ts_utc, d.date_key
    FROM dw.v_current_state AS s
    CROSS APPLY OPENJSON(s.payload) WITH (
        order_id BIGINT '$.order_id', customer_id BIGINT '$.customer_id', city_id INT '$.city_id',
        status VARCHAR(30) '$.status', placed_at NVARCHAR(40) '$.placed_at') AS j
    CROSS APPLY (SELECT CAST(CAST(TRY_CAST(LEFT(REPLACE(j.placed_at, 'T', ' '), 26) AS DATETIME2(6))
                 AT TIME ZONE 'E. South America Standard Time' AT TIME ZONE 'UTC' AS DATETIME2(6)) AS DATETIME2(6)) AS ts_utc) AS u
    CROSS APPLY (SELECT CONVERT(INT, CONVERT(CHAR(8), CAST(u.ts_utc AT TIME ZONE 'UTC'
                 AT TIME ZONE 'E. South America Standard Time' AS DATE), 112)) AS date_key) AS d
    LEFT JOIN dw.dim_customer AS c
      ON c.customer_id = j.customer_id AND u.ts_utc >= c.valid_from AND (c.valid_to IS NULL OR u.ts_utc < c.valid_to)
    WHERE s.table_name = 'postgres-ubereats.orders';

    DELETE FROM dw.fact_restaurant_order;
    INSERT INTO dw.fact_restaurant_order (restaurant_order_id, order_id, restaurant_id, restaurant_key, status, end_reason)
    SELECT j.restaurant_order_id, j.order_id, j.restaurant_id, r.restaurant_key, j.status, j.end_reason
    FROM dw.v_current_state AS s
    CROSS APPLY OPENJSON(s.payload) WITH (
        restaurant_order_id BIGINT '$.restaurant_order_id', order_id BIGINT '$.order_id',
        restaurant_id BIGINT '$.restaurant_id', status VARCHAR(20) '$.status', end_reason VARCHAR(30) '$.end_reason') AS j
    LEFT JOIN dw.fact_order AS o ON o.order_id = j.order_id
    LEFT JOIN dw.dim_restaurant AS r
      ON r.restaurant_id = j.restaurant_id AND o.placed_at_utc >= r.valid_from
     AND (r.valid_to IS NULL OR o.placed_at_utc < r.valid_to)
    WHERE s.table_name = 'postgres-ubereats.restaurant_orders';

    DELETE FROM dw.fact_order_item;
    INSERT INTO dw.fact_order_item
        (restaurant_order_id, line_number, product_id, product_key, restaurant_key, product_name, unit_price, quantity,
         total_amount, placed_at_utc, date_key)
    SELECT j.restaurant_order_id, j.line_number, j.product_id, p.product_key, ro.restaurant_key, j.product_name,
           j.unit_price, j.quantity, j.total_amount, o.placed_at_utc, o.date_key
    FROM dw.v_current_state AS s
    CROSS APPLY OPENJSON(s.payload) WITH (
        restaurant_order_id BIGINT '$.restaurant_order_id', line_number SMALLINT '$.line_number',
        product_id BIGINT '$.product_id', product_name NVARCHAR(200) '$.product_name',
        unit_price DECIMAL(12, 2) '$.unit_price', quantity INT '$.quantity', total_amount DECIMAL(12, 2) '$.total_amount') AS j
    LEFT JOIN dw.fact_restaurant_order AS ro ON ro.restaurant_order_id = j.restaurant_order_id
    LEFT JOIN dw.fact_order AS o ON o.order_id = ro.order_id
    LEFT JOIN dw.dim_product AS p
      ON p.product_id = j.product_id AND o.placed_at_utc >= p.valid_from
     AND (p.valid_to IS NULL OR o.placed_at_utc < p.valid_to)
    WHERE s.table_name = 'postgres-ubereats.order_items';

    DELETE FROM dw.fact_payment;
    INSERT INTO dw.fact_payment
        (payment_id, order_id, total_amount, tax_rate, service_fee_rate, payment_fee_rate, payment_fee_amount,
         paid_at_utc, date_key)
    SELECT j.payment_id, j.order_id, j.total_amount, j.tax_rate, j.service_fee_rate, j.payment_fee_rate,
           j.payment_fee_amount, u.ts_utc, d.date_key
    FROM dw.v_current_state AS s
    CROSS APPLY OPENJSON(s.payload) WITH (
        payment_id BIGINT '$.payment_id', order_id BIGINT '$.order_id', total_amount DECIMAL(12, 2) '$.total_amount',
        tax_rate DECIMAL(5, 4) '$.tax_rate', service_fee_rate DECIMAL(5, 4) '$.service_fee_rate',
        payment_fee_rate DECIMAL(5, 4) '$.payment_fee_rate', payment_fee_amount DECIMAL(12, 2) '$.payment_fee_amount',
        paid_at NVARCHAR(40) '$.paid_at') AS j
    CROSS APPLY (SELECT CAST(CAST(TRY_CAST(LEFT(REPLACE(j.paid_at, 'T', ' '), 26) AS DATETIME2(6))
                 AT TIME ZONE 'E. South America Standard Time' AT TIME ZONE 'UTC' AS DATETIME2(6)) AS DATETIME2(6)) AS ts_utc) AS u
    CROSS APPLY (SELECT CONVERT(INT, CONVERT(CHAR(8), CAST(u.ts_utc AT TIME ZONE 'UTC'
                 AT TIME ZONE 'E. South America Standard Time' AS DATE), 112)) AS date_key) AS d
    WHERE s.table_name = 'postgres-ubereats.payments';

    DELETE FROM dw.fact_payment_component;
    INSERT INTO dw.fact_payment_component
        (payment_id, component_number, component_type, restaurant_order_id, line_number, gross_amount, tax_amount, date_key)
    SELECT j.payment_id, j.component_number, j.component_type, j.restaurant_order_id, j.line_number, j.gross_amount,
           j.tax_amount, p.date_key
    FROM dw.v_current_state AS s
    CROSS APPLY OPENJSON(s.payload) WITH (
        payment_id BIGINT '$.payment_id', component_number SMALLINT '$.component_number',
        component_type VARCHAR(20) '$.component_type', restaurant_order_id BIGINT '$.restaurant_order_id',
        line_number SMALLINT '$.line_number', gross_amount DECIMAL(12, 2) '$.gross_amount',
        tax_amount DECIMAL(12, 2) '$.tax_amount') AS j
    LEFT JOIN dw.fact_payment AS p ON p.payment_id = j.payment_id
    WHERE s.table_name = 'postgres-ubereats.payment_components';

    DELETE FROM dw.fact_refund;
    INSERT INTO dw.fact_refund
        (refund_id, payment_id, origin_type, restaurant_order_id, incident_id, delivery_id, total_amount, refunded_at_utc,
         date_key)
    SELECT j.refund_id, j.payment_id, j.origin_type, j.restaurant_order_id, j.incident_id, j.delivery_id, j.total_amount,
           u.ts_utc, d.date_key
    FROM dw.v_current_state AS s
    CROSS APPLY OPENJSON(s.payload) WITH (
        refund_id BIGINT '$.refund_id', payment_id BIGINT '$.payment_id', origin_type VARCHAR(20) '$.origin_type',
        restaurant_order_id BIGINT '$.restaurant_order_id', incident_id BIGINT '$.incident_id',
        delivery_id BIGINT '$.delivery_id', total_amount DECIMAL(12, 2) '$.total_amount',
        refunded_at NVARCHAR(40) '$.refunded_at') AS j
    CROSS APPLY (SELECT CAST(CAST(TRY_CAST(LEFT(REPLACE(j.refunded_at, 'T', ' '), 26) AS DATETIME2(6))
                 AT TIME ZONE 'E. South America Standard Time' AT TIME ZONE 'UTC' AS DATETIME2(6)) AS DATETIME2(6)) AS ts_utc) AS u
    CROSS APPLY (SELECT CONVERT(INT, CONVERT(CHAR(8), CAST(u.ts_utc AT TIME ZONE 'UTC'
                 AT TIME ZONE 'E. South America Standard Time' AS DATE), 112)) AS date_key) AS d
    WHERE s.table_name = 'postgres-ubereats.refunds';

    DELETE FROM dw.fact_refund_component;
    INSERT INTO dw.fact_refund_component (refund_id, payment_id, component_number, quantity, gross_amount, tax_amount)
    SELECT j.refund_id, f.payment_id, j.component_number, j.quantity, j.gross_amount, j.tax_amount
    FROM dw.v_current_state AS s
    CROSS APPLY OPENJSON(s.payload) WITH (
        refund_id BIGINT '$.refund_id', component_number SMALLINT '$.component_number', quantity INT '$.quantity',
        gross_amount DECIMAL(12, 2) '$.gross_amount', tax_amount DECIMAL(12, 2) '$.tax_amount') AS j
    LEFT JOIN dw.fact_refund AS f ON f.refund_id = j.refund_id
    WHERE s.table_name = 'postgres-ubereats.refund_components';

    DELETE FROM dw.fact_restaurant_payout;
    INSERT INTO dw.fact_restaurant_payout
        (restaurant_order_id, restaurant_id, restaurant_key, items_amount, commission_rate, commission_amount,
         payout_amount, due_at_utc, date_key)
    SELECT j.restaurant_order_id, j.restaurant_id, r.restaurant_key, j.items_amount, j.commission_rate,
           j.commission_amount, j.payout_amount, u.ts_utc, d.date_key
    FROM dw.v_current_state AS s
    CROSS APPLY OPENJSON(s.payload) WITH (
        restaurant_order_id BIGINT '$.restaurant_order_id', restaurant_id BIGINT '$.restaurant_id',
        items_amount DECIMAL(12, 2) '$.items_amount', commission_rate DECIMAL(5, 4) '$.commission_rate',
        commission_amount DECIMAL(12, 2) '$.commission_amount', payout_amount DECIMAL(12, 2) '$.payout_amount',
        due_at NVARCHAR(40) '$.due_at') AS j
    CROSS APPLY (SELECT CAST(CAST(TRY_CAST(LEFT(REPLACE(j.due_at, 'T', ' '), 26) AS DATETIME2(6))
                 AT TIME ZONE 'E. South America Standard Time' AT TIME ZONE 'UTC' AS DATETIME2(6)) AS DATETIME2(6)) AS ts_utc) AS u
    CROSS APPLY (SELECT CONVERT(INT, CONVERT(CHAR(8), CAST(u.ts_utc AT TIME ZONE 'UTC'
                 AT TIME ZONE 'E. South America Standard Time' AS DATE), 112)) AS date_key) AS d
    LEFT JOIN dw.dim_restaurant AS r
      ON r.restaurant_id = j.restaurant_id AND u.ts_utc >= r.valid_from AND (r.valid_to IS NULL OR u.ts_utc < r.valid_to)
    WHERE s.table_name = 'postgres-ubereats.restaurant_payouts';

    DELETE FROM dw.fact_driver_payout;
    INSERT INTO dw.fact_driver_payout
        (delivery_id, order_id, driver_id, driver_key, delivery_fee_amount, driver_share_rate, payout_amount, due_at_utc,
         date_key)
    SELECT j.delivery_id, dl.order_id, j.driver_id, dr.driver_key, j.delivery_fee_amount, j.driver_share_rate, j.payout_amount,
           u.ts_utc, d.date_key
    FROM dw.v_current_state AS s
    CROSS APPLY OPENJSON(s.payload) WITH (
        delivery_id BIGINT '$.delivery_id', driver_id BIGINT '$.driver_id',
        delivery_fee_amount DECIMAL(12, 2) '$.delivery_fee_amount', driver_share_rate DECIMAL(5, 4) '$.driver_share_rate',
        payout_amount DECIMAL(12, 2) '$.payout_amount', due_at NVARCHAR(40) '$.due_at') AS j
    CROSS APPLY (SELECT CAST(CAST(TRY_CAST(LEFT(REPLACE(j.due_at, 'T', ' '), 26) AS DATETIME2(6))
                 AT TIME ZONE 'E. South America Standard Time' AT TIME ZONE 'UTC' AS DATETIME2(6)) AS DATETIME2(6)) AS ts_utc) AS u
    CROSS APPLY (SELECT CONVERT(INT, CONVERT(CHAR(8), CAST(u.ts_utc AT TIME ZONE 'UTC'
                 AT TIME ZONE 'E. South America Standard Time' AS DATE), 112)) AS date_key) AS d
    LEFT JOIN dw.dim_driver AS dr
      ON dr.driver_id = j.driver_id AND u.ts_utc >= dr.valid_from AND (dr.valid_to IS NULL OR u.ts_utc < dr.valid_to)
    LEFT JOIN (SELECT jd.delivery_id, jd.order_id
               FROM dw.v_current_state AS sd
               CROSS APPLY OPENJSON(sd.payload) WITH (delivery_id BIGINT '$.delivery_id', order_id BIGINT '$.order_id') AS jd
               WHERE sd.table_name = 'postgres-ubereats.deliveries') AS dl
      ON dl.delivery_id = j.delivery_id
    WHERE s.table_name = 'postgres-ubereats.driver_payouts';

    DELETE FROM dw.fact_tip;
    INSERT INTO dw.fact_tip (delivery_id, driver_id, driver_key, amount, paid_at_utc, date_key)
    SELECT j.delivery_id, j.driver_id, dr.driver_key, j.amount, u.ts_utc, d.date_key
    FROM dw.v_current_state AS s
    CROSS APPLY OPENJSON(s.payload) WITH (
        delivery_id BIGINT '$.delivery_id', driver_id BIGINT '$.driver_id', amount DECIMAL(12, 2) '$.amount',
        paid_at NVARCHAR(40) '$.paid_at') AS j
    CROSS APPLY (SELECT CAST(CAST(TRY_CAST(LEFT(REPLACE(j.paid_at, 'T', ' '), 26) AS DATETIME2(6))
                 AT TIME ZONE 'E. South America Standard Time' AT TIME ZONE 'UTC' AS DATETIME2(6)) AS DATETIME2(6)) AS ts_utc) AS u
    CROSS APPLY (SELECT CONVERT(INT, CONVERT(CHAR(8), CAST(u.ts_utc AT TIME ZONE 'UTC'
                 AT TIME ZONE 'E. South America Standard Time' AS DATE), 112)) AS date_key) AS d
    LEFT JOIN dw.dim_driver AS dr
      ON dr.driver_id = j.driver_id AND u.ts_utc >= dr.valid_from AND (dr.valid_to IS NULL OR u.ts_utc < dr.valid_to)
    WHERE s.table_name = 'postgres-ubereats.tips';

    -- Chave órfã: o modelo não é aceito (a carga falha antes de marcar `aplicado`) e a transação desfaz tudo.
    SET @orphans = (SELECT STRING_AGG(CONCAT(fact, '.', key_name, '=', n), ', ') FROM dw.v_orphan_keys);
    IF @orphans IS NOT NULL
    BEGIN
        SET @orphans = CONCAT('chave orfa (fato sem dimensao ou sem pedido-pai): ', @orphans);
        THROW 50040, @orphans, 1;
    END;
    COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH;
END;
GO
