# Silver: causa, cascata e entrega falhada

**Status:** in progress (ac1-ac2 ok; ac3-ac5 pendentes de execução no DEV)  
**Blocked by:** tasks/azure-lakehouse/11-silver-base.md

## What to build

Aplicar na Silver a tabela fixa motivo → causa → responsável (`ctl.motivo_causa`), a herança de causa da cascata (`other_restaurant_dropped`, RN-34, no máximo dois atendimentos por pedido, RN-03) e a classificação como perdido do atendimento **retirado** de um pedido com entrega falhada (`driver_unable`, `customer_absent`).

## Acceptance criteria

- [x] `ac1` `ctl.motivo_causa` tem todos os motivos da seção 2 dos objetivos, com causa, responsável e controlável corretos. — tested by: azure/lakehouse/tests/test_motivo_causa.py::test_table_matches_objectives_section2
- [x] `ac2` Nenhum `CASE` espalhado define causa fora de `ctl.motivo_causa`. — tested by: azure/lakehouse/tests/test_motivo_causa.py::test_no_scattered_case_for_cause
- [ ] `ac3` Os casos de mesa de cascata e de entrega falhada dão o esperado escrito à mão; os dois perdidos por causa própria não são cascata. — tested by: conferência do Job (`ctl.conferencias`: casos de mesa, cascata e entrega falhada) + waiver humano (`waiver: { human: true, reason: "execução no Databricks Free Edition; sem teste local" }`)
- [ ] `ac4` Um cascata sem causa válida no outro atendimento **bloqueia** a execução (`expect_or_fail`). — tested by: conferência do Job (`ctl.conferencias`: cascata sem causa válida) + waiver humano (`waiver: { human: true, reason: "execução no Databricks Free Edition; sem teste local" }`)
- [ ] `ac5` Só o atendimento retirado é classificado perdido na entrega falhada, com causa vinda de `deliveries.failure_reason`. — tested by: conferência do Job (`ctl.conferencias`: entrega falhada, só retirados) + waiver humano (`waiver: { human: true, reason: "execução no Databricks Free Edition; sem teste local" }`)

## Notes

Causa e responsável por **atendimento**, não por pedido. Recusa, falta de resposta e desistência são sorteadas no simulador: nenhuma recebe atribuição de culpa além da tabela.
