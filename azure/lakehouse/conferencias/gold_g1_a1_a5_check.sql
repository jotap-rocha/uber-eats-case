-- Conferências da Task 14 (ac2 a ac6): A1, A2, A3, A4 e A5 sobre `gold.gold_atendimentos_perdidos`
-- comparadas contra as tabelas congeladas de referência em `${catalog}.ctl.ref_*`.
-- Grava resultados agregados em `${catalog}.ctl.conferencias`.

INSERT INTO ${catalog}.ctl.conferencias
-- A1: chaves faltando/duplicadas e divergências de valor, horário e status linha a linha
WITH a1_diff AS (
  SELECT
    COUNT(*) AS n_divergencias
  FROM ${catalog}.gold.gold_atendimentos_perdidos AS g
  FULL OUTER JOIN ${catalog}.ctl.ref_g1_atendimentos AS r
    ON g.restaurant_order_id = r.restaurant_order_id
  WHERE g.restaurant_order_id IS NULL
     OR r.restaurant_order_id IS NULL
     OR g.valor_itens IS DISTINCT FROM CAST(r.valor_itens AS DECIMAL(12, 2))
     OR DATE_FORMAT(g.terminal_at, 'yyyy-MM-dd HH:mm:ss') IS DISTINCT FROM r.terminal_at
     OR g.status IS DISTINCT FROM r.status
     OR g.is_lost IS DISTINCT FROM CAST(r.is_lost AS BOOLEAN)
),
-- A2: receita pedida e perdida por mês, cidade e causa (junção IS NOT DISTINCT FROM)
g1_a2 AS (
  SELECT
    ano_mes,
    city_id,
    causa,
    CAST(SUM(valor_itens) AS DECIMAL(18, 2)) AS receita_pedida,
    CAST(SUM(CASE WHEN is_lost THEN valor_itens ELSE CAST(0.00 AS DECIMAL(12, 2)) END) AS DECIMAL(18, 2)) AS receita_perdida
  FROM ${catalog}.gold.gold_atendimentos_perdidos
  GROUP BY ano_mes, city_id, causa
),
a2_diff AS (
  SELECT
    COUNT(*) AS n_divergencias
  FROM g1_a2 AS g
  FULL OUTER JOIN ${catalog}.ctl.ref_a2_receita_mes_cidade_causa AS r
    ON g.ano_mes IS NOT DISTINCT FROM r.ano_mes
   AND g.city_id IS NOT DISTINCT FROM CAST(r.city_id AS INT)
   AND g.causa IS NOT DISTINCT FROM NULLIF(r.causa, '')
  WHERE g.receita_pedida IS DISTINCT FROM CAST(r.receita_pedida AS DECIMAL(18, 2))
     OR g.receita_perdida IS DISTINCT FROM CAST(r.receita_perdida AS DECIMAL(18, 2))
),
-- A3: causa e responsável corretos por atendimento (100% dos perdidos e das cascatas)
a3_diff AS (
  SELECT
    COUNT(*) AS n_divergencias
  FROM ${catalog}.gold.gold_atendimentos_perdidos AS g
  INNER JOIN ${catalog}.ctl.ref_g1_atendimentos AS r
    ON g.restaurant_order_id = r.restaurant_order_id
  WHERE g.is_lost = true
    AND (
      g.causa IS DISTINCT FROM NULLIF(r.causa, '')
      OR g.responsavel IS DISTINCT FROM NULLIF(r.responsavel, '')
      OR g.effective_reason IS DISTINCT FROM NULLIF(r.effective_reason, '')
    )
),
-- A4: classe exclusiva/exaustiva por mês (perda controlável + perda cliente = perda total; diff R$ 0,00)
g1_a4 AS (
  SELECT
    ano_mes,
    CAST(SUM(CASE WHEN is_lost THEN valor_itens ELSE CAST(0.00 AS DECIMAL(12, 2)) END) AS DECIMAL(18, 2)) AS perda_total,
    CAST(SUM(CASE WHEN is_lost AND controlavel = true THEN valor_itens ELSE CAST(0.00 AS DECIMAL(12, 2)) END) AS DECIMAL(18, 2)) AS perda_controlavel,
    CAST(SUM(CASE WHEN is_lost AND controlavel = false THEN valor_itens ELSE CAST(0.00 AS DECIMAL(12, 2)) END) AS DECIMAL(18, 2)) AS perda_cliente
  FROM ${catalog}.gold.gold_atendimentos_perdidos
  GROUP BY ano_mes
),
a4_diff AS (
  SELECT
    COUNT(*) AS n_divergencias
  FROM g1_a4 AS g
  FULL OUTER JOIN ${catalog}.ctl.ref_a4_perda_controlavel_mes AS r
    ON g.ano_mes = r.ano_mes
  WHERE (g.perda_controlavel + g.perda_cliente) IS DISTINCT FROM g.perda_total
     OR g.perda_controlavel IS DISTINCT FROM CAST(r.perda_controlavel AS DECIMAL(18, 2))
     OR g.perda_cliente IS DISTINCT FROM CAST(r.perda_cliente AS DECIMAL(18, 2))
),
-- A5: posição na janela por atendimento igual à referência; sem_janela contado à parte
a5_diff AS (
  SELECT
    COUNT(*) AS n_divergencias
  FROM ${catalog}.gold.gold_atendimentos_perdidos AS g
  FULL OUTER JOIN ${catalog}.ctl.ref_a5_posicao_janela AS r
    ON g.restaurant_order_id = r.restaurant_order_id
  WHERE g.posicao_janela IS DISTINCT FROM r.posicao_janela
     OR g.minutos_ate_fim_janela IS DISTINCT FROM CAST(NULLIF(r.minutos_ate_fim_janela, '') AS INT)
     OR g.minutos_ate_proxima_janela IS DISTINCT FROM CAST(NULLIF(r.minutos_ate_proxima_janela, '') AS INT)
)
SELECT
  'gold_g1_a1_a5_check' AS run_id,
  current_timestamp() AS executado_em,
  'gold_g1' AS etapa,
  'A1_chaves_valor_horario_status' AS check_nome,
  '0 divergencias' AS esperado,
  CAST(n_divergencias AS STRING) AS obtido,
  (n_divergencias = 0) AS passou,
  'Task 14 ac2: A1 — zero divergências de chave, valor, horário e status contra referência' AS detalhe
FROM a1_diff

UNION ALL

SELECT
  'gold_g1_a1_a5_check',
  current_timestamp(),
  'gold_g1',
  'A2_receita_mes_cidade_causa',
  '0 divergencias (R$ 0,00)',
  CAST(n_divergencias AS STRING),
  (n_divergencias = 0),
  'Task 14 ac3: A2 — receita pedida e perdida por mês/cidade/causa com IS NOT DISTINCT FROM'
FROM a2_diff

UNION ALL

SELECT
  'gold_g1_a1_a5_check',
  current_timestamp(),
  'gold_g1',
  'A3_causa_responsavel_cascata',
  '0 divergencias',
  CAST(n_divergencias AS STRING),
  (n_divergencias = 0),
  'Task 14 ac4: A3 — causa e responsável corretos em 100% dos perdidos e cascatas'
FROM a3_diff

UNION ALL

SELECT
  'gold_g1_a1_a5_check',
  current_timestamp(),
  'gold_g1',
  'A4_controlavel_vs_cliente_mes',
  '0 divergencias (R$ 0,00)',
  CAST(n_divergencias AS STRING),
  (n_divergencias = 0),
  'Task 14 ac5: A4 — classe exclusiva/exaustiva por mês igual à referência'
FROM a4_diff

UNION ALL

SELECT
  'gold_g1_a1_a5_check',
  current_timestamp(),
  'gold_g1',
  'A5_posicao_janela',
  '0 divergencias',
  CAST(n_divergencias AS STRING),
  (n_divergencias = 0),
  'Task 14 ac6: A5 — posição na janela e minutos iguais à referência congelada'
FROM a5_diff;
