-- Silver: silver_atendimentos_janela (Task 13 ac1/ac4 — base de A5).
-- Calcula a posição de cada atendimento encerrado na janela diária do restaurante (MongoDB):
--   - início inclusivo (`start_min <= minute_of_day`), fim exclusivo (`minute_of_day < end_min`)
--   - `dentro` com `minutos_ate_fim_janela`
--   - `fora` com `minutos_ate_proxima_janela` (inclui virada de dia: 1440 - minute + start_min)
--   - `sem_janela` quando o restaurante não possui perfil/janela (aviso EXPECT sem descartar)
-- Fuso: `terminal_at` já é hora local de Brasília (`TIMESTAMP_NTZ`).

CREATE OR REFRESH MATERIALIZED VIEW silver.silver_atendimentos_janela (
  CONSTRAINT silver_aj_pk_not_null EXPECT (restaurant_order_id IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_aj_pos_valid EXPECT (
    posicao_janela IN ('dentro', 'fora', 'sem_janela')
  ) ON VIOLATION FAIL UPDATE,
  CONSTRAINT silver_aj_has_window EXPECT (posicao_janela <> 'sem_janela')
)
COMMENT "Silver: posição de cada atendimento encerrado na janela diária do restaurante (base A5)"
TBLPROPERTIES ('delta.feature.timestampNtz' = 'supported')
AS
-- 1. JANELAS DO RESTAURANTE EM MINUTOS DO DIA (0..1439)
WITH windows_min AS (
  SELECT
    restaurant_id,
    window_number,
    CAST(SPLIT(start_time, ':')[0] AS INT) * 60 + CAST(SPLIT(start_time, ':')[1] AS INT) AS start_min,
    CAST(SPLIT(end_time, ':')[0] AS INT) * 60 + CAST(SPLIT(end_time, ':')[1] AS INT) AS end_min
  FROM silver.silver_restaurant_profiles
),

-- 2. ATENDIMENTOS ENCERRADOS COM MINUTO DO DIA NO INSTANTE TERMINAL
atendimentos_min AS (
  SELECT
    restaurant_order_id,
    restaurant_id,
    terminal_at,
    HOUR(terminal_at) * 60 + MINUTE(terminal_at) AS minute_of_day
  FROM silver.silver_atendimentos_causa
  WHERE terminal_at IS NOT NULL
),

-- 3. CRUZAMENTO COM TODAS AS JANELAS DO RESTAURANTE
joined AS (
  SELECT
    a.restaurant_order_id,
    a.restaurant_id,
    a.terminal_at,
    a.minute_of_day,
    w.window_number,
    w.start_min,
    w.end_min,
    CASE
      WHEN w.window_number IS NOT NULL AND w.start_min <= a.minute_of_day AND a.minute_of_day < w.end_min
        THEN 1
      ELSE 0
    END AS is_inside,
    CASE
      WHEN w.window_number IS NOT NULL AND w.start_min <= a.minute_of_day AND a.minute_of_day < w.end_min
        THEN w.end_min - a.minute_of_day
      ELSE NULL
    END AS mins_to_end,
    CASE
      WHEN w.window_number IS NULL THEN NULL
      WHEN w.start_min > a.minute_of_day THEN w.start_min - a.minute_of_day
      ELSE (1440 - a.minute_of_day) + w.start_min
    END AS mins_to_start
  FROM atendimentos_min AS a
  LEFT JOIN windows_min AS w
    ON w.restaurant_id = a.restaurant_id
)

-- 4. AGREGAÇÃO POR ATENDIMENTO (sem COALESCE inventivo)
SELECT
  restaurant_order_id,
  restaurant_id,
  terminal_at,
  CASE
    WHEN COUNT(window_number) = 0 THEN 'sem_janela'
    WHEN MAX(is_inside) = 1 THEN 'dentro'
    ELSE 'fora'
  END AS posicao_janela,
  CASE
    WHEN MAX(is_inside) = 1 THEN MIN(mins_to_end)
    ELSE NULL
  END AS minutos_ate_fim_janela,
  CASE
    WHEN COUNT(window_number) > 0 AND MAX(is_inside) = 0 THEN MIN(mins_to_start)
    ELSE NULL
  END AS minutos_ate_proxima_janela,
  current_timestamp() AS _processed_at
FROM joined
GROUP BY restaurant_order_id, restaurant_id, terminal_at;
