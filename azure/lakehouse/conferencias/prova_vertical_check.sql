-- Tarefa 2 do Job `lakehouse_run` na prova vertical (Task 09 — Gate 2).
-- Confere update, deduplicação, quarentena de DELETE, precisão DECIMAL(12,2) e chave composta,
-- gravando o veredito em `${catalog}.${schema_prefix}ctl.conferencias`.

CREATE SCHEMA IF NOT EXISTS IDENTIFIER(:catalog || '.' || :schema_prefix || 'ctl');

CREATE TABLE IF NOT EXISTS IDENTIFIER(:catalog || '.' || :schema_prefix || 'ctl.conferencias') (
  criterio STRING,
  esperado STRING,
  obtido STRING,
  passou BOOLEAN,
  cutoff_ts STRING,
  executado_em TIMESTAMP
);

DELETE FROM IDENTIFIER(:catalog || '.' || :schema_prefix || 'ctl.conferencias')
WHERE criterio LIKE 'PV_%';

INSERT INTO IDENTIFIER(:catalog || '.' || :schema_prefix || 'ctl.conferencias')
WITH checks AS (
  SELECT
    'PV_UPDATE_PREVALECE' AS criterio,
    'São Paulo Atualizada' AS esperado,
    (SELECT name FROM IDENTIFIER(:catalog || '.' || :schema_prefix || 'silver.prova_cities') WHERE city_id = 3550308) AS obtido
  UNION ALL
  SELECT
    'PV_SEM_DUPLICATA_E_DELETE_PRESERVADO',
    '2',
    CAST((SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.' || :schema_prefix || 'silver.prova_cities')) AS STRING)
  UNION ALL
  SELECT
    'PV_DELETE_QUARENTENA',
    '1',
    CAST((SELECT COUNT(*) FROM IDENTIFIER(:catalog || '.' || :schema_prefix || 'ctl.deletes_ignorados')) AS STRING)
  UNION ALL
  SELECT
    'PV_DECIMAL_E_CHAVE_COMPOSTA',
    '2|59.85',
    (
      SELECT CAST(qtd_linhas AS STRING) || '|' || CAST(valor_itens AS STRING)
      FROM IDENTIFIER(:catalog || '.' || :schema_prefix || 'gold.prova_resumo')
      WHERE restaurant_order_id = 1001
    )
)
SELECT
  criterio,
  esperado,
  obtido,
  (esperado = obtido) AS passou,
  :cutoff_ts AS cutoff_ts,
  current_timestamp() AS executado_em
FROM checks;
