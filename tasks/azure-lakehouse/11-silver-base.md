# Silver base

**Status:** in progress (ac1-ac4 ok; ac5 pendente de execução no DEV)  
**Blocked by:** tasks/azure-lakehouse/10-bronze-dos-11-conjuntos.md, tasks/azure-lakehouse/08-contrato-odcs-da-silver.md

## What to build

Tipar e deduplicar os 11 conjuntos na Silver (`AUTO CDC INTO`, chave e `cdc_sequence`, com o desempate definido), aplicar a política de `DELETE` e projetar só as colunas da T2. Transições e movimentos entram como eventos append-only; os demais como estado atual.

## Acceptance criteria

- [x] `ac1` As colunas da Silver são exatamente as do contrato ODCS (T2): sem `customer_id`, endereço nem coordenadas. — tested by: azure/lakehouse/tests/test_silver_sql.py::test_columns_match_contract
- [x] `ac2` Nenhum `COALESCE` que invente valor nos arquivos da Silver. — tested by: azure/lakehouse/tests/test_silver_sql.py::test_no_coalesce_inventing_values
- [x] `ac3` Política de `DELETE`: em `restaurant_order_status_transitions`, `stock_movements` e `order_items` um `d` derruba (`expect_or_fail`); nos demais vai para `ctl.deletes_ignorados`. — tested by: azure/lakehouse/tests/test_silver_sql.py::test_delete_policy_declared
- [x] `ac4` As regras que bloqueiam e as que só avisam seguem a pergunta 9 (lista conferida contra o contrato). — tested by: azure/lakehouse/tests/test_silver_sql.py::test_expectations_blocking_vs_warning
- [ ] `ac5` No `DEV`: zero chaves duplicadas e contagem por chave igual às chaves distintas da última versão na Bronze. — tested by: conferência do Job (`ctl.conferencias`: Silver, unicidade por chave) + waiver humano (`waiver: { human: true, reason: "execução no Databricks Free Edition; sem teste local" }`)

## Notes

Ordem do CDC: ordenar por `cdc_sequence`, depois `cdc_commit_ts`, depois arquivo e posição; se a ordem não for determinística para alguma tabela, volta ao PRD. Nenhum `d` é aplicado na v1.
