# Bronze dos 11 conjuntos

**Status:** in progress (ac1-ac3 ok; ac4-ac5 pendentes de execução no DEV)  
**Blocked by:** tasks/azure-lakehouse/09-prova-vertical-no-dev.md

## What to build

Construir a Bronze dos 11 conjuntos da D14 (10 do Postgres e o `restaurant_profiles` do MongoDB), fiel à fonte: schema explícito, campos monetários lidos como texto e convertidos para `DECIMAL(12,2)` com checagem, contrato `cdc_*`, `_rescued_data` vazio. Endereço e coordenadas de `deliveries` ficam aqui.

## Acceptance criteria

- [x] `ac1` O schema de cada tabela Bronze é igual às colunas do DDL do modelo físico (mais as colunas `cdc_*` e `_ingested_at`). — tested by: azure/lakehouse/tests/test_bronze_schema.py::test_bronze_schema_matches_ddl
- [x] `ac2` Nenhum campo monetário é lido como `DOUBLE` ou `FLOAT`; a conversão para `DECIMAL(12,2)` tem `expect_or_fail` se um valor não nulo virar nulo. — tested by: azure/lakehouse/tests/test_bronze_schema.py::test_money_not_float_and_checked
- [x] `ac3` As quatro colunas do contrato `cdc_*` existem em todos os 11 conjuntos. — tested by: azure/lakehouse/tests/test_bronze_schema.py::test_cdc_contract_columns_present
- [ ] `ac4` No `DEV`: a contagem de cada tabela Bronze confere com a contagem lida na landing; `_rescued_data` não vazio derruba a execução. — tested by: conferência do Job (`ctl.conferencias`: Bronze, contagens e `_rescued_data`) + waiver humano (`waiver: { human: true, reason: "execução no Databricks Free Edition; sem teste local" }`)
- [ ] `ac5` Endereço e coordenadas de `deliveries` estão na Bronze. — tested by: conferência do Job (`ctl.conferencias`: Bronze `deliveries`) + waiver humano (`waiver: { human: true, reason: "execução no Databricks Free Edition; sem teste local" }`)

## Notes

Sem `COALESCE`. Execução em fatias, por causa da cota do Free Edition (primeira carga lê ~2,9 GB; as seguintes só os arquivos novos).
