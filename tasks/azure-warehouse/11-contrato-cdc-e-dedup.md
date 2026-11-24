# Contrato CDC e deduplicação

**Status:** done (2026-11-24)  
**Blocked by:** tasks/azure-warehouse/10-carga-da-stg.md

## What to build

Contrato canônico de CDC na `stg` (`cdc_operation`, `cdc_commit_ts`, `cdc_sequence`, `cdc_source_system`), deduplicação no `dw` pela chave do evento (`source_system` + tabela + PK + `cdc_sequence`), tratamento de DELETE do Postgres, hash dos atributos antes de abrir vigência no SCD2 do Oracle e aplicação só de lote completo.

## Acceptance criteria

- [x] `ac1` Insert, update, delete, snapshot (vira `u`: o Airbyte não distingue snapshot de insert; decisão de 2026-11-23) e a reentrega do mesmo evento em lote diferente geram um único efeito no `dw`; evento fora de ordem respeita `cdc_sequence`. — tested by: azure/tests/sql/test_event_dedup.py
- [x] `ac2` DELETE do Postgres (colunas não-PK nulas) não quebra `NOT NULL` na `stg` nem a conferência monetária. — tested by: azure/tests/sql/test_delete_handling.py
- [x] `ac3` O hash dos atributos de negócio impede versões idênticas no SCD2 do Oracle com o cursor `UPDATED_AT`. — tested by: azure/tests/sql/test_scd2_hash.py
- [x] `ac4` Lote incompleto (stream ausente) não é aplicado ao `dw`. — tested by: azure/tests/sql/test_incomplete_batch.py
- [x] `ac5` Falha injetada entre COPY, validação, aplicação no `dw` e `ctl`: a reexecução chega ao mesmo estado final. — tested by: azure/tests/sql/test_failure_injection.py

### Revisão

**Revisor (2026-11-24):** aprovado com ressalvas, sem bloqueante. Tratado depois do parecer: lote sem arquivo e sem stream declarado falha; ressurreição após delete abre versão; atribuição por `SET` no lugar de `SELECT @v = ...`; testes de reentrega do Oracle e de queda no meio do `mark_applied`. Fica para a task 15: decidir `LAST_LOGIN` do `DRIVERS`.

### Fechamento (2026-11-24)

- **Script:** `azure/sql/007_dw_events.sql`. `dw.event_ledger` (um registro por evento; chave `cdc_source_system` + tabela + PK + `cdc_sequence`), `dw.v_event_version` (marca `is_new_version` quando o hash dos atributos de negócio muda em relação à versão anterior da mesma PK), `dw.v_current_state` (última versão por PK, sem as apagadas), `ctl.batch_expected_table` + `ctl.sp_expect_table`, `ctl.table_hash_exclusion` (colunas de controle fora do hash), e a cadeia `dw.sp_load_ledger` → `ctl.sp_mark_applied` (ou as duas por `dw.sp_apply_batch`).
- **Lote completo (ac4):** o Airbyte **não grava arquivo para stream sem registro novo**, então "stream ausente" só é erro quando o orquestrador declarou que o stream tinha registros (`ctl.sp_expect_table ... @has_records = 1`). Também bloqueia o lote qualquer arquivo dele que não esteja `carregado`/`aplicado`. Lote incompleto: `THROW 50030`, nada gravado.
- **Idempotência (ac5):** cada passo só insere o que falta e só marca o que está `carregado`; interromper depois de COPY, validação, ledger ou ctl e reexecutar chega ao estado de uma execução limpa.
- **Snapshot:** vira `u` (decisão de 2026-11-23). O `cdc_sequence` do Oracle segue o instante UTC em µs (task 10); o hash do SCD2 ignora `created_at`/`updated_at`/`_ab_cdc_*`.
- **Gate:** 24 testes `sqlserver` verdes. Checagem de mutação: tirar a deduplicação do ledger derrubou 2 testes.
- **Limites:** `ctl.sp_run_batch` (a cadeia completa que o ADF chama) é da task 15. A exclusão do hash só cobre as 5 tabelas semeadas; tabelas novas precisam das próprias linhas em `ctl.table_hash_exclusion`. `LAST_LOGIN` do `DRIVERS` conta como atributo (decidir na task 15 se abre versão). `HASHBYTES` acima de 8000 bytes e `LAG`/`STRING_AGG ... WITHIN GROUP` no Dedicated: teste do Synapse (task 18). O `revisor-codigo` ainda não passou.

## Notes

Gate pesado (`-m sqlserver`). A Silver/`dw` nunca lê o formato nativo da ferramenta de ingestão, só o contrato canônico.

Contrato com o ADF (task 07): a procedure de aplicação ao `dw` é chamada por `ctl.sp_run_batch @batch_id`; o ADF só executa procedures do schema `ctl`.
