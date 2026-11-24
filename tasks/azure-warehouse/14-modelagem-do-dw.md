# Modelagem do dw (etapa B)

**Status:** done, exceto ac4 (ADR registrada; waiver humano pendente de confirmação) (2026-11-23)  
**Blocked by:** tasks/azure-warehouse/08-medicao-de-volume.md, tasks/azure-warehouse/09-prova-local-airbyte.md

## What to build

Modelagem do `dw` olhando o dado local: dimensões SCD2 (RN-32), fatos, granularidade, chaves, política de fechamento e reabertura de período (watermark, dado tardio, *restatement*) e contrato numérico monetário por campo, a partir do modelo físico. Declara a granularidade do SCD2 do Oracle vista na prova do Airbyte.

## Acceptance criteria

- [x] `ac1` Cada indicador da seção 1 dos objetivos (GMV, receita líquida de estornos, margem, repasses, gorjetas, custo de estorno, imposto) está mapeado a tabela e coluna do `dw`. — tested by: azure/tests/test_dw_model_coverage.py::test_every_indicator_mapped
- [x] `ac2` A política de fechamento/reabertura de período e a precisão/escala por campo estão escritas. — tested by: azure/tests/test_dw_model_coverage.py::test_period_policy_present
- [x] `ac3` A granularidade por sync do SCD2 do Oracle está declarada (não "histórico fiel"). — tested by: azure/tests/test_dw_model_coverage.py::test_oracle_scd2_granularity_declared
- [x] `ac4` Decisão contestável tem ADR em `docs/adr/` (ADR 018; a de DELETE no Oracle é a 017). — tested by: no test — ADR; waiver humano

### Revisão

**Revisor (2026-11-24):** aprovado com ressalvas, sem bloqueante. Inconsistências do documento corrigidas. O ac4 segue como waiver humano: depende da confirmação do usuário sobre a ADR 018.

### Fechamento (2026-11-23)

- **Documento:** `azure/docs/MODELAGEM_DW.md`: dimensões (SCD1/SCD2) e fatos com a granularidade de cada um, os 8 indicadores da seção 1 mapeados a tabela e coluna (e conferidos contra o DDL do modelo físico), o contrato numérico por campo, a granularidade do SCD2 do Oracle (por intervalo entre syncs, não "histórico fiel") e a política de fechamento/reabertura de período.
- **ADR 018:** fechamento diário e reabertura de período (versão nova, última versão fechada é a oficial).
- **Achado:** a tabela do Oracle é `customers`, não `users`. O DDL do Oracle grava `created_at`/`updated_at` em `America/Sao_Paulo`, o que sustenta a premissa de fuso da task 10 (falta conferir o que o gerador escreve, F2.1).
- **Limites:** colunas finais das dimensões e a lista completa de tabelas saem na task 15; esta task decide o comportamento. O `revisor-codigo` ainda não passou.

## Notes

Fonte: `shared/docs/modelagem/` e RN-01 a RN-34. Mudar regra de negócio volta para `/grill-with-docs`. O documento nasce em `azure/docs/`.
