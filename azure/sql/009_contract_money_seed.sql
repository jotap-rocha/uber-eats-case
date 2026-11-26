-- 009_contract_money_seed.sql
-- Pergunta que responde: "que colunas, tipos e chave têm as tabelas de dinheiro e de operação na landing?"
-- Gerado a partir do DDL do modelo físico (shared/docs/modelagem/04-modelo-fisico.md, F1 e F2.2): só nomes e tipos
-- JSON, nenhum dado. Postgres ganha os campos `_ab_cdc_*` do Airbyte; no Oracle o JSON do Airbyte traz os nomes em
-- MAIÚSCULAS. Limite: o DDL é a fonte; conferir contra o esquema real das fontes na primeira carga (a coluna que o
-- banco real tiver a mais ou a menos faz a carga falhar de forma controlada, por desenho).
-- Idempotente: insere só o que falta. As colunas de controle ficam fora do hash do SCD2.

INSERT INTO ctl.table_contract (table_name, amount_column)
SELECT v.table_name, v.amount_column
FROM (
    SELECT 'postgres-ubereats.orders' AS table_name, NULL AS amount_column
    UNION ALL SELECT 'postgres-ubereats.restaurant_orders', NULL
    UNION ALL SELECT 'postgres-ubereats.order_items', 'total_amount'
    UNION ALL SELECT 'postgres-ubereats.deliveries', NULL
    UNION ALL SELECT 'postgres-ubereats.payments', 'total_amount'
    UNION ALL SELECT 'postgres-ubereats.payment_components', 'gross_amount'
    UNION ALL SELECT 'postgres-ubereats.refunds', 'total_amount'
    UNION ALL SELECT 'postgres-ubereats.refund_components', 'gross_amount'
    UNION ALL SELECT 'postgres-ubereats.restaurant_payouts', 'payout_amount'
    UNION ALL SELECT 'postgres-ubereats.driver_payouts', 'payout_amount'
    UNION ALL SELECT 'postgres-ubereats.tips', 'amount'
    UNION ALL SELECT 'oracle-ubereats.CUSTOMERS', NULL
) AS v
WHERE NOT EXISTS (SELECT 1 FROM ctl.table_contract AS c WHERE c.table_name = v.table_name);
GO

INSERT INTO ctl.table_column (table_name, column_name, json_type, pk_order)
SELECT v.table_name, v.column_name, v.json_type, v.pk_order
FROM (
    SELECT 'postgres-ubereats.orders' AS table_name, 'order_id' AS column_name, 'number' AS json_type, 1 AS pk_order
    UNION ALL SELECT 'postgres-ubereats.orders', 'tracking_code', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.orders', 'checkout_id', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.orders', 'customer_id', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.orders', 'city_id', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.orders', 'status', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.orders', 'placed_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.orders', 'created_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.orders', 'updated_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.orders', '_ab_cdc_updated_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.orders', '_ab_cdc_lsn', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.orders', '_ab_cdc_deleted_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.restaurant_orders', 'restaurant_order_id', 'number', 1
    UNION ALL SELECT 'postgres-ubereats.restaurant_orders', 'order_id', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.restaurant_orders', 'restaurant_id', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.restaurant_orders', 'status', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.restaurant_orders', 'estimated_prep_min', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.restaurant_orders', 'accepted_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.restaurant_orders', 'driver_arrived_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.restaurant_orders', 'picked_up_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.restaurant_orders', 'end_reason', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.restaurant_orders', 'created_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.restaurant_orders', 'updated_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.restaurant_orders', '_ab_cdc_updated_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.restaurant_orders', '_ab_cdc_lsn', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.restaurant_orders', '_ab_cdc_deleted_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.order_items', 'restaurant_order_id', 'number', 1
    UNION ALL SELECT 'postgres-ubereats.order_items', 'line_number', 'number', 2
    UNION ALL SELECT 'postgres-ubereats.order_items', 'product_id', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.order_items', 'product_name', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.order_items', 'unit_price', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.order_items', 'quantity', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.order_items', 'total_amount', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.order_items', 'created_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.order_items', '_ab_cdc_updated_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.order_items', '_ab_cdc_lsn', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.order_items', '_ab_cdc_deleted_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.deliveries', 'delivery_id', 'number', 1
    UNION ALL SELECT 'postgres-ubereats.deliveries', 'order_id', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.deliveries', 'status', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.deliveries', 'dropoff_address', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.deliveries', 'dropoff_latitude', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.deliveries', 'dropoff_longitude', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.deliveries', 'distance_km', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.deliveries', 'promised_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.deliveries', 'finished_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.deliveries', 'failure_reason', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.deliveries', 'created_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.deliveries', 'updated_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.deliveries', '_ab_cdc_updated_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.deliveries', '_ab_cdc_lsn', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.deliveries', '_ab_cdc_deleted_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.payments', 'payment_id', 'number', 1
    UNION ALL SELECT 'postgres-ubereats.payments', 'tracking_code', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.payments', 'order_id', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.payments', 'checkout_id', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.payments', 'attempt_number', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.payments', 'total_amount', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.payments', 'tax_rate', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.payments', 'service_fee_rate', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.payments', 'payment_fee_rate', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.payments', 'payment_fee_amount', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.payments', 'paid_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.payments', 'created_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.payments', '_ab_cdc_updated_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.payments', '_ab_cdc_lsn', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.payments', '_ab_cdc_deleted_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.payment_components', 'payment_id', 'number', 1
    UNION ALL SELECT 'postgres-ubereats.payment_components', 'component_number', 'number', 2
    UNION ALL SELECT 'postgres-ubereats.payment_components', 'component_type', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.payment_components', 'restaurant_order_id', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.payment_components', 'line_number', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.payment_components', 'gross_amount', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.payment_components', 'tax_amount', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.payment_components', 'created_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.payment_components', '_ab_cdc_updated_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.payment_components', '_ab_cdc_lsn', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.payment_components', '_ab_cdc_deleted_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.refunds', 'refund_id', 'number', 1
    UNION ALL SELECT 'postgres-ubereats.refunds', 'payment_id', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.refunds', 'origin_type', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.refunds', 'restaurant_order_id', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.refunds', 'incident_id', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.refunds', 'delivery_id', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.refunds', 'total_amount', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.refunds', 'refunded_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.refunds', 'created_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.refunds', '_ab_cdc_updated_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.refunds', '_ab_cdc_lsn', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.refunds', '_ab_cdc_deleted_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.refund_components', 'refund_id', 'number', 1
    UNION ALL SELECT 'postgres-ubereats.refund_components', 'component_number', 'number', 2
    UNION ALL SELECT 'postgres-ubereats.refund_components', 'quantity', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.refund_components', 'gross_amount', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.refund_components', 'tax_amount', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.refund_components', 'created_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.refund_components', '_ab_cdc_updated_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.refund_components', '_ab_cdc_lsn', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.refund_components', '_ab_cdc_deleted_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.restaurant_payouts', 'restaurant_order_id', 'number', 1
    UNION ALL SELECT 'postgres-ubereats.restaurant_payouts', 'restaurant_id', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.restaurant_payouts', 'items_amount', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.restaurant_payouts', 'commission_rate', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.restaurant_payouts', 'commission_amount', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.restaurant_payouts', 'payout_amount', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.restaurant_payouts', 'due_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.restaurant_payouts', 'created_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.restaurant_payouts', '_ab_cdc_updated_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.restaurant_payouts', '_ab_cdc_lsn', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.restaurant_payouts', '_ab_cdc_deleted_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.driver_payouts', 'delivery_id', 'number', 1
    UNION ALL SELECT 'postgres-ubereats.driver_payouts', 'driver_id', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.driver_payouts', 'shift_id', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.driver_payouts', 'delivery_fee_amount', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.driver_payouts', 'driver_share_rate', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.driver_payouts', 'payout_amount', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.driver_payouts', 'due_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.driver_payouts', 'created_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.driver_payouts', '_ab_cdc_updated_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.driver_payouts', '_ab_cdc_lsn', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.driver_payouts', '_ab_cdc_deleted_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.tips', 'delivery_id', 'number', 1
    UNION ALL SELECT 'postgres-ubereats.tips', 'driver_id', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.tips', 'amount', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.tips', 'paid_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.tips', 'created_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.tips', '_ab_cdc_updated_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.tips', '_ab_cdc_lsn', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.tips', '_ab_cdc_deleted_at', 'string', NULL
    UNION ALL SELECT 'oracle-ubereats.CUSTOMERS', 'CUSTOMER_ID', 'number', 1
    UNION ALL SELECT 'oracle-ubereats.CUSTOMERS', 'FIRST_NAME', 'string', NULL
    UNION ALL SELECT 'oracle-ubereats.CUSTOMERS', 'LAST_NAME', 'string', NULL
    UNION ALL SELECT 'oracle-ubereats.CUSTOMERS', 'EMAIL', 'string', NULL
    UNION ALL SELECT 'oracle-ubereats.CUSTOMERS', 'EMAIL_VERIFIED', 'number', NULL
    UNION ALL SELECT 'oracle-ubereats.CUSTOMERS', 'PHONE_NUMBER', 'string', NULL
    UNION ALL SELECT 'oracle-ubereats.CUSTOMERS', 'PHONE_VERIFIED', 'number', NULL
    UNION ALL SELECT 'oracle-ubereats.CUSTOMERS', 'ADDRESS_LINE1', 'string', NULL
    UNION ALL SELECT 'oracle-ubereats.CUSTOMERS', 'ADDRESS_LINE2', 'string', NULL
    UNION ALL SELECT 'oracle-ubereats.CUSTOMERS', 'POSTAL_CODE', 'string', NULL
    UNION ALL SELECT 'oracle-ubereats.CUSTOMERS', 'LATITUDE', 'number', NULL
    UNION ALL SELECT 'oracle-ubereats.CUSTOMERS', 'LONGITUDE', 'number', NULL
    UNION ALL SELECT 'oracle-ubereats.CUSTOMERS', 'CITY_ID', 'number', NULL
    UNION ALL SELECT 'oracle-ubereats.CUSTOMERS', 'DATE_OF_BIRTH', 'string', NULL
    UNION ALL SELECT 'oracle-ubereats.CUSTOMERS', 'GENDER', 'string', NULL
    UNION ALL SELECT 'oracle-ubereats.CUSTOMERS', 'STATUS', 'string', NULL
    UNION ALL SELECT 'oracle-ubereats.CUSTOMERS', 'SIGNUP_DATE', 'string', NULL
    UNION ALL SELECT 'oracle-ubereats.CUSTOMERS', 'LAST_LOGIN', 'string', NULL
    UNION ALL SELECT 'oracle-ubereats.CUSTOMERS', 'CREATED_AT', 'string', NULL
    UNION ALL SELECT 'oracle-ubereats.CUSTOMERS', 'UPDATED_AT', 'string', NULL
) AS v
WHERE NOT EXISTS (
    SELECT 1 FROM ctl.table_column AS c
    WHERE c.table_name = v.table_name AND c.column_name = v.column_name
);
GO

-- Colunas de controle fora do hash dos atributos de negócio (mesma regra da 007).
-- O attr_hash é gravado no ledger na carga: mudar esta exclusão depois não recalcula as linhas antigas (só vale para ledger
-- vazio; senão, reprocessar o ledger).
INSERT INTO ctl.table_hash_exclusion (table_name, column_name)
SELECT c.table_name, c.column_name
FROM ctl.table_column AS c
WHERE (c.column_name COLLATE Latin1_General_100_BIN2 IN ('created_at', 'updated_at', 'CREATED_AT', 'UPDATED_AT')
       OR c.column_name LIKE '\_ab\_cdc\_%' ESCAPE '\'
       OR (c.table_name IN ('oracle-ubereats.DRIVERS', 'oracle-ubereats.CUSTOMERS')
           AND c.column_name COLLATE Latin1_General_100_BIN2 = 'LAST_LOGIN'))
  AND NOT EXISTS (
      SELECT 1 FROM ctl.table_hash_exclusion AS x
      WHERE x.table_name = c.table_name AND x.column_name = c.column_name
  );
GO
