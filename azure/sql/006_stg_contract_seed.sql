-- 006_stg_contract_seed.sql
-- Pergunta que responde: "que colunas, tipos e chave cada tabela de origem deve ter na landing?"
-- Semente do contrato com as 5 tabelas da prova local do Airbyte (task 09), lidas dos arquivos reais (só nomes e
-- tipos JSON, nenhum valor). As demais tabelas de origem entram aqui quando forem carregadas (a lista completa sai
-- do esquema das fontes; ver a task 14). Idempotente: insere só o que falta.

INSERT INTO ctl.table_contract (table_name, amount_column)
SELECT v.table_name, v.amount_column
FROM (
    SELECT 'postgres-ubereats.cities' AS table_name, NULL AS amount_column
    UNION ALL SELECT 'postgres-ubereats.restaurants', NULL
    UNION ALL SELECT 'postgres-ubereats.products', 'price'
    UNION ALL SELECT 'oracle-ubereats.CITIES', NULL
    UNION ALL SELECT 'oracle-ubereats.DRIVERS', NULL
) AS v
WHERE NOT EXISTS (SELECT 1 FROM ctl.table_contract AS c WHERE c.table_name = v.table_name);
GO

INSERT INTO ctl.table_column (table_name, column_name, json_type, pk_order)
SELECT v.table_name, v.column_name, v.json_type, v.pk_order
FROM (
    SELECT 'postgres-ubereats.cities' AS table_name, 'city_id' AS column_name, 'number' AS json_type, 1 AS pk_order
    UNION ALL SELECT 'postgres-ubereats.cities', 'name', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.cities', 'state_code', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.cities', 'created_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.cities', 'updated_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.cities', '_ab_cdc_updated_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.cities', '_ab_cdc_lsn', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.cities', '_ab_cdc_deleted_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.restaurants', 'restaurant_id', 'number', 1
    UNION ALL SELECT 'postgres-ubereats.restaurants', 'name', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.restaurants', 'cnpj', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.restaurants', 'phone_number', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.restaurants', 'address', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.restaurants', 'postal_code', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.restaurants', 'latitude', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.restaurants', 'longitude', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.restaurants', 'city_id', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.restaurants', 'cuisine_type', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.restaurants', 'status', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.restaurants', 'created_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.restaurants', 'updated_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.restaurants', '_ab_cdc_updated_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.restaurants', '_ab_cdc_lsn', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.restaurants', '_ab_cdc_deleted_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.products', 'product_id', 'number', 1
    UNION ALL SELECT 'postgres-ubereats.products', 'restaurant_id', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.products', 'name', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.products', 'product_type', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.products', 'price', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.products', 'unit_cost', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.products', 'calories', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.products', 'prep_time_min', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.products', 'is_vegetarian', 'bool', NULL
    UNION ALL SELECT 'postgres-ubereats.products', 'is_gluten_free', 'bool', NULL
    UNION ALL SELECT 'postgres-ubereats.products', 'is_active', 'bool', NULL
    UNION ALL SELECT 'postgres-ubereats.products', 'created_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.products', 'updated_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.products', '_ab_cdc_updated_at', 'string', NULL
    UNION ALL SELECT 'postgres-ubereats.products', '_ab_cdc_lsn', 'number', NULL
    UNION ALL SELECT 'postgres-ubereats.products', '_ab_cdc_deleted_at', 'string', NULL
    UNION ALL SELECT 'oracle-ubereats.CITIES', 'CITY_ID', 'number', 1
    UNION ALL SELECT 'oracle-ubereats.CITIES', 'NAME', 'string', NULL
    UNION ALL SELECT 'oracle-ubereats.CITIES', 'STATE_CODE', 'string', NULL
    UNION ALL SELECT 'oracle-ubereats.CITIES', 'CREATED_AT', 'string', NULL
    UNION ALL SELECT 'oracle-ubereats.CITIES', 'UPDATED_AT', 'string', NULL
    UNION ALL SELECT 'oracle-ubereats.DRIVERS', 'DRIVER_ID', 'number', 1
    UNION ALL SELECT 'oracle-ubereats.DRIVERS', 'FIRST_NAME', 'string', NULL
    UNION ALL SELECT 'oracle-ubereats.DRIVERS', 'LAST_NAME', 'string', NULL
    UNION ALL SELECT 'oracle-ubereats.DRIVERS', 'EMAIL', 'string', NULL
    UNION ALL SELECT 'oracle-ubereats.DRIVERS', 'PHONE_NUMBER', 'string', NULL
    UNION ALL SELECT 'oracle-ubereats.DRIVERS', 'VEHICLE_TYPE', 'string', NULL
    UNION ALL SELECT 'oracle-ubereats.DRIVERS', 'VEHICLE_MAKE', 'string', NULL
    UNION ALL SELECT 'oracle-ubereats.DRIVERS', 'VEHICLE_MODEL', 'string', NULL
    UNION ALL SELECT 'oracle-ubereats.DRIVERS', 'VEHICLE_YEAR', 'number', NULL
    UNION ALL SELECT 'oracle-ubereats.DRIVERS', 'LICENSE_PLATE', 'string', NULL
    UNION ALL SELECT 'oracle-ubereats.DRIVERS', 'LICENSE_NUMBER', 'string', NULL
    UNION ALL SELECT 'oracle-ubereats.DRIVERS', 'CITY_ID', 'number', NULL
    UNION ALL SELECT 'oracle-ubereats.DRIVERS', 'STATUS', 'string', NULL
    UNION ALL SELECT 'oracle-ubereats.DRIVERS', 'REGISTRATION_DATE', 'string', NULL
    UNION ALL SELECT 'oracle-ubereats.DRIVERS', 'LAST_LOGIN', 'string', NULL
    UNION ALL SELECT 'oracle-ubereats.DRIVERS', 'CREATED_AT', 'string', NULL
    UNION ALL SELECT 'oracle-ubereats.DRIVERS', 'UPDATED_AT', 'string', NULL
) AS v
WHERE NOT EXISTS (
    SELECT 1 FROM ctl.table_column AS c
    WHERE c.table_name = v.table_name AND c.column_name = v.column_name
);
GO
