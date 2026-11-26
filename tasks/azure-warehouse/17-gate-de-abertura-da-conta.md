# Gate de abertura da conta Azure

**Status:** parcial e **pausada** (2026-11-26): gate montado, ac2 pronto; ac1, ac3 e ac4 aguardam as três arquiteturas e o usuário  
**Blocked by:** tasks/azure-warehouse/07-pipeline-adf-terraform.md, tasks/azure-warehouse/09-prova-local-airbyte.md, tasks/azure-warehouse/16-matriz-do-veredito.md

## What to build

Checklist de pré-requisitos verificável antes do cadastro (US 2), tabela de orçamento do Warehouse (US 76) e confirmação de que as três arquiteturas da Azure estão prontas e validadas **sem conta** (ADR 015). A conta só abre com o usuário acompanhando.

## Acceptance criteria

- [ ] `ac1` O checklist de pré-cadastro (seção 3 do planejamento) está todo marcado e verificável. — tested by: azure/tests/test_account_gate.py::test_checklist_all_checked (marker `account_gate`, fora do `pytest -q`; **vermelho até o fim**). A parte verificável (evidência de cada item marcado, ids únicos) passa em `test_checklist_is_verifiable`
- [x] `ac2` A tabela de orçamento cobre teste do Synapse, depuração, cargas, armazenamento e *restore points* com o pool pausado, ADLS e ADF, dentro do teto de US$ 20 e com a reserva de 25% intocada. — tested by: azure/tests/test_account_gate.py::test_budget_table
- [ ] `ac3` `azure-lakehouse` e `azure-kappa` estão prontos e validados sem conta. — tested by: no test — depende de outros projetos; waiver humano
- [ ] `ac4` A decisão de abrir a conta é do usuário, registrada com data. — tested by: no test — decisão; waiver humano

## Notes

A esteira `github-cd` não é pré-requisito (ADR 020): no dsv vale o plano B. Nada de `terraform apply` nem cadastro antes deste gate. Lembrar: os 30 dias começam no cadastro.

### Estado em 2026-11-26 (pausada)

Montado: [`GATE_DE_ABERTURA_DA_CONTA.md`](../../azure/docs/GATE_DE_ABERTURA_DA_CONTA.md), `azure/gate/checklist.yaml`, `azure/gate/orcamento.yaml`,
`azure/src/warehouse_tools/account_gate.py` e `azure/tests/test_account_gate.py`. Orçamento previsto: US$ 16,40 de US$ 20 (reserva de
25% intocada, com crédito de US$ 200 **a confirmar**). Preços da API pública da Azure (sem conta).

Itens abertos no checklist: decisões do usuário (região, teto, tipo de conta, cartão), itens que só existem com a conta e os
projetos `azure-lakehouse` e `azure-kappa`. Retomar quando as três arquiteturas estiverem prontas sem conta: rodar
`python -m pytest -m account_gate azure/tests/test_account_gate.py` e pedir a decisão de abrir (ac4). **Nada foi aberto nem aplicado.**
