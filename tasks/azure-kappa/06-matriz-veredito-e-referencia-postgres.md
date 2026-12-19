# Matriz do veredito e consultas de referência no Postgres

**Status:** done (2026-12-19)  
**Blocked by:** tasks/azure-kappa/02-contratos-avro-e-schema-registry.md, tasks/azure-kappa/05-scripts-flink-sql.md

## What to build

Criar `azure/docs/MATRIZ_VEREDITO_OPERACAO.md` cobrindo Perguntas 1–9, Critérios A1–A10 (ADR 021) e C1–C3 (Avro `BACKWARD`, desacoplamento 2 consumer groups, alertas estendidos), e escrever as consultas SQL de referência somente leitura em `azure/kappa/matrix/reference_queries.sql` (calculadas direto no Postgres para conferir o Kappa sem nunca alimentá-lo), além do script somente leitura de auditoria que compara a saída de `curated.*` contra a referência.

## Acceptance criteria

- [ ] `ac1` `azure/docs/MATRIZ_VEREDITO_OPERACAO.md` possui linha explícita (critério, esperado, tolerância, evidência) para A1–A10 e C1–C3, pronta para o `cliente-operacao`.
- [ ] `ac2` `azure/kappa/matrix/reference_queries.sql` roda em modo somente leitura (`READ ONLY`), usa apenas tabelas `ubereats.*` e o snapshot de janelas do MongoDB, sem expor registros crus de `customers`/`drivers`.
- [ ] `ac3` Testes locais validam a completude da matriz contra a seção 3 de `OBJETIVOS_DE_NEGOCIO_POR_ARQUITETURA.md` e contra o PRD.

## Notes

Referência: [02-prd.md](../../.claude/projetos/azure-kappa/02-prd.md), seção 8; [03-harness.md](../../.claude/projetos/azure-kappa/03-harness.md), decisão 5.
