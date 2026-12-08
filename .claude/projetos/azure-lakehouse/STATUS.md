# STATUS — azure-lakehouse

**Projeto:** Lakehouse da Azure (Fase 1 do roadmap multi-cloud): pedidos perdidos (ADR 022), com
Bronze, Silver e Gold no Databricks sobre a landing do ADLS. Um dos 9 projetos `{cloud}-{arquitetura}`.  
**Slug:** azure-lakehouse  
**Iniciado em:** 2026-11-29  
**Tipo:** pipeline (desenho Azure; executado no Databricks Free Edition com landing no MinIO; Airbyte local)  
**Fase atual:** 1 (grill) concluída em 2026-12-01 e estruturada pelo `harness-define` em 2026-12-02; `harness-design`
(PRD e harness) feito em 2026-12-02; tasks criadas (fase 4); próxima: build, começando pela task 01 e pela prova do MinIO (03)

## SI assessment

Nível **a**, **confirmado em 2026-12-02**: dado 100% sintético. Sem PII real e sem `[AVISO_LGPD]`. Bancos locais tratados como
produção; o agente nunca escreve em PRD. Detalhes nos invariantes do `CLAUDE.md`.

## Restrições desta fase

- Nada toca a Azure: o Lakehouse não usa conta Azure (ADR 023). Não ligar gerador nem simulador; o Airbyte e a exposição do MinIO só o usuário dispara.
- Não ligar gerador, simulador nem Airbyte.
- Mudanças no gerador e no histórico viram **pendência para o `regeracao-f5`**, não execução daqui.
- Não alterar arquivos do `azure-warehouse` nem do `regeracao-f5`.

## Pendência cruzada: voltar à regeração

Item do checklist de encerramento (ver `.claude/projetos/azure-warehouse/PENDENCIA-REGERACAO.md`): avisar o usuário de
que ele deve voltar à janela do `regeracao-f5`. A ADR 014 **já está na `main`** (conferido em 2026-12-02).

## Checklist de fases

| Fase | Artefato | Estado |
|---|---|---|
| 0 | [00-ideia.md](00-ideia.md) | ok (2026-11-29) |
| 1 | [01-grill.md](01-grill.md) + [ADR 022](../../../docs/adr/022-lakehouse-pedidos-perdidos-no-azure-databricks.md) | grill concluído (2026-12-01); `harness-define` feito (2026-12-02); juiz adversarial: manual, a cargo do usuário (copia o `01-grill.md`; a crítica pode ser salva em `01b-judge.md`) |
| 2 | [02-prd.md](02-prd.md) | gerado e **revisado em 2026-12-02** após o juiz adversarial manual (GPT e Gemini; [triagem](02b-triagem.md)); **reescrito em 2026-12-02 para Free Edition + landing no MinIO** ([ADR 023](../../../docs/adr/023-lakehouse-no-free-edition-com-landing-no-minio.md), condicionada à prova do MinIO); R3 e R4 decididos; sem decisões abertas |
| 3 | [03-harness.md](03-harness.md) | gerado e ajustado em 2026-12-02 (sem commit); decisões são propostas, sem entrevista; ordem de tasks começa pela prova do MinIO |
| 4 | [04-tasks-index.md](04-tasks-index.md) | 18 tasks criadas em 2026-12-02 (sem commit); próxima: task 01 e a prova do MinIO (03) |
| 5 | build | em andamento (2026-12-08): tasks 01–09 `done`; **Gate 1** (ADR 024) e **Gate 2** (prova vertical 4/4 verde no DEV, consumo baixo sem alerta de cota) **aprovados**; decisão do usuário: seguir para Tasks 10–18 no catálogo `uber_eats` (schemas `bronze`, `silver`, `gold`, `ctl` sem prefixo `lh_`, tabelas `<layer>_<tabela_original>` e `gold_<objetivo>`) |
| 6 | 05-retro.md | não iniciado |
