# Modelagem do dw (etapa B)

**Status:** not started  
**Blocked by:** tasks/azure-warehouse/08-medicao-de-volume.md, tasks/azure-warehouse/09-prova-local-airbyte.md

## What to build

Modelagem do `dw` olhando o dado local: dimensões SCD2 (RN-32), fatos, granularidade, chaves, política de fechamento e reabertura de período (watermark, dado tardio, *restatement*) e contrato numérico monetário por campo, a partir do modelo físico. Declara a granularidade do SCD2 do Oracle vista na prova do Airbyte.

## Acceptance criteria

- [ ] `ac1` Cada indicador da seção 1 dos objetivos (GMV, receita líquida de estornos, margem, repasses, gorjetas, custo de estorno, imposto) está mapeado a tabela e coluna do `dw`. — tested by: azure/tests/test_dw_model_coverage.py::test_every_indicator_mapped
- [ ] `ac2` A política de fechamento/reabertura de período e a precisão/escala por campo estão escritas. — tested by: azure/tests/test_dw_model_coverage.py::test_period_policy_present
- [ ] `ac3` A granularidade por sync do SCD2 do Oracle está declarada (não "histórico fiel"). — tested by: azure/tests/test_dw_model_coverage.py::test_oracle_scd2_granularity_declared
- [ ] `ac4` Decisão contestável tem ADR em `docs/adr/`. — tested by: no test — ADR; waiver humano

## Notes

Fonte: `shared/docs/modelagem/` e RN-01 a RN-34. Mudar regra de negócio volta para `/grill-with-docs`. O documento nasce em `azure/docs/`.
