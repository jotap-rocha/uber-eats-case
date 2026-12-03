# Casos de mesa

**Status:** in progress (ac1-ac3 ok em 2026-12-03; ac4 aguarda revisão humana)  
**Blocked by:** tasks/azure-lakehouse/05-referencia-congelada.md

## What to build

Escrever de 10 a 20 atendimentos com o resultado esperado **à mão**, a partir dos eventos brutos, independentes da referência e do SQL do pipeline: assim, se a referência e o pipeline errarem juntos, os casos de mesa pegam. Cobrem cascata, ruptura com comprometido, bordas de janela, entrega falhada, causas sorteadas e status em instantes de borda.

## Acceptance criteria

- [x] `ac1` Há entre 10 e 20 casos, e as categorias obrigatórias estão todas presentes: cascata RN-34, ruptura com comprometido, borda de janela (início e fim), entrega falhada, causa sorteada e instante de borda do status. — tested by: azure/lakehouse/tests/test_casos_de_mesa.py::test_required_categories_present
- [x] `ac2` Cada caso traz os eventos brutos e o esperado escrito à mão, marcado como `manual` (não derivado do SQL do pipeline). — tested by: azure/lakehouse/tests/test_casos_de_mesa.py::test_expected_is_manual_not_derived
- [x] `ac3` Nenhum caso contém `customer_id` nem dado de pessoa. — tested by: azure/lakehouse/tests/test_casos_de_mesa.py::test_no_personal_data
- [ ] `ac4` O usuário conferiu os esperados à mão. — tested by: no test — revisão humana + waiver humano (`waiver: { human: true, reason: "execução no Databricks Free Edition; sem teste local" }`)

## Notes

Arquivo de casos em `azure/lakehouse/cases/`. Usar só ids, status e horários de atendimentos. Fonte: eventos do Postgres local, lidos em somente leitura na task 05.
