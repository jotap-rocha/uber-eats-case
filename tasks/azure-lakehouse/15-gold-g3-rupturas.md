# Gold G3 e conferência A7

**Status:** in progress (ac2, ac5 ok; ac1, ac3, ac4 pendentes de execução no DEV)  
**Blocked by:** tasks/azure-lakehouse/07-matriz-do-veredito.md, tasks/azure-lakehouse/11-silver-base.md

## What to build

Entregar a **G3**: uma linha por (atendimento rejeitado por falta de estoque, item faltante), com o item reconstruído do saldo, dos movimentos, das fichas e do comprometido (RN-38, RN-39), e o tempo até a próxima reposição (nulo quando não há). Responde P5. Conferência A7.

## Acceptance criteria

- [ ] `ac1` Premissa confirmada na base: o saldo reconstruído pelos movimentos é igual a `stock_items.quantity_on_hand` no corte. — tested by: conferência do Job (`ctl.conferencias`: premissa do saldo) + waiver humano (`waiver: { human: true, reason: "execução no Databricks Free Edition; sem teste local" }`)
- [x] `ac2` A G3 tem **uma linha por (atendimento, item faltante)**, e o mesmo insumo em dois itens do atendimento é agregado antes da comparação. — tested by: azure/lakehouse/tests/test_gold_g3.py::test_grain_one_row_per_missing_item
- [ ] `ac3` A7: conjunto (`restaurant_order_id`, `stock_item_id`) igual à referência em 100% das rupturas e tempo até a reposição igual (nulo = nulo, nunca zero). — tested by: conferência do Job (`ctl.conferencias`: A7) + waiver humano (`waiver: { human: true, reason: "execução no Databricks Free Edition; sem teste local" }`)
- [ ] `ac4` Os casos de mesa de ruptura (comprometido e fronteira `<`) dão o esperado à mão. — tested by: conferência do Job (`ctl.conferencias`: casos de mesa, G3) + waiver humano (`waiver: { human: true, reason: "execução no Databricks Free Edition; sem teste local" }`)
- [x] `ac5` Comentários de tabela e coluna cobrem 100% das colunas da G3. — tested by: azure/lakehouse/tests/test_gold_g3.py::test_columns_and_comments

## Notes

Fichas técnicas são imutáveis no ano (premissa registrada). O atendimento rejeitado não conta no próprio comprometido. `restock` posterior ao instante da rejeição define a reposição; unidade em minutos.
