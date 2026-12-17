# STATUS — azure-lakehouse

**Projeto:** Lakehouse da Azure (Fase 1 do roadmap multi-cloud): pedidos perdidos (ADR 022), com
Bronze, Silver e Gold no Databricks sobre `uber_eats`. Um dos 9 projetos `{cloud}-{arquitetura}`.  
**Slug:** azure-lakehouse  
**Iniciado em:** 2026-11-29  
**Concluído em:** 2026-12-11  
**Tipo:** pipeline (desenho Azure; executado no Databricks Free Edition `DEV` com ingestão direta Airbyte via Service Principal OAuth — ADR 024)  

## Fase atual: CONCLUÍDO — Projeto arquivado

## Resultado final
Entregue o medalhão completo em `uber_eats` (`11` Bronze, `11` Silver base + causa/cascata + janelas + intervalos de status, `3` Gold — `gold_atendimentos_perdidos`, `gold_restaurantes_perda_mensal`, `gold_rupturas_estoque`), validado no Databricks Free Edition `DEV` com **38/38 conferências PASS**, **A1–A9 = 0 divergências** (incluindo A9 bit a bit idêntico em 2ª execução *Full refresh*), **C1 = 0 diffs** e **13/13 casos de mesa**. Veredito `cliente-retencao`: **resolve** ([`azure/docs/VEREDITO_LAKEHOUSE.md`](../../../azure/docs/VEREDITO_LAKEHOUSE.md)). Ambiente `PRD` mantido fora de escopo por decisão do usuário.

## SI assessment

Nível **a**, **confirmado em 2026-12-02**: dado 100% sintético. Sem PII real e sem `[AVISO_LGPD]`. Bancos locais tratados como produção; nenhuma escrita em `PRD`.

## Pendência cruzada: voltar à regeração

Lembrete entregue ao usuário no encerramento: retornar à janela do `regeracao-f5` (tasks 17–20 pausadas; ver `.claude/projetos/azure-warehouse/PENDENCIA-REGERACAO.md`).

## Checklist de fases

- [x] 0. Ideia ([00-ideia.md](00-ideia.md)) — 2026-11-29
- [x] 1. Grill + Define ([01-grill.md](01-grill.md), [ADR 022](../../../docs/adr/022-lakehouse-pedidos-perdidos-no-azure-databricks.md)) — 2026-12-02
- [x] 2. PRD ([02-prd.md](02-prd.md), [ADR 023](../../../docs/adr/023-lakehouse-no-free-edition-com-landing-no-minio.md)) — 2026-12-02
- [x] 3. Harness ([03-harness.md](03-harness.md)) — 2026-12-02
- [x] 4. Tasks ([04-tasks-index.md](04-tasks-index.md)) — 18 tasks criadas em 2026-12-02
- [x] 5. Build — 18/18 tasks `done` (2026-12-11; Gates 1 e 2 aprovados; ADR 024; 87/87 critérios no `evidence_gate`)
- [x] 6. Ship / retrospectiva ([05-retro.md](05-retro.md)) — 2026-12-11
