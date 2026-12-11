# Matriz do veredito preenchida

**Status:** done (2026-12-03)  
**Blocked by:** tasks/azure-lakehouse/05-referencia-congelada.md, tasks/azure-lakehouse/06-casos-de-mesa.md

## What to build

Preencher as colunas de consulta e esperado da matriz de veredito (A1 a A9, C1, casos de mesa, grants), ligadas às consultas da referência. As colunas de evidência continuam **pendente de execução**.

## Acceptance criteria

- [x] `ac1` Toda linha A1 a A9 tem consulta de referência e esperado preenchidos; nenhuma "_a preencher_". — tested by: azure/lakehouse/tests/test_matrix.py::test_all_criteria_filled
- [x] `ac2` As tolerâncias coincidem com as da seção 2 dos objetivos (0 linhas, R$ 0,00, 100% no A7). — tested by: azure/lakehouse/tests/test_matrix.py::test_tolerances_match_objectives
- [x] `ac3` P1 a P5 estão ligadas a critérios e tabelas. — tested by: azure/lakehouse/tests/test_matrix.py::test_questions_mapped
- [x] `ac4` Cada consulta citada na matriz existe no arquivo de consultas de referência. — tested by: azure/lakehouse/tests/test_matrix.py::test_queries_exist

## Notes

Matriz em `azure/docs/MATRIZ_VEREDITO_LAKEHOUSE.md`. Quem muda consulta, esperado ou tolerância para passar invalida o veredito.
