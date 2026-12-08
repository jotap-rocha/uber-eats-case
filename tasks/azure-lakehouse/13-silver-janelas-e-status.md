# Silver: janelas, posição e status no tempo

**Status:** in progress (ac2, ac5 ok; ac1, ac3, ac4 pendentes de execução no DEV)  
**Blocked by:** tasks/azure-lakehouse/11-silver-base.md, tasks/azure-lakehouse/07-matriz-do-veredito.md

## What to build

Subir só as janelas por restaurante do perfil do MongoDB (uma linha por janela), calcular a posição de cada atendimento na janela (dentro, fora com minutos até a próxima, `sem janela` contado à parte) e materializar a visão de intervalos de status (`valid_from`, `valid_to`) para responder em que status estava um atendimento num instante qualquer (A8).

## Acceptance criteria

- [ ] `ac1` Cada restaurante tem 1 a 2 janelas, início inclusivo e fim exclusivo; perfil ausente vira `sem janela` e é **contado**. — tested by: conferência do Job (`ctl.conferencias`: janelas e `sem janela`) + waiver humano (`waiver: { human: true, reason: "execução no Databricks Free Edition; sem teste local" }`)
- [x] `ac2` A amostra fixa do A8 está versionada, com tamanho mínimo de 40 entradas e ao menos 3 por categoria obrigatória (antes da criação, no instante exato, entre transições, após o fim, cascata, entrega falhada). — tested by: azure/lakehouse/tests/test_a8_sample.py::test_fixed_sample_covers_mandatory_categories
- [ ] `ac3` A8: zero divergências entre a visão de intervalos e a referência na amostra fixa. — tested by: conferência do Job (`ctl.conferencias`: A8) + waiver humano (`waiver: { human: true, reason: "execução no Databricks Free Edition; sem teste local" }`)
- [ ] `ac4` A posição na janela de cada atendimento confere com a referência, que lê o MongoDB (base do A5). — tested by: conferência do Job (`ctl.conferencias`: posição na janela contra a referência) + waiver humano (`waiver: { human: true, reason: "execução no Databricks Free Edition; sem teste local" }`)
- [x] `ac5` O cardápio do perfil não sobe para a Silver (fica só na Bronze). — tested by: azure/lakehouse/tests/test_silver_sql.py::test_menu_not_in_silver

## Notes

A visão de intervalos é construída por `LEAD(occurred_at)`. Fuso: o serverless usa UTC por padrão; fixar `spark.sql.session.timeZone` se o Free Edition permitir, senão converter no código. Os horários da fonte já são hora de Brasília sem fuso.
