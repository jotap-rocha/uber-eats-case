# Reconciliação monetária

**Status:** not started  
**Blocked by:** tasks/azure-warehouse/10-carga-da-stg.md

## What to build

Conferência de soma monetária por tabela e por lote: reduzir a `stg` à última versão de cada PK (por `cdc_sequence`), descartar deletes, somar e comparar com a origem lida **congelada** (simulador desligado, mesmo corte do sync). Valores em `DECIMAL`, nunca `FLOAT`.

## Acceptance criteria

- [ ] `ac1` A soma da `stg` pelo estado final por PK é igual à da origem congelada; qualquer diferença falha a carga sem marcar o `ctl`. — tested by: azure/tests/sql/test_reconciliation.py
- [ ] `ac2` O utilitário que lê a origem retorna só agregados, com o simulador desligado. — tested by: azure/tests/test_source_sum.py::test_returns_aggregates_only
- [ ] `ac3` Nenhum campo monetário usa `FLOAT` nos scripts (lint). — tested by: azure/tests/test_sqlglot_lint.py::test_no_float_money
- [ ] `ac4` Conferência de soma contra os dados reais carregados no Synapse: **pendente com a conta**. — tested by: teste com a conta (task 21)

## Notes

Gate pesado (`-m sqlserver`). Origem lida em modo somente leitura.
