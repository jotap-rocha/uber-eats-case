# Matriz do veredito preenchida

**Status:** done, exceto ac4 (pendente com a conta; task 22) (2026-11-24)  
**Blocked by:** tasks/azure-warehouse/12-reconciliacao-monetaria.md, tasks/azure-warehouse/15-scripts-do-dw.md

## What to build

Preencher as colunas "Consulta", "Resultado esperado" e "Tolerância" de `azure/docs/MATRIZ_VEREDITO_FINANCEIRO.md` (P1 a P6 e C1 a C4), executar a matriz no banco local e gravar as evidências (só agregados) em `evidencias/tasks/`.

## Acceptance criteria

- [x] `ac1` Nenhuma linha da matriz mantém o marcador "etapa B"; tolerância padrão de 0 centavos, com justificativa escrita em qualquer exceção. — tested by: azure/tests/test_matrix_complete.py::test_no_placeholders
- [x] `ac2` Cada linha tem evidência gravada, só com agregados, e o scan de sentinelas não acha registro cru. — tested by: azure/tests/test_matrix_complete.py::test_evidence_present_and_clean
- [x] `ac3` O `cliente-financeiro` lê a matriz e as evidências e devolve um parecer prévio (informativo; o oficial é a task 22). — tested by: no test — parecer do agente; waiver humano
- [ ] `ac4` Execução da matriz no Synapse: **pendente com a conta**. — tested by: teste com a conta (task 22)

### Fechamento (2026-11-24)

- **Entregue:** consultas em `azure/matrix/queries.sql`, valores esperados no teste pesado `azure/tests/sql/test_matrix_run.py` (cenário sintético: `world` + estorno de incidente de 10,00 + estorno de atendimento de 5,00; margem do pedido -0,20), evidência só com agregados em `evidencias/tasks/16/matriz.json`, matriz preenchida (tolerância 0 centavos, sem exceção), testes leves em `azure/tests/test_matrix_complete.py`.
- **Achado ao escrever a P1:** o dw não ligava a entrega ao pedido, então a margem por cidade não descontava o repasse do motorista. `fact_driver_payout` ganhou `order_id` (vem de `deliveries`); repasse sem entrega vira órfão (teste novo na task 15).
- **Parecer prévio do `cliente-financeiro` (informativo; o oficial é a task 22): resolve parcialmente.** Nenhum critério falhou, mas ele aponta o que uma linha verde não prova: cenário mínimo; P6 e C1 sobre cenário consistente (a prova de causa está em `test_rn33_invariants.py`, task 15); P5 sem empate nem corte em 10; P2 sem caso `driver_unable`; C2 só cobre preço do produto; C4 grava um só conjunto de valores.
- **Decisão do usuário (2026-11-24):** a margem fica no **mês do pedido**; estorno posterior reabre esse mês pelo fechamento versionado (ADR 018). Não é preciso `/grill-with-docs`.
- **Para a task 22:** rodar a matriz no Synapse (ac4); ampliar o cenário (2 cidades, 2 dias, fronteira de fuso, mais de 10 restaurantes, `driver_unable`, cliente ausente); C4 com as duas leituras lado a lado; C2 com mudança de restaurante; C3 com período e soma independente da origem; confirmar o mapeamento `origin_type` para os motivos da seção 1.

## Notes

O `cliente-financeiro` não roda consulta; quem executa é esta task, com `sqlcmd` ou o banco local.

### Revisão (2026-11-26)

`revisor-codigo`: **aprovado com ressalvas**, sem bloqueante. Tratado: o teste pesado `test_matrix_run.py` entrou no manifesto (ac5, com log); a matriz passou a declarar que C3 confere por construção, que C2 é fraca, a convenção de período da P2, a unicidade do pagamento por pedido (RN-08) e o cenário permissivo. Fica para a task 22: soma independente da origem (C3), mudança de restaurante (C2), fronteira de fuso, `driver_unable`, mais de um pagamento e cenário com estorno consistente.

