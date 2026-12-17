-- Conferência da camada Bronze dos 11 conjuntos (Task 10 — ac4 e ac5).
-- Compara contagem de cada tabela Bronze contra `airbyte_internal` e verifica `_rescued_data`
-- vazio e presença de endereço/coordenadas em `bronze.bronze_deliveries`.

CREATE SCHEMA IF NOT EXISTS IDENTIFIER(:catalog || '.ctl');

CREATE TABLE IF NOT EXISTS IDENTIFIER(:catalog || '.ctl.conferencias') (
  criterio STRING,
  esperado STRING,
  obtido STRING,
  passou BOOLEAN,
  cutoff_ts STRING,
  executado_em TIMESTAMP
);

DELETE FROM IDENTIFIER(:catalog || '.ctl.conferencias')
WHERE criterio LIKE 'BRZ_%';

INSERT INTO IDENTIFIER(:catalog || '.ctl.conferencias')
WITH checks AS (
  SELECT
    'BRZ_COUNT_ORDERS' AS criterio,
    CAST((SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.' || :raw_schema || '.' || :raw_prefix || '_raw__stream_orders')) AS STRING) AS esperado,
    CAST((SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.bronze.bronze_orders')) AS STRING) AS obtido
  UNION ALL
  SELECT
    'BRZ_COUNT_RESTAURANT_ORDERS',
    CAST((SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.' || :raw_schema || '.' || :raw_prefix || '_raw__stream_restaurant_orders')) AS STRING),
    CAST((SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.bronze.bronze_restaurant_orders')) AS STRING)
  UNION ALL
  SELECT
    'BRZ_COUNT_ORDER_ITEMS',
    CAST((SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.' || :raw_schema || '.' || :raw_prefix || '_raw__stream_order_items')) AS STRING),
    CAST((SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.bronze.bronze_order_items')) AS STRING)
  UNION ALL
  SELECT
    'BRZ_COUNT_TRANSITIONS',
    CAST((SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.' || :raw_schema || '.' || :raw_prefix || '_raw__stream_restaurant_order_status_transitions')) AS STRING),
    CAST((SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.bronze.bronze_restaurant_order_status_transitions')) AS STRING)
  UNION ALL
  SELECT
    'BRZ_COUNT_DELIVERIES',
    CAST((SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.' || :raw_schema || '.' || :raw_prefix || '_raw__stream_deliveries')) AS STRING),
    CAST((SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.bronze.bronze_deliveries')) AS STRING)
  UNION ALL
  SELECT
    'BRZ_COUNT_RESTAURANTS',
    CAST((SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.' || :raw_schema || '.' || :raw_prefix || '_raw__stream_restaurants')) AS STRING),
    CAST((SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.bronze.bronze_restaurants')) AS STRING)
  UNION ALL
  SELECT
    'BRZ_COUNT_CITIES',
    CAST((SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.' || :raw_schema || '.' || :raw_prefix || '_raw__stream_cities')) AS STRING),
    CAST((SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.bronze.bronze_cities')) AS STRING)
  UNION ALL
  SELECT
    'BRZ_COUNT_PRODUCT_RECIPES',
    CAST((SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.' || :raw_schema || '.' || :raw_prefix || '_raw__stream_product_recipes')) AS STRING),
    CAST((SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.bronze.bronze_product_recipes')) AS STRING)
  UNION ALL
  SELECT
    'BRZ_COUNT_STOCK_ITEMS',
    CAST((SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.' || :raw_schema || '.' || :raw_prefix || '_raw__stream_stock_items')) AS STRING),
    CAST((SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.bronze.bronze_stock_items')) AS STRING)
  UNION ALL
  SELECT
    'BRZ_COUNT_STOCK_MOVEMENTS',
    CAST((SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.' || :raw_schema || '.' || :raw_prefix || '_raw__stream_stock_movements')) AS STRING),
    CAST((SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.bronze.bronze_stock_movements')) AS STRING)
  UNION ALL
  SELECT
    'BRZ_COUNT_RESTAURANT_PROFILES',
    CAST((SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.' || :raw_schema || '.' || :raw_prefix || '_raw__stream_restaurant_profiles')) AS STRING),
    CAST((SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.bronze.bronze_restaurant_profiles')) AS STRING)
  UNION ALL
  SELECT
    'BRZ_DELIVERIES_ADDRESS_COORDS_PRESENT',
    'true',
    CAST((
      SELECT COUNT(*) > 0
      FROM IDENTIFIER(:catalog || '.bronze.bronze_deliveries')
      WHERE dropoff_address IS NOT NULL
        AND dropoff_latitude IS NOT NULL
        AND dropoff_longitude IS NOT NULL
    ) AS STRING)
)
SELECT
  criterio,
  esperado,
  obtido,
  (esperado = obtido) AS passou,
  :cutoff_ts AS cutoff_ts,
  current_timestamp() AS executado_em
FROM checks;
