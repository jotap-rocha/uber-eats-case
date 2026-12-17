# Contrato ODCS da Silver

**Status:** done (2026-12-03)  
**Blocked by:** tasks/azure-lakehouse/01-infra-de-teste-lakehouse.md

## What to build

Escrever o contrato ODCS da Silver (produtor Silver; consumidor Gold e conferências): esquema igual à tabela T2 do PRD (10 conjuntos do Postgres e as janelas do MongoDB), regras de qualidade da pergunta 9, SLA (ano fechado, até 4 h) e classificação (sintético, sem pessoa). Com lint.

## Acceptance criteria

- [x] `ac1` O arquivo valida contra o esquema ODCS e declara produtor e consumidor. — tested by: azure/lakehouse/tests/test_silver_contract.py::test_contract_is_valid_odcs
- [x] `ac2` As colunas e as chaves são **exatamente** as da T2 do PRD. — tested by: azure/lakehouse/tests/test_silver_contract.py::test_columns_match_t2
- [x] `ac3` `customer_id`, endereço e coordenadas **não** aparecem; campos monetários são `DECIMAL(12,2)`. — tested by: azure/lakehouse/tests/test_silver_contract.py::test_excluded_columns_absent_and_money_decimal
- [x] `ac4` As regras que bloqueiam e as que só avisam estão separadas e refletem a pergunta 9. — tested by: azure/lakehouse/tests/test_silver_contract.py::test_quality_blocking_vs_warning
- [x] `ac5` Cada coluna temporal declara se é hora local ou instante UTC. — tested by: azure/lakehouse/tests/test_silver_contract.py::test_temporal_columns_declare_timezone

## Notes

A conferência C1 contra a Silver real (estrutura e semântica) é da task 17. Contrato em `azure/lakehouse/contracts/`.
