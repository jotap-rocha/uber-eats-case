-- Controle: ctl.deletes_ignorados (Task 11 ac3).
-- Captura registros com cdc_operation = 'd' das 8 tabelas não-histórico na v1.
-- Nenhum DELETE é aplicado na Silver v1; tabelas de histórico (order_items,
-- restaurant_order_status_transitions, stock_movements) derrubam a execução em vez de rotear para cá.

CREATE OR REFRESH STREAMING TABLE ctl.deletes_ignorados (
  source_table STRING,
  entity_key STRING,
  cdc_sequence DECIMAL(20, 0),
  cdc_commit_ts TIMESTAMP,
  cdc_source_system STRING,
  _ingested_at TIMESTAMP,
  _captured_at TIMESTAMP
)
COMMENT "Auditoria de DELETEs ignorados na Silver v1 (8 tabelas SCD1)";

CREATE FLOW ctl_del_orders AS INSERT INTO ctl.deletes_ignorados BY NAME
SELECT
  'orders' AS source_table,
  CAST(order_id AS STRING) AS entity_key,
  cdc_sequence,
  cdc_commit_ts,
  cdc_source_system,
  _ingested_at,
  current_timestamp() AS _captured_at
FROM STREAM(bronze.bronze_orders)
WHERE cdc_operation = 'd';

CREATE FLOW ctl_del_restaurant_orders AS INSERT INTO ctl.deletes_ignorados BY NAME
SELECT
  'restaurant_orders' AS source_table,
  CAST(restaurant_order_id AS STRING) AS entity_key,
  cdc_sequence,
  cdc_commit_ts,
  cdc_source_system,
  _ingested_at,
  current_timestamp() AS _captured_at
FROM STREAM(bronze.bronze_restaurant_orders)
WHERE cdc_operation = 'd';

CREATE FLOW ctl_del_deliveries AS INSERT INTO ctl.deletes_ignorados BY NAME
SELECT
  'deliveries' AS source_table,
  CAST(delivery_id AS STRING) AS entity_key,
  cdc_sequence,
  cdc_commit_ts,
  cdc_source_system,
  _ingested_at,
  current_timestamp() AS _captured_at
FROM STREAM(bronze.bronze_deliveries)
WHERE cdc_operation = 'd';

CREATE FLOW ctl_del_restaurants AS INSERT INTO ctl.deletes_ignorados BY NAME
SELECT
  'restaurants' AS source_table,
  CAST(restaurant_id AS STRING) AS entity_key,
  cdc_sequence,
  cdc_commit_ts,
  cdc_source_system,
  _ingested_at,
  current_timestamp() AS _captured_at
FROM STREAM(bronze.bronze_restaurants)
WHERE cdc_operation = 'd';

CREATE FLOW ctl_del_cities AS INSERT INTO ctl.deletes_ignorados BY NAME
SELECT
  'cities' AS source_table,
  CAST(city_id AS STRING) AS entity_key,
  cdc_sequence,
  cdc_commit_ts,
  cdc_source_system,
  _ingested_at,
  current_timestamp() AS _captured_at
FROM STREAM(bronze.bronze_cities)
WHERE cdc_operation = 'd';

CREATE FLOW ctl_del_product_recipes AS INSERT INTO ctl.deletes_ignorados BY NAME
SELECT
  'product_recipes' AS source_table,
  CONCAT(CAST(product_id AS STRING), ':', CAST(stock_item_id AS STRING)) AS entity_key,
  cdc_sequence,
  cdc_commit_ts,
  cdc_source_system,
  _ingested_at,
  current_timestamp() AS _captured_at
FROM STREAM(bronze.bronze_product_recipes)
WHERE cdc_operation = 'd';

CREATE FLOW ctl_del_stock_items AS INSERT INTO ctl.deletes_ignorados BY NAME
SELECT
  'stock_items' AS source_table,
  CAST(stock_item_id AS STRING) AS entity_key,
  cdc_sequence,
  cdc_commit_ts,
  cdc_source_system,
  _ingested_at,
  current_timestamp() AS _captured_at
FROM STREAM(bronze.bronze_stock_items)
WHERE cdc_operation = 'd';

CREATE FLOW ctl_del_restaurant_profiles AS INSERT INTO ctl.deletes_ignorados BY NAME
SELECT
  'restaurant_profiles' AS source_table,
  CAST(_id AS STRING) AS entity_key,
  cdc_sequence,
  cdc_commit_ts,
  cdc_source_system,
  _ingested_at,
  current_timestamp() AS _captured_at
FROM STREAM(bronze.bronze_restaurant_profiles)
WHERE cdc_operation = 'd';
