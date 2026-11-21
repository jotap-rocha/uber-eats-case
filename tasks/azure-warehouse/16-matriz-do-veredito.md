# Matriz do veredito preenchida

**Status:** not started  
**Blocked by:** tasks/azure-warehouse/12-reconciliacao-monetaria.md, tasks/azure-warehouse/15-scripts-do-dw.md

## What to build

Preencher as colunas "Consulta", "Resultado esperado" e "Tolerância" de `azure/docs/MATRIZ_VEREDITO_FINANCEIRO.md` (P1 a P6 e C1 a C4), executar a matriz no banco local e gravar as evidências (só agregados) em `evidencias/tasks/`.

## Acceptance criteria

- [ ] `ac1` Nenhuma linha da matriz mantém o marcador "etapa B"; tolerância padrão de 0 centavos, com justificativa escrita em qualquer exceção. — tested by: azure/tests/test_matrix_complete.py::test_no_placeholders
- [ ] `ac2` Cada linha tem evidência gravada, só com agregados, e o scan de sentinelas não acha registro cru. — tested by: azure/tests/test_matrix_complete.py::test_evidence_present_and_clean
- [ ] `ac3` O `cliente-financeiro` lê a matriz e as evidências e devolve um parecer prévio (informativo; o oficial é a task 22). — tested by: no test — parecer do agente; waiver humano
- [ ] `ac4` Execução da matriz no Synapse: **pendente com a conta**. — tested by: teste com a conta (task 22)

## Notes

O `cliente-financeiro` não roda consulta; quem executa é esta task, com `sqlcmd` ou o banco local.
