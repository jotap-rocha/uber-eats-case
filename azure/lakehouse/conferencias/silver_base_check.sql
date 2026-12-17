-- Conferência da Task 11 (ac5): Silver base — unicidade por chave e contagem igual às chaves
-- distintas não deletadas da Bronze em todos os 11 conjuntos.
-- Executada como tarefa SQL do Job `lakehouse_run_dsv` gravando em ${catalog}.ctl.conferencias.

CREATE SCHEMA IF NOT EXISTS ${catalog}.ctl;

CREATE TABLE IF NOT EXISTS ${catalog}.ctl.conferencias (
  run_id STRING,
  executado_em TIMESTAMP,
  etapa STRING,
  check_nome STRING,
  esperado STRING,
  obtido STRING,
  passou BOOLEAN,
  detalhe STRING
) USING DELTA;

INSERT INTO ${catalog}.ctl.conferencias
WITH silver_checks AS (
  SELECT 'silver_orders' AS tbl,
         COUNT(*) AS n_rows,
         COUNT(DISTINCT order_id) AS n_pk,
         (SELECT COUNT(DISTINCT order_id) FROM ${catalog}.bronze.bronze_orders WHERE cdc_operation <> 'd') AS bronze_pk
  FROM ${catalog}.silver.silver_orders
  UNION ALL
  SELECT 'silver_restaurant_orders',
         COUNT(*), COUNT(DISTINCT restaurant_order_id),
         (SELECT COUNT(DISTINCT restaurant_order_id) FROM ${catalog}.bronze.bronze_restaurant_orders WHERE cdc_operation <> 'd')
  FROM ${catalog}.silver.silver_restaurant_orders
  UNION ALL
  SELECT 'silver_order_items',
         COUNT(*), COUNT(DISTINCT CONCAT(restaurant_order_id, ':', line_number)),
         (SELECT COUNT(DISTINCT CONCAT(restaurant_order_id, ':', line_number)) FROM ${catalog}.bronze.bronze_order_items WHERE cdc_operation <> 'd')
  FROM ${catalog}.silver.silver_order_items
  UNION ALL
  SELECT 'silver_restaurant_order_status_transitions',
         COUNT(*), COUNT(DISTINCT CONCAT(restaurant_order_id, ':', sequence_number)),
         (SELECT COUNT(DISTINCT CONCAT(restaurant_order_id, ':', sequence_number)) FROM ${catalog}.bronze.bronze_restaurant_order_status_transitions WHERE cdc_operation <> 'd')
  FROM ${catalog}.silver.silver_restaurant_order_status_transitions
  UNION ALL
  SELECT 'silver_deliveries',
         COUNT(*), COUNT(DISTINCT delivery_id),
         (SELECT COUNT(DISTINCT delivery_id) FROM ${catalog}.bronze.bronze_deliveries WHERE cdc_operation <> 'd')
  FROM ${catalog}.silver.silver_deliveries
  UNION ALL
  SELECT 'silver_restaurants',
         COUNT(*), COUNT(DISTINCT restaurant_id),
         (SELECT COUNT(DISTINCT restaurant_id) FROM ${catalog}.bronze.bronze_restaurants WHERE cdc_operation <> 'd')
  FROM ${catalog}.silver.silver_restaurants
  UNION ALL
  SELECT 'silver_cities',
         COUNT(*), COUNT(DISTINCT city_id),
         (SELECT COUNT(DISTINCT city_id) FROM ${catalog}.bronze.bronze_cities WHERE cdc_operation <> 'd')
  FROM ${catalog}.silver.silver_cities
  UNION ALL
  SELECT 'silver_product_recipes',
         COUNT(*), COUNT(DISTINCT CONCAT(product_id, ':', stock_item_id)),
         (SELECT COUNT(DISTINCT CONCAT(product_id, ':', stock_item_id)) FROM ${catalog}.bronze.bronze_product_recipes WHERE cdc_operation <> 'd')
  FROM ${catalog}.silver.silver_product_recipes
  UNION ALL
  SELECT 'silver_stock_items',
         COUNT(*), COUNT(DISTINCT stock_item_id),
         (SELECT COUNT(DISTINCT stock_item_id) FROM ${catalog}.bronze.bronze_stock_items WHERE cdc_operation <> 'd')
  FROM ${catalog}.silver.silver_stock_items
  UNION ALL
  SELECT 'silver_stock_movements',
         COUNT(*), COUNT(DISTINCT stock_movement_id),
         (SELECT COUNT(DISTINCT stock_movement_id) FROM ${catalog}.bronze.bronze_stock_movements WHERE cdc_operation <> 'd')
  FROM ${catalog}.silver.silver_stock_movements
  UNION ALL
  SELECT 'silver_restaurant_profiles',
         COUNT(*), COUNT(DISTINCT CONCAT(restaurant_id, ':', window_number)),
         (SELECT COUNT(*) FROM (
            SELECT _id, posexplode(service_windows)
            FROM (
              SELECT _id, service_windows,
                     ROW_NUMBER() OVER (PARTITION BY _id ORDER BY cdc_sequence DESC, cdc_commit_ts DESC, _ingested_at DESC) AS rn
              FROM ${catalog}.bronze.bronze_restaurant_profiles
              WHERE cdc_operation <> 'd'
            ) t WHERE rn = 1
          ) e)
  FROM ${catalog}.silver.silver_restaurant_profiles
)
SELECT
  'silver_base_check' AS run_id,
  current_timestamp() AS executado_em,
  'silver_base' AS etapa,
  CONCAT('unicidade_e_contagem_', tbl) AS check_nome,
  CONCAT('rows=pk=bronze_pk(', bronze_pk, ')') AS esperado,
  CONCAT('rows=', n_rows, ',pk=', n_pk) AS obtido,
  (n_rows = n_pk AND n_pk = bronze_pk) AS passou,
  'Task 11 ac5: zero duplicatas e contagem igual às chaves distintas da Bronze' AS detalhe
FROM silver_checks;
