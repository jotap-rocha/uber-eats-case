# Carga da stg (COPY, rejeitadas, limite)

**Status:** done, exceto ac6 (pendente com a conta; task 18) (2026-11-23)  
**Blocked by:** tasks/azure-warehouse/04-schemas-sql-e-ctl.md, tasks/azure-warehouse/09-prova-local-airbyte.md

## What to build

Scripts da `stg` em HEAP com `ROUND_ROBIN`, `COPY INTO` do JSONL como texto, `ISJSON` separando linhas quebradas para a tabela de rejeitadas, `OPENJSON` (fallback `JSON_VALUE`), limite de 1% e as demais falhas que não marcam o `ctl`. A lógica é provada no SQL Server local; o `COPY INTO` real só na conta.

## Acceptance criteria

- [x] `ac1` JSON quebrado vai para as rejeitadas; mais de 1% do lote faz a carga falhar e o `ctl` não marca. — tested by: azure/tests/sql/test_stg_rejects.py
- [x] `ac2` Coluna adicionada, removida, renomeada, tipo alterado ou envelope alterado: a carga falha de forma controlada e o `ctl` não marca. — tested by: azure/tests/sql/test_schema_drift.py
- [x] `ac3` Recarga do mesmo lote: a contagem da `stg` é igual à da primeira execução. — tested by: azure/tests/sql/test_reload_idempotent.py
- [x] `ac4` Por tabela, landing = `stg` + rejeitadas; arquivo ilegível ou erro de carga falha sem marcar o `ctl`. — tested by: azure/tests/sql/test_landing_equals_stg.py
- [x] `ac5` Tudo está em UTC na `stg`; a `stg` é HEAP com `ROUND_ROBIN` (lint e teste de DDL). — tested by: azure/tests/sql/test_stg_ddl.py
- [ ] `ac6` `COPY INTO` real de JSONL como texto, comparado com `FILE_TYPE = 'JSONL'` nativo: **pendente com a conta**. — tested by: teste do Synapse (task 18)

### Revisão

**Revisor (2026-11-24):** aprovado com ressalvas, sem bloqueante. Pendente: fixar a conta do ADLS no `sp_copy_file` quando a conta existir; `OPENJSON` correlacionado no Dedicated é a premissa mais cara (plano B só depois do teste do Synapse, task 18).

### Fechamento (2026-11-23)

- **Scripts:** `azure/sql/004_stg_tables.sql` (`stg.raw_line`, `stg.event`, `stg.rejected` em HEAP + ROUND_ROBIN; `ctl.table_contract` e `ctl.table_column`), `005_stg_load.sql` (`stg.sp_copy_file` e `stg.sp_load_file`) e `006_stg_contract_seed.sql` (5 tabelas da prova, com colunas e tipos JSON lidos dos arquivos reais da task 09).
- **Como carrega:** `sp_copy_file` faz o `COPY INTO` do JSONL como texto (uma coluna, terminador e aspas que não ocorrem no JSON); `sp_load_file` valida e grava. Falha = o arquivo vai para `falhou` com o motivo, a `stg` não guarda nada dele e o `ctl` nunca chega a `carregado`/`aplicado`. Envelope diferente, coluna adicionada/removida/renomeada, tipo JSON diferente, rejeitadas > 1% do arquivo e landing ≠ `stg` + rejeitadas são falhas controladas. Linha com JSON quebrado, PK nula ou instante inválido vai para `stg.rejected`.
- **Nome da tabela no `ctl` e no contrato:** `<source_system>.<stream>` (ex.: `postgres-ubereats.cities`), porque `cities` (Postgres) e `CITIES` (Oracle) são iguais na collation padrão.
- **Gate:** 31 testes `sqlserver` verdes (+ os do lint e do DDL no gate leve). Checagem de mutação feita (relaxar o limite de 1% derrubou o teste).
- **Premissas não provadas (ficam para a task 18, com a conta):** `COPY INTO` real de JSONL como texto (terminador/aspas/`GZIP`, linhas grandes), `OPENJSON` correlacionado, `STRING_AGG ... WITHIN GROUP`, `SELECT ... INTO #temp`, `AT TIME ZONE` e `COLLATE Latin1_General_100_BIN2` no pool. O `UPDATED_AT` do Oracle foi tratado como hora de Brasília (como o `updated_at` do Postgres); conferir.
- **Limites:** o limite de 1% é por arquivo (a soma por lote é do `ctl.sp_run_batch`, que ainda não existe: tasks 11 e 15). O `cdc_sequence` do Oracle é derivado do instante (µs desde 1970); a task 11 refina. Só 5 tabelas têm contrato semeado; as demais entram quando forem carregadas.
- **Revisor:** ainda não passou nesta task.

## Notes

O `COPY INTO` fica escrito, mas não provado localmente: o SQL Server local simula só a entrada do texto. Gate pesado (`-m sqlserver`). Rule: `.claude/rules/azure-warehouse-sql.md`.

Contrato com o ADF (task 07): `ctl.sp_run_batch @batch_id` orquestra a carga; o usuário do ADF só tem `EXECUTE` no schema `ctl`. Se o `COPY INTO` exigir `ADMINISTER DATABASE BULK OPERATIONS` do chamador, avaliar `WITH EXECUTE AS OWNER` nas procedures (e rever `adf_user.sql.template` e seu teste).
