# Gold G1 e conferências A1 a A5

**Status:** in progress (ac1 ok; ac2-ac7 pendentes de execução no DEV)  
**Blocked by:** tasks/azure-lakehouse/06-casos-de-mesa.md, tasks/azure-lakehouse/07-matriz-do-veredito.md, tasks/azure-lakehouse/12-silver-causa-e-cascata.md, tasks/azure-lakehouse/13-silver-janelas-e-status.md

## What to build

Entregar a **G1**: uma linha por atendimento encerrado (concretizado ou perdido), com valor, causa, responsável, horário, posição na janela e tamanho. Criar a tarefa de conferências do Job com A1 a A5, gravando `ctl.conferencias`. Responde P1, P2 e P3.

## Acceptance criteria

- [x] `ac1` A G1 tem as colunas valor, causa, responsável, horário, posição na janela e tamanho; comentários de tabela e coluna cobrem 100% das colunas. — tested by: azure/lakehouse/tests/test_gold_g1.py::test_columns_and_comments
- [ ] `ac2` A1: chaves faltando e duplicadas e valor, horário e status por linha = 0 divergências contra a referência. — tested by: conferência do Job (`ctl.conferencias`: A1) + waiver humano (`waiver: { human: true, reason: "execução no Databricks Free Edition; sem teste local" }`)
- [ ] `ac3` A2: receita pedida e perdida por mês, cidade e causa = R$ 0,00, com junção `IS NOT DISTINCT FROM`. — tested by: conferência do Job (`ctl.conferencias`: A2) + waiver humano (`waiver: { human: true, reason: "execução no Databricks Free Edition; sem teste local" }`)
- [ ] `ac4` A3: causa e responsável corretos por atendimento, 100% dos perdidos e das cascatas. — tested by: conferência do Job (`ctl.conferencias`: A3) + waiver humano (`waiver: { human: true, reason: "execução no Databricks Free Edition; sem teste local" }`)
- [ ] `ac5` A4: classe exclusiva e exaustiva por atendimento e soma por mês, diferença de R$ 0,00. — tested by: conferência do Job (`ctl.conferencias`: A4) + waiver humano (`waiver: { human: true, reason: "execução no Databricks Free Edition; sem teste local" }`)
- [ ] `ac6` A5: posição na janela de cada atendimento igual à referência; `sem janela` contado à parte. — tested by: conferência do Job (`ctl.conferencias`: A5) + waiver humano (`waiver: { human: true, reason: "execução no Databricks Free Edition; sem teste local" }`)
- [ ] `ac7` Os casos de mesa de G1 dão o esperado escrito à mão. — tested by: conferência do Job (`ctl.conferencias`: casos de mesa, G1) + waiver humano (`waiver: { human: true, reason: "execução no Databricks Free Edition; sem teste local" }`)

## Notes

Só entram atendimentos com instante terminal `<= cutoff_ts`. Dinheiro = soma dos itens, sem taxa de entrega nem gorjeta. Nada de `current_timestamp()` dentro de valor de negócio.
