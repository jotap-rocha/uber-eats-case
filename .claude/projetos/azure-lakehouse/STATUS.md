# STATUS — azure-lakehouse

**Projeto:** Lakehouse da Azure (Fase 1 do roadmap multi-cloud): pedidos perdidos (ADR 022), com
Bronze, Silver e Gold no Databricks sobre a landing do ADLS. Um dos 9 projetos `{cloud}-{arquitetura}`.  
**Slug:** azure-lakehouse  
**Iniciado em:** 2026-11-29  
**Tipo:** pipeline cloud (Azure Databricks serverless + ADLS; Airbyte local)  
**Fase atual:** 1 (grill) concluída em 2026-12-01; próxima: `harness-define` (sessão futura)

## SI assessment

Nível **a** (a confirmar): dado 100% sintético. Sem PII real e sem `[AVISO_LGPD]`. Bancos locais tratados como
produção; o agente nunca escreve em PRD. Detalhes nos invariantes do `CLAUDE.md`.

## Restrições desta fase

- Nada toca a Azure (ADR 015: a conta só abre com as três arquiteturas prontas sem conta).
- Não ligar gerador, simulador nem Airbyte.
- Mudanças no gerador e no histórico viram **pendência para o `regeracao-f5`**, não execução daqui.
- Não alterar arquivos do `azure-warehouse` nem do `regeracao-f5`.

## Pendência cruzada: voltar à regeração

Item do checklist de encerramento (ver `.claude/projetos/azure-warehouse/PENDENCIA-REGERACAO.md`): levar a ADR 014
à `main` e avisar o usuário de que ele deve voltar à janela do `regeracao-f5`.

## Checklist de fases

| Fase | Artefato | Estado |
|---|---|---|
| 0 | [00-ideia.md](00-ideia.md) | ok (2026-11-29) |
| 1 | [01-grill.md](01-grill.md) + [ADR 022](../../../docs/adr/022-lakehouse-pedidos-perdidos-no-azure-databricks.md) | grill concluído (2026-12-01); falta o `harness-define` |
| 2 | 02-prd.md | não iniciado (fora desta sessão) |
| 3 | 03-harness.md | não iniciado |
| 4 | 04-tasks-index.md | não iniciado |
| 5 | build | não iniciado |
| 6 | 05-retro.md | não iniciado |
