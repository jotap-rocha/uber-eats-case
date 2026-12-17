-- Conferência consolidada do Job `lakehouse_run` (Tasks 10 a 17).
-- Executa todas as verificações em `${catalog}.ctl.conferencias`:
--   1. Bronze (Task 10 ac4/ac5): contagens vs landing + endereço/coordenadas em deliveries
--   2. Silver base (Task 11 ac5): unicidade por chave e contagem igual à Bronze
--   3. Silver causa/cascata/entrega falhada (Task 12 ac3-ac5)
--   4. Silver janelas/status (Task 13 ac1/ac3): 1..2 janelas, contagem sem_janela e A8 (42 casos)
--   5. Gold G1 (Task 14 ac2-ac6): A1, A2 (IS NOT DISTINCT FROM), A3, A4, A5
--   6. Gold G2 (Task 16 ac6): A6 (p_valor_ano tol <= 1e-9, acima_do_acaso_ano)
--   7. Gold G3 (Task 15 ac1/ac3): premissa do saldo + A7 (rupturas e reposição)

CREATE SCHEMA IF NOT EXISTS IDENTIFIER(:catalog || '.ctl');

CREATE TABLE IF NOT EXISTS IDENTIFIER(:catalog || '.ctl.conferencias') (
  run_id STRING,
  executado_em TIMESTAMP,
  etapa STRING,
  check_nome STRING,
  esperado STRING,
  obtido STRING,
  passou BOOLEAN,
  detalhe STRING
) USING DELTA;

DELETE FROM IDENTIFIER(:catalog || '.ctl.conferencias')
WHERE run_id = 'all_checks';

-- 1. BRONZE (Task 10 ac4/ac5)
INSERT INTO IDENTIFIER(:catalog || '.ctl.conferencias')
WITH bronze_counts AS (
  SELECT 'orders' AS tbl, (SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.bronze.bronze_orders')) AS b_cnt, (SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.' || :raw_schema || '.' || :raw_prefix || '_raw__stream_orders')) AS r_cnt
  UNION ALL SELECT 'restaurant_orders', (SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.bronze.bronze_restaurant_orders')), (SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.' || :raw_schema || '.' || :raw_prefix || '_raw__stream_restaurant_orders'))
  UNION ALL SELECT 'order_items', (SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.bronze.bronze_order_items')), (SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.' || :raw_schema || '.' || :raw_prefix || '_raw__stream_order_items'))
  UNION ALL SELECT 'restaurant_order_status_transitions', (SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.bronze.bronze_restaurant_order_status_transitions')), (SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.' || :raw_schema || '.' || :raw_prefix || '_raw__stream_restaurant_order_status_transitions'))
  UNION ALL SELECT 'deliveries', (SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.bronze.bronze_deliveries')), (SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.' || :raw_schema || '.' || :raw_prefix || '_raw__stream_deliveries'))
  UNION ALL SELECT 'restaurants', (SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.bronze.bronze_restaurants')), (SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.' || :raw_schema || '.' || :raw_prefix || '_raw__stream_restaurants'))
  UNION ALL SELECT 'cities', (SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.bronze.bronze_cities')), (SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.' || :raw_schema || '.' || :raw_prefix || '_raw__stream_cities'))
  UNION ALL SELECT 'product_recipes', (SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.bronze.bronze_product_recipes')), (SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.' || :raw_schema || '.' || :raw_prefix || '_raw__stream_product_recipes'))
  UNION ALL SELECT 'stock_items', (SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.bronze.bronze_stock_items')), (SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.' || :raw_schema || '.' || :raw_prefix || '_raw__stream_stock_items'))
  UNION ALL SELECT 'stock_movements', (SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.bronze.bronze_stock_movements')), (SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.' || :raw_schema || '.' || :raw_prefix || '_raw__stream_stock_movements'))
  UNION ALL SELECT 'restaurant_profiles', (SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.bronze.bronze_restaurant_profiles')), (SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.' || :raw_schema || '.' || :raw_prefix || '_raw__stream_restaurant_profiles'))
)
SELECT
  'all_checks' AS run_id,
  current_timestamp() AS executado_em,
  'bronze' AS etapa,
  CONCAT('contagem_bronze_', tbl) AS check_nome,
  CAST(r_cnt AS STRING) AS esperado,
  CAST(b_cnt AS STRING) AS obtido,
  (b_cnt = r_cnt) AS passou,
  'Task 10 ac4: contagem Bronze igual à landing' AS detalhe
FROM bronze_counts
UNION ALL
SELECT
  'all_checks',
  current_timestamp(),
  'bronze',
  'deliveries_endereco_e_coordenadas_presentes',
  'total > 0 e nulos = 0',
  CONCAT('total=', COUNT(*), ',nulos=', SUM(CASE WHEN dropoff_address IS NULL OR dropoff_latitude IS NULL OR dropoff_longitude IS NULL THEN 1 ELSE 0 END)),
  (COUNT(*) > 0 AND SUM(CASE WHEN dropoff_address IS NULL OR dropoff_latitude IS NULL OR dropoff_longitude IS NULL THEN 1 ELSE 0 END) = 0),
  'Task 10 ac5: endereço e coordenadas de deliveries permanecem na Bronze'
FROM IDENTIFIER(:catalog || '.bronze.bronze_deliveries');

-- 2. SILVER BASE (Task 11 ac5)
INSERT INTO IDENTIFIER(:catalog || '.ctl.conferencias')
WITH silver_checks AS (
  SELECT 'silver_orders' AS tbl, COUNT(*) AS n_rows, COUNT(DISTINCT order_id) AS n_pk, (SELECT COUNT(DISTINCT order_id) FROM IDENTIFIER(:catalog || '.bronze.bronze_orders') WHERE cdc_operation <> 'd') AS bronze_pk FROM IDENTIFIER(:catalog || '.silver.silver_orders')
  UNION ALL SELECT 'silver_restaurant_orders', COUNT(*), COUNT(DISTINCT restaurant_order_id), (SELECT COUNT(DISTINCT restaurant_order_id) FROM IDENTIFIER(:catalog || '.bronze.bronze_restaurant_orders') WHERE cdc_operation <> 'd') FROM IDENTIFIER(:catalog || '.silver.silver_restaurant_orders')
  UNION ALL SELECT 'silver_order_items', COUNT(*), COUNT(DISTINCT CONCAT(restaurant_order_id, ':', line_number)), (SELECT COUNT(DISTINCT CONCAT(restaurant_order_id, ':', line_number)) FROM IDENTIFIER(:catalog || '.bronze.bronze_order_items') WHERE cdc_operation <> 'd') FROM IDENTIFIER(:catalog || '.silver.silver_order_items')
  UNION ALL SELECT 'silver_restaurant_order_status_transitions', COUNT(*), COUNT(DISTINCT CONCAT(restaurant_order_id, ':', sequence_number)), (SELECT COUNT(DISTINCT CONCAT(restaurant_order_id, ':', sequence_number)) FROM IDENTIFIER(:catalog || '.bronze.bronze_restaurant_order_status_transitions') WHERE cdc_operation <> 'd') FROM IDENTIFIER(:catalog || '.silver.silver_restaurant_order_status_transitions')
  UNION ALL SELECT 'silver_deliveries', COUNT(*), COUNT(DISTINCT delivery_id), (SELECT COUNT(DISTINCT delivery_id) FROM IDENTIFIER(:catalog || '.bronze.bronze_deliveries') WHERE cdc_operation <> 'd') FROM IDENTIFIER(:catalog || '.silver.silver_deliveries')
  UNION ALL SELECT 'silver_restaurants', COUNT(*), COUNT(DISTINCT restaurant_id), (SELECT COUNT(DISTINCT restaurant_id) FROM IDENTIFIER(:catalog || '.bronze.bronze_restaurants') WHERE cdc_operation <> 'd') FROM IDENTIFIER(:catalog || '.silver.silver_restaurants')
  UNION ALL SELECT 'silver_cities', COUNT(*), COUNT(DISTINCT city_id), (SELECT COUNT(DISTINCT city_id) FROM IDENTIFIER(:catalog || '.bronze.bronze_cities') WHERE cdc_operation <> 'd') FROM IDENTIFIER(:catalog || '.silver.silver_cities')
  UNION ALL SELECT 'silver_product_recipes', COUNT(*), COUNT(DISTINCT CONCAT(product_id, ':', stock_item_id)), (SELECT COUNT(DISTINCT CONCAT(product_id, ':', stock_item_id)) FROM IDENTIFIER(:catalog || '.bronze.bronze_product_recipes') WHERE cdc_operation <> 'd') FROM IDENTIFIER(:catalog || '.silver.silver_product_recipes')
  UNION ALL SELECT 'silver_stock_items', COUNT(*), COUNT(DISTINCT stock_item_id), (SELECT COUNT(DISTINCT stock_item_id) FROM IDENTIFIER(:catalog || '.bronze.bronze_stock_items') WHERE cdc_operation <> 'd') FROM IDENTIFIER(:catalog || '.silver.silver_stock_items')
  UNION ALL SELECT 'silver_stock_movements', COUNT(*), COUNT(DISTINCT stock_movement_id), (SELECT COUNT(DISTINCT stock_movement_id) FROM IDENTIFIER(:catalog || '.bronze.bronze_stock_movements') WHERE cdc_operation <> 'd') FROM IDENTIFIER(:catalog || '.silver.silver_stock_movements')
  UNION ALL SELECT 'silver_restaurant_profiles', COUNT(*), COUNT(DISTINCT CONCAT(restaurant_id, ':', window_number)),
    (SELECT COUNT(*) FROM (
      SELECT _id, posexplode(service_windows) FROM (
        SELECT _id, service_windows, ROW_NUMBER() OVER (PARTITION BY _id ORDER BY cdc_sequence DESC, cdc_commit_ts DESC, _ingested_at DESC) AS rn
        FROM IDENTIFIER(:catalog || '.bronze.bronze_restaurant_profiles') WHERE cdc_operation <> 'd'
      ) t WHERE rn = 1
    ) e)
  FROM IDENTIFIER(:catalog || '.silver.silver_restaurant_profiles')
)
SELECT
  'all_checks',
  current_timestamp(),
  'silver_base',
  CONCAT('unicidade_e_contagem_', tbl),
  CONCAT('rows=pk=bronze_pk(', bronze_pk, ')'),
  CONCAT('rows=', n_rows, ',pk=', n_pk),
  (n_rows = n_pk AND n_pk = bronze_pk),
  'Task 11 ac5: zero duplicatas e contagem igual às chaves distintas da Bronze'
FROM silver_checks;

-- 3. SILVER CAUSA, CASCATA, JANELAS E A8 (Tasks 12 e 13)
INSERT INTO IDENTIFIER(:catalog || '.ctl.conferencias')
SELECT 'all_checks', current_timestamp(), 'silver_causa', 'perdidos_sem_causa_mapeada', '0', CAST(COUNT(*) AS STRING), (COUNT(*) = 0), 'Task 12 ac4: todo perdido tem causa em ctl.motivo_causa'
FROM IDENTIFIER(:catalog || '.silver.silver_atendimentos_causa') WHERE is_lost = true AND (causa IS NULL OR responsavel IS NULL OR controlavel IS NULL)
UNION ALL
SELECT 'all_checks', current_timestamp(), 'silver_causa', 'cascata_sem_causa_valida', '0', CAST(COUNT(*) AS STRING), (COUNT(*) = 0), 'Task 12 ac4: zero cascatas sem causa válida'
FROM IDENTIFIER(:catalog || '.silver.silver_atendimentos_causa') WHERE is_cascata = true AND (effective_reason IS NULL OR effective_reason = 'other_restaurant_dropped' OR causa IS NULL)
UNION ALL
SELECT 'all_checks', current_timestamp(), 'silver_causa', 'entrega_falhada_somente_retirados', '0', CAST(COUNT(*) AS STRING), (COUNT(*) = 0), 'Task 12 ac5: somente picked_up vira entrega falhada'
FROM IDENTIFIER(:catalog || '.silver.silver_atendimentos_causa') WHERE is_entrega_falhada = true AND status <> 'picked_up'
UNION ALL
SELECT 'all_checks', current_timestamp(), 'silver_janelas', 'restaurantes_com_1_a_2_janelas', '0 fora de [1,2]', CAST(COUNT(*) AS STRING), (COUNT(*) = 0), 'Task 13 ac1: 1 a 2 janelas por restaurante'
FROM (SELECT restaurant_id FROM IDENTIFIER(:catalog || '.silver.silver_restaurant_profiles') GROUP BY restaurant_id HAVING COUNT(*) NOT BETWEEN 1 AND 2) t
UNION ALL
SELECT 'all_checks', current_timestamp(), 'silver_janelas', 'contagem_sem_janela_registrada', 'contagem >= 0', CAST(COUNT(*) AS STRING), true, 'Task 13 ac1: sem_janela contado à parte'
FROM IDENTIFIER(:catalog || '.silver.silver_atendimentos_janela') WHERE posicao_janela = 'sem_janela'
UNION ALL
SELECT 'all_checks', current_timestamp(), 'silver_status_intervalos', 'A8_amostra_fixa_42_casos', '0 divergencias', CAST(COUNT(*) AS STRING), (COUNT(*) = 0), 'Task 13 ac3: A8 — zero divergências na amostra fixa de 42 entradas'
FROM (
  SELECT
    CAST(s.restaurant_order_id AS BIGINT) AS ro_id,
    NULLIF(s.expected_status, '') AS expected_status,
    si.status AS actual_status
  FROM IDENTIFIER(:catalog || '.ctl.ref_a8_amostra_fixa') AS s
  LEFT JOIN IDENTIFIER(:catalog || '.silver.silver_status_intervalos') AS si
    ON si.restaurant_order_id = CAST(s.restaurant_order_id AS BIGINT)
   AND CAST(s.query_ts AS TIMESTAMP_NTZ) >= si.valid_from
   AND (si.valid_to IS NULL OR CAST(s.query_ts AS TIMESTAMP_NTZ) < si.valid_to)
) a8
WHERE actual_status IS DISTINCT FROM expected_status;

-- 4. GOLD G1: A1, A2, A3, A4, A5 (Task 14)
INSERT INTO IDENTIFIER(:catalog || '.ctl.conferencias')
WITH a1_diff AS (
  SELECT COUNT(*) AS n_divergencias
  FROM IDENTIFIER(:catalog || '.gold.gold_atendimentos_perdidos') AS g
  FULL OUTER JOIN IDENTIFIER(:catalog || '.ctl.ref_g1_atendimentos') AS r
    ON g.restaurant_order_id = CAST(r.restaurant_order_id AS BIGINT)
  WHERE g.restaurant_order_id IS NULL
     OR r.restaurant_order_id IS NULL
     OR g.valor_itens IS DISTINCT FROM CAST(r.valor_itens AS DECIMAL(12, 2))
     OR DATE_FORMAT(g.terminal_at, 'yyyy-MM-dd HH:mm:ss') IS DISTINCT FROM r.terminal_at
     OR g.status IS DISTINCT FROM r.status
     OR g.is_lost IS DISTINCT FROM CAST(r.is_lost AS BOOLEAN)
),
g1_a2 AS (
  SELECT
    ano_mes,
    city_id,
    causa,
    CAST(SUM(valor_itens) AS DECIMAL(18, 2)) AS receita_pedida,
    CAST(SUM(CASE WHEN is_lost THEN valor_itens ELSE CAST(0.00 AS DECIMAL(12, 2)) END) AS DECIMAL(18, 2)) AS receita_perdida
  FROM IDENTIFIER(:catalog || '.gold.gold_atendimentos_perdidos')
  GROUP BY ano_mes, city_id, causa
),
a2_diff AS (
  SELECT COUNT(*) AS n_divergencias
  FROM g1_a2 AS g
  FULL OUTER JOIN IDENTIFIER(:catalog || '.ctl.ref_a2_receita_mes_cidade_causa') AS r
    ON g.ano_mes IS NOT DISTINCT FROM r.ano_mes
   AND g.city_id IS NOT DISTINCT FROM CAST(r.city_id AS INT)
   AND g.causa IS NOT DISTINCT FROM NULLIF(r.causa, '')
  WHERE g.receita_pedida IS DISTINCT FROM CAST(r.receita_pedida AS DECIMAL(18, 2))
     OR g.receita_perdida IS DISTINCT FROM CAST(r.receita_perdida AS DECIMAL(18, 2))
),
a3_diff AS (
  SELECT COUNT(*) AS n_divergencias
  FROM IDENTIFIER(:catalog || '.gold.gold_atendimentos_perdidos') AS g
  INNER JOIN IDENTIFIER(:catalog || '.ctl.ref_g1_atendimentos') AS r
    ON g.restaurant_order_id = CAST(r.restaurant_order_id AS BIGINT)
  WHERE g.is_lost = true
    AND (
      g.causa IS DISTINCT FROM NULLIF(r.causa, '')
      OR g.responsavel IS DISTINCT FROM NULLIF(r.responsavel, '')
      OR g.effective_reason IS DISTINCT FROM NULLIF(r.effective_reason, '')
    )
),
g1_a4 AS (
  SELECT
    ano_mes,
    CAST(SUM(CASE WHEN is_lost THEN valor_itens ELSE CAST(0.00 AS DECIMAL(12, 2)) END) AS DECIMAL(18, 2)) AS perda_total,
    CAST(SUM(CASE WHEN is_lost AND controlavel = true THEN valor_itens ELSE CAST(0.00 AS DECIMAL(12, 2)) END) AS DECIMAL(18, 2)) AS perda_controlavel,
    CAST(SUM(CASE WHEN is_lost AND controlavel = false THEN valor_itens ELSE CAST(0.00 AS DECIMAL(12, 2)) END) AS DECIMAL(18, 2)) AS perda_cliente
  FROM IDENTIFIER(:catalog || '.gold.gold_atendimentos_perdidos')
  GROUP BY ano_mes
),
a4_diff AS (
  SELECT COUNT(*) AS n_divergencias
  FROM g1_a4 AS g
  FULL OUTER JOIN IDENTIFIER(:catalog || '.ctl.ref_a4_perda_controlavel_mes') AS r
    ON g.ano_mes = r.ano_mes
  WHERE (g.perda_controlavel + g.perda_cliente) IS DISTINCT FROM g.perda_total
     OR g.perda_controlavel IS DISTINCT FROM CAST(r.perda_controlavel AS DECIMAL(18, 2))
     OR g.perda_cliente IS DISTINCT FROM CAST(r.perda_cliente AS DECIMAL(18, 2))
),
a5_diff AS (
  SELECT COUNT(*) AS n_divergencias
  FROM IDENTIFIER(:catalog || '.gold.gold_atendimentos_perdidos') AS g
  FULL OUTER JOIN IDENTIFIER(:catalog || '.ctl.ref_a5_posicao_janela') AS r
    ON g.restaurant_order_id = CAST(r.restaurant_order_id AS BIGINT)
  WHERE g.posicao_janela IS DISTINCT FROM r.posicao_janela
     OR g.minutos_ate_fim_janela IS DISTINCT FROM CAST(NULLIF(r.minutos_ate_fim_janela, '') AS INT)
     OR g.minutos_ate_proxima_janela IS DISTINCT FROM CAST(NULLIF(r.minutos_ate_proxima_janela, '') AS INT)
)
SELECT 'all_checks', current_timestamp(), 'gold_g1', 'A1_chaves_valor_horario_status', '0 divergencias', CAST(n_divergencias AS STRING), (n_divergencias = 0), 'Task 14 ac2: A1' FROM a1_diff
UNION ALL SELECT 'all_checks', current_timestamp(), 'gold_g1', 'A2_receita_mes_cidade_causa', '0 divergencias (R$ 0,00)', CAST(n_divergencias AS STRING), (n_divergencias = 0), 'Task 14 ac3: A2' FROM a2_diff
UNION ALL SELECT 'all_checks', current_timestamp(), 'gold_g1', 'A3_causa_responsavel_cascata', '0 divergencias', CAST(n_divergencias AS STRING), (n_divergencias = 0), 'Task 14 ac4: A3' FROM a3_diff
UNION ALL SELECT 'all_checks', current_timestamp(), 'gold_g1', 'A4_controlavel_vs_cliente_mes', '0 divergencias (R$ 0,00)', CAST(n_divergencias AS STRING), (n_divergencias = 0), 'Task 14 ac5: A4' FROM a4_diff
UNION ALL SELECT 'all_checks', current_timestamp(), 'gold_g1', 'A5_posicao_janela', '0 divergencias', CAST(n_divergencias AS STRING), (n_divergencias = 0), 'Task 14 ac6: A5' FROM a5_diff;

-- 5. GOLD G2 (A6) e GOLD G3 (premissa saldo + A7) (Tasks 15 e 16)
INSERT INTO IDENTIFIER(:catalog || '.ctl.conferencias')
WITH a6_diff AS (
  SELECT COUNT(*) AS n_divergencias
  FROM IDENTIFIER(:catalog || '.gold.gold_restaurantes_perda_mensal') AS g
  FULL OUTER JOIN IDENTIFIER(:catalog || '.ctl.ref_g2_restaurantes_mes') AS r
    ON g.restaurant_id = CAST(r.restaurant_id AS BIGINT)
   AND g.ano_mes = r.ano_mes
  WHERE g.restaurant_id IS NULL
     OR r.restaurant_id IS NULL
     OR g.qtd_atendimentos IS DISTINCT FROM CAST(r.qtd_atendimentos AS BIGINT)
     OR g.qtd_perdidos_restaurante IS DISTINCT FROM CAST(r.qtd_perdidos_restaurante AS BIGINT)
     OR g.receita_pedida IS DISTINCT FROM CAST(r.receita_pedida AS DECIMAL(18, 2))
     OR g.receita_perdida_restaurante IS DISTINCT FROM CAST(r.receita_perdida_restaurante AS DECIMAL(18, 2))
     OR ABS(g.p_valor_ano - CAST(r.p_valor_ano AS DOUBLE)) > 1e-9
     OR g.acima_do_acaso_ano IS DISTINCT FROM CAST(r.acima_do_acaso_ano AS BOOLEAN)
),
marcados AS (
  SELECT COUNT(DISTINCT restaurant_id) AS n_marcados
  FROM IDENTIFIER(:catalog || '.gold.gold_restaurantes_perda_mensal')
  WHERE acima_do_acaso_ano = true
),
saldo_reconstruido AS (
  SELECT stock_item_id, CAST(SUM(CASE WHEN movement_type = 'restock' THEN quantity ELSE -quantity END) AS DECIMAL(14, 3)) AS saldo_calc
  FROM IDENTIFIER(:catalog || '.silver.silver_stock_movements')
  GROUP BY stock_item_id
),
premissa_diff AS (
  SELECT COUNT(*) AS n_divergencias
  FROM IDENTIFIER(:catalog || '.silver.silver_stock_items') AS si
  LEFT JOIN saldo_reconstruido AS sr ON sr.stock_item_id = si.stock_item_id
  WHERE CAST(si.quantity_on_hand AS DECIMAL(14, 3)) IS DISTINCT FROM CAST(
    CASE WHEN sr.saldo_calc IS NOT NULL THEN sr.saldo_calc ELSE CAST(0.000 AS DECIMAL(14, 3)) END AS DECIMAL(14, 3)
  )
),
a7_diff AS (
  SELECT COUNT(*) AS n_divergencias
  FROM IDENTIFIER(:catalog || '.gold.gold_rupturas_estoque') AS g
  FULL OUTER JOIN IDENTIFIER(:catalog || '.ctl.ref_g3_rupturas') AS r
    ON g.restaurant_order_id = CAST(r.restaurant_order_id AS BIGINT)
   AND g.stock_item_id = CAST(r.stock_item_id AS BIGINT)
  WHERE g.restaurant_order_id IS NULL
     OR r.restaurant_order_id IS NULL
     OR g.saldo_disponivel IS DISTINCT FROM CAST(r.saldo_disponivel AS DECIMAL(14, 3))
     OR g.necessario IS DISTINCT FROM CAST(r.necessario AS DECIMAL(14, 3))
     OR g.minutos_ate_reposicao IS DISTINCT FROM CAST(NULLIF(r.minutos_ate_reposicao, '') AS DECIMAL(12, 2))
)
SELECT 'all_checks', current_timestamp(), 'gold_g2', 'A6_marca_binomial_bonferroni', '0 divergencias (tol <= 1e-9)', CAST(n_divergencias AS STRING), (n_divergencias = 0), 'Task 16 ac6: A6' FROM a6_diff
UNION ALL SELECT 'all_checks', current_timestamp(), 'gold_g2', 'A6_contagem_restaurantes_marcados', 'contagem >= 0 (0 valido)', CAST(n_marcados AS STRING), true, 'Task 16 ac6: contagem de marcados' FROM marcados
UNION ALL SELECT 'all_checks', current_timestamp(), 'gold_g3', 'premissa_saldo_reconstruido', '0 divergencias', CAST(n_divergencias AS STRING), (n_divergencias = 0), 'Task 15 ac1: saldo reconstruído == quantity_on_hand' FROM premissa_diff
UNION ALL SELECT 'all_checks', current_timestamp(), 'gold_g3', 'A7_rupturas_e_reposicao', '0 divergencias', CAST(n_divergencias AS STRING), (n_divergencias = 0), 'Task 15 ac3: A7' FROM a7_diff;
