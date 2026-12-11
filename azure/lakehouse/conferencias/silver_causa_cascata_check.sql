-- Conferência da Task 12 (ac3, ac4, ac5): causa, cascata RN-34 e entrega falhada.
-- Grava resultados agregados em ${catalog}.ctl.conferencias.

INSERT INTO ${catalog}.ctl.conferencias
SELECT
  'silver_causa_cascata_check' AS run_id,
  current_timestamp() AS executado_em,
  'silver_causa' AS etapa,
  'perdidos_sem_causa_mapeada' AS check_nome,
  '0' AS esperado,
  CAST(COUNT(*) AS STRING) AS obtido,
  (COUNT(*) = 0) AS passou,
  'Task 12 ac4: todo atendimento perdido deve possuir causa mapeada em ctl.motivo_causa' AS detalhe
FROM ${catalog}.silver.silver_atendimentos_causa
WHERE is_lost = true AND (causa IS NULL OR responsavel IS NULL OR controlavel IS NULL)

UNION ALL

SELECT
  'silver_causa_cascata_check',
  current_timestamp(),
  'silver_causa',
  'cascata_sem_causa_valida',
  '0',
  CAST(COUNT(*) AS STRING),
  (COUNT(*) = 0),
  'Task 12 ac4: nenhum cascata (other_restaurant_dropped) pode ficar sem causa válida do outro atendimento'
FROM ${catalog}.silver.silver_atendimentos_causa
WHERE is_cascata = true
  AND (effective_reason IS NULL OR effective_reason = 'other_restaurant_dropped' OR causa IS NULL)

UNION ALL

SELECT
  'silver_causa_cascata_check',
  current_timestamp(),
  'silver_causa',
  'entrega_falhada_somente_retirados',
  '0',
  CAST(COUNT(*) AS STRING),
  (COUNT(*) = 0),
  'Task 12 ac5: somente status=picked_up pode ser classificado perdido por entrega falhada'
FROM ${catalog}.silver.silver_atendimentos_causa
WHERE is_entrega_falhada = true AND status <> 'picked_up';
