# Carga da stg (COPY, rejeitadas, limite)

**Status:** not started  
**Blocked by:** tasks/azure-warehouse/04-schemas-sql-e-ctl.md, tasks/azure-warehouse/09-prova-local-airbyte.md

## What to build

Scripts da `stg` em HEAP com `ROUND_ROBIN`, `COPY INTO` do JSONL como texto, `ISJSON` separando linhas quebradas para a tabela de rejeitadas, `OPENJSON` (fallback `JSON_VALUE`), limite de 1% e as demais falhas que não marcam o `ctl`. A lógica é provada no SQL Server local; o `COPY INTO` real só na conta.

## Acceptance criteria

- [ ] `ac1` JSON quebrado vai para as rejeitadas; mais de 1% do lote faz a carga falhar e o `ctl` não marca. — tested by: azure/tests/sql/test_stg_rejects.py
- [ ] `ac2` Coluna adicionada, removida, renomeada, tipo alterado ou envelope alterado: a carga falha de forma controlada e o `ctl` não marca. — tested by: azure/tests/sql/test_schema_drift.py
- [ ] `ac3` Recarga do mesmo lote: a contagem da `stg` é igual à da primeira execução. — tested by: azure/tests/sql/test_reload_idempotent.py
- [ ] `ac4` Por tabela, landing = `stg` + rejeitadas; arquivo ilegível ou erro de carga falha sem marcar o `ctl`. — tested by: azure/tests/sql/test_landing_equals_stg.py
- [ ] `ac5` Tudo está em UTC na `stg`; a `stg` é HEAP com `ROUND_ROBIN` (lint e teste de DDL). — tested by: azure/tests/sql/test_stg_ddl.py
- [ ] `ac6` `COPY INTO` real de JSONL como texto, comparado com `FILE_TYPE = 'JSONL'` nativo: **pendente com a conta**. — tested by: teste do Synapse (task 18)

## Notes

O `COPY INTO` fica escrito, mas não provado localmente: o SQL Server local simula só a entrada do texto. Gate pesado (`-m sqlserver`). Rule: `.claude/rules/azure-warehouse-sql.md`.

Contrato com o ADF (task 07): `ctl.sp_run_batch @batch_id` orquestra a carga; o usuário do ADF só tem `EXECUTE` no schema `ctl`. Se o `COPY INTO` exigir `ADMINISTER DATABASE BULK OPERATIONS` do chamador, avaliar `WITH EXECUTE AS OWNER` nas procedures (e rever `adf_user.sql.template` e seu teste).
