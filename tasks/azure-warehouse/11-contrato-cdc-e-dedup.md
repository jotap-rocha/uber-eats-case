# Contrato CDC e deduplicação

**Status:** not started  
**Blocked by:** tasks/azure-warehouse/10-carga-da-stg.md

## What to build

Contrato canônico de CDC na `stg` (`cdc_operation`, `cdc_commit_ts`, `cdc_sequence`, `cdc_source_system`), deduplicação no `dw` pela chave do evento (`source_system` + tabela + PK + `cdc_sequence`), tratamento de DELETE do Postgres, hash dos atributos antes de abrir vigência no SCD2 do Oracle e aplicação só de lote completo.

## Acceptance criteria

- [ ] `ac1` Insert, update, delete, snapshot (vira `u`: o Airbyte não distingue snapshot de insert; decisão de 2026-11-23) e a reentrega do mesmo evento em lote diferente geram um único efeito no `dw`; evento fora de ordem respeita `cdc_sequence`. — tested by: azure/tests/sql/test_event_dedup.py
- [ ] `ac2` DELETE do Postgres (colunas não-PK nulas) não quebra `NOT NULL` na `stg` nem a conferência monetária. — tested by: azure/tests/sql/test_delete_handling.py
- [ ] `ac3` O hash dos atributos de negócio impede versões idênticas no SCD2 do Oracle com o cursor `UPDATED_AT`. — tested by: azure/tests/sql/test_scd2_hash.py
- [ ] `ac4` Lote incompleto (stream ausente) não é aplicado ao `dw`. — tested by: azure/tests/sql/test_incomplete_batch.py
- [ ] `ac5` Falha injetada entre COPY, validação, aplicação no `dw` e `ctl`: a reexecução chega ao mesmo estado final. — tested by: azure/tests/sql/test_failure_injection.py

## Notes

Gate pesado (`-m sqlserver`). A Silver/`dw` nunca lê o formato nativo da ferramenta de ingestão, só o contrato canônico.

Contrato com o ADF (task 07): a procedure de aplicação ao `dw` é chamada por `ctl.sp_run_batch @batch_id`; o ADF só executa procedures do schema `ctl`.
