# Infra de teste do Lakehouse

**Status:** done (2026-12-02)  
**Blocked by:** none

## What to build

Deixar o gate do `/validar` pronto para o Lakehouse: configuração de `pytest` e `ruff` para o código novo do Lakehouse e um marcador para o que só roda no Databricks, fora da execução padrão e com o motivo escrito (nada de *skip* silencioso). O que é Python puro (lint de contrato, exportador da referência, casos de mesa) roda sempre.

## Acceptance criteria

- [x] `ac1` O `pytest` coleta a pasta de testes do Lakehouse e o marcador `databricks` está registrado e **fora do `addopts`**, com o motivo escrito. — tested by: azure/lakehouse/tests/test_infra.py::test_marker_databricks_outside_addopts
- [x] `ac2` O `ruff` cobre o código do Lakehouse com a configuração versionada. — tested by: azure/lakehouse/tests/test_infra.py::test_ruff_config_covers_lakehouse
- [x] `ac3` O código do Lakehouse não importa nem referencia a pasta congelada `shared/pipeline/`. — tested by: azure/lakehouse/tests/test_infra.py::test_no_import_of_frozen_pipeline
- [x] `ac4` O `/validar` roda verde com a suíte inicial. — tested by: no test — execução do `/validar` (gate global) + waiver humano (`waiver: { human: true, reason: "execução no Databricks Free Edition; sem teste local" }`)

## Notes

Seguir a rule `azure-lakehouse`. Os testes do Warehouse em `azure/tests/` não são tocados. Referência: [PRD](../../.claude/projetos/azure-lakehouse/02-prd.md), Testing Decisions.
