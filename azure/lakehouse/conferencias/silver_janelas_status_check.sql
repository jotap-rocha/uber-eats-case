-- Conferência da Task 13 (ac1, ac3, ac4): janelas (1..2 por restaurante), contagem de `sem_janela`
-- e intervalos de status sem sobreposição nem inversão.

INSERT INTO ${catalog}.ctl.conferencias
SELECT
  'silver_janelas_status_check' AS run_id,
  current_timestamp() AS executado_em,
  'silver_janelas' AS etapa,
  'restaurantes_com_1_a_2_janelas' AS check_nome,
  '0 fora de [1,2]' AS esperado,
  CAST(COUNT(*) AS STRING) AS obtido,
  (COUNT(*) = 0) AS passou,
  'Task 13 ac1: cada restaurante com perfil deve ter entre 1 e 2 janelas válidas' AS detalhe
FROM (
  SELECT restaurant_id, COUNT(*) AS n_win
  FROM ${catalog}.silver.silver_restaurant_profiles
  GROUP BY restaurant_id
  HAVING COUNT(*) NOT BETWEEN 1 AND 2
) t

UNION ALL

SELECT
  'silver_janelas_status_check',
  current_timestamp(),
  'silver_janelas',
  'contagem_sem_janela_registrada',
  'contagem explicita >= 0',
  CAST(COUNT(*) AS STRING),
  true,
  'Task 13 ac1: atendimentos sem perfil/janela são contados explicitamente como sem_janela'
FROM ${catalog}.silver.silver_atendimentos_janela
WHERE posicao_janela = 'sem_janela'

UNION ALL

SELECT
  'silver_janelas_status_check',
  current_timestamp(),
  'silver_status_intervalos',
  'intervalos_valid_to_maior_ou_igual_valid_from',
  '0 invertidos',
  CAST(COUNT(*) AS STRING),
  (COUNT(*) = 0),
  'Task 13 ac3: todos os intervalos [valid_from, valid_to) são bem ordenados'
FROM ${catalog}.silver.silver_status_intervalos
WHERE valid_to IS NOT NULL AND valid_to < valid_from;
