# Schemas SQL e máquina de estados do ctl

**Status:** done, exceto ac4 (pendente com a conta; task 18) (2026-11-21)  
**Blocked by:** tasks/azure-warehouse/01-infra-de-teste.md

## What to build

Scripts numerados e idempotentes em `azure/sql/` que criam os schemas `stg`, `dw` e `ctl` e implementam o `ctl`: chave lote × tabela × arquivo, estados (descoberto, carregando, carregado, rejeitado, aplicado, falhou) e a ordem de confirmação (o arquivo só vira "aplicado" depois do `dw`).

## Acceptance criteria

- [x] `ac1` Os scripts aplicam duas vezes no SQL Server local sem erro e sem mudança de estado (com e sem chaves, como no Synapse). — tested by: azure/tests/sql/test_idempotency.py (marker `sqlserver`)
- [x] `ac2` A máquina de estados do `ctl` aceita só as transições válidas (matriz 6x6); a recarga do mesmo lote não duplica linhas. — tested by: azure/tests/sql/test_ctl_states.py (marker `sqlserver`)
- [x] `ac3` O lint `sqlglot` passa em todos os scripts novos. — tested by: azure/tests/test_sqlglot_lint.py::test_repo_scripts
- [ ] `ac4` Aplicação dos scripts num Synapse real: **pendente com a conta**. — tested by: teste do Synapse (task 18)

## Notes

Gate pesado (container local, `-m sqlserver`). Rule: `.claude/rules/azure-warehouse-sql.md`. Os scripts antigos `synapse_copy_merge.sql` e `stream_analytics_query.sql` são referência, não base.

### Fechamento (2026-11-21)

- **Gate:** `ruff`, `mypy` e `pytest -q azure/tests` verdes; gate pesado `pytest -m sqlserver azure/tests/sql` com 62 testes verdes num SQL Server 2022 descartável (`--rm`, sem volume, só em `127.0.0.1`, parado ao fim). Checagem de mutação feita (remover a validação de transição derruba 8 testes). Evidence-gate: ac1 a ac3 com exit 0; **ac4 pendente com a conta** (aplicação dos scripts num Synapse real, task 18).
- **Revisor:** aprovado com ressalvas, sem bloqueante. Tratadas: atribuição por `SET ... = (subconsulta)` (falha, em vez de escolher uma linha, se a chave duplicar); estado gravado na grafia canônica; log conferido como conjunto (o `IDENTITY` do Synapse não garante ordem); matriz 6x6 de pares de estados; testes rodam **sem chaves primárias**, como no Synapse (`keep_keys=False`), de modo que a unicidade depende só dos procedures; parser do adaptador mascara comentários e literais e falha em `WITH (` sem fechar; premissas e pontos do D19 documentados no cabeçalho do script 003. A matriz 6x6 pegou um bug introduzido pela própria correção (`descoberto` nunca é destino, e o procedure o tratava como inválido).
- **O que o SQL Server local NÃO prova (fica para o teste do Synapse, D19):** `THROW`; `SET @v = (subconsulta)`; `RETURN` dentro do procedure; valores padrão de parâmetros; `IDENTITY` em tabela `ROUND_ROBIN HEAP`; `INSERT ... SELECT ... UNION ALL ... WHERE NOT EXISTS` em tabela `REPLICATE`; `DROP`/`CREATE` de procedures e views (alternativa: `CREATE OR ALTER`); a distribuição e as chaves `NOT ENFORCED`; `ROW_COUNT()` no lugar de `@@ROWCOUNT`, se for preciso.
- **Premissas (não impostas pelo banco):** concorrência 1 no ADF; "aplicado só depois do `dw`" é premissa do orquestrador (o procedure garante só a ordem `carregado` -> `aplicado`); o erro 50003 é defesa em profundidade, hoje inalcançável.
- **Ambiente:** `pymssql` instalado (declarado em `azure/requirements-test.txt`); imagem `mcr.microsoft.com/mssql/server:2022-latest` (2,2 GB) baixada no Docker.
