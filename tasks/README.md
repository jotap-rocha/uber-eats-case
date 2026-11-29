# Tasks do projeto

Dashboard das tasks locais (`tasks/{slug}/NN-titulo.md`). O `{slug}` é o mesmo de `.claude/projetos/{slug}/`.

## Pastas

| Slug | Tasks | Estado | Índice |
|---|---|---|---|
| `regeracao-f5` | 01 a 20 | 01 a 16 feitas; **17 a 20 pausadas** (ver `.claude/projetos/azure-warehouse/PENDENCIA-REGERACAO.md`) | `.claude/projetos/regeracao-f5/04-tasks-index.md` |
| `azure-warehouse` | 01 a 22 | 01 a 08 feitas (02 a 05 e 07 com um critério pendente com a conta); demais `not started` (criadas em 2026-11-20) | [04-tasks-index.md](../.claude/projetos/azure-warehouse/04-tasks-index.md) |

## azure-warehouse

**Objetivo:** Warehouse Kimball na Azure (Synapse Dedicated DW100c + ADLS, carga pelo ADF, ingestão pelo Airbyte local)
que resolve o fechamento financeiro, sem estourar o crédito da free account (teto do Warehouse: US$ 20).

Convenção: o que depende da conta Azure fica como **pendente com a conta**, nunca verde. A conta só abre depois da
task 17.

| # | Task | Status | Bloqueada por |
|---|---|---|---|
| 01 | [Infra de teste do Warehouse Azure](azure-warehouse/01-infra-de-teste.md) | done (2026-11-20) | none |
| 02 | [Terraform base (RG, landing, budget)](azure-warehouse/02-terraform-base.md) | done, ac5 pendente com a conta (2026-11-21) | 01 |
| 03 | [Terraform warehouse (Synapse, RBAC)](azure-warehouse/03-terraform-warehouse.md) | done, ac5 pendente com a conta (2026-11-21) | 02 |
| 04 | [Schemas SQL e máquina de estados do ctl](azure-warehouse/04-schemas-sql-e-ctl.md) | done, ac4 pendente com a conta (2026-11-21) | 01 |
| 05 | [Pausa de emergência e estado do pool](azure-warehouse/05-pausa-de-emergencia.md) | done, ac5 pendente com a conta (2026-11-21) | 01 |
| 06 | [Confirmar DELETE no simulador](azure-warehouse/06-confirmar-delete-simulador.md) | done (2026-11-21) | none |
| 07 | [Pipeline do ADF no Terraform](azure-warehouse/07-pipeline-adf-terraform.md) | done, ac6 pendente com a conta (2026-11-21) | 03, 04 |
| 08 | [Medição de volume do histórico](azure-warehouse/08-medicao-de-volume.md) | done (2026-11-21) | 01 |
| 09 | [Prova local do Airbyte](azure-warehouse/09-prova-local-airbyte.md) | done (ac2 pendente) | 08 |
| 10 | [Carga da stg (COPY, rejeitadas, limite)](azure-warehouse/10-carga-da-stg.md) | done (ac6 pendente com a conta) | 04, 09 |
| 11 | [Contrato CDC e deduplicação](azure-warehouse/11-contrato-cdc-e-dedup.md) | done | 10 |
| 12 | [Reconciliação monetária](azure-warehouse/12-reconciliacao-monetaria.md) | done (ac4 pendente com a conta) | 10 |
| 13 | [Acompanhar esteira github-cd (stub)](azure-warehouse/13-esteira-github-cd-stub.md) | deferred (depois da conta, ADR 020) | conta + 18; externo (`github-cd`) |
| 14 | [Modelagem do dw (etapa B)](azure-warehouse/14-modelagem-do-dw.md) | done | 08, 09 |
| 15 | [Scripts do dw e testes da RN-33](azure-warehouse/15-scripts-do-dw.md) | done (ac7 pendente com a conta) | 11, 14 |
| 16 | [Matriz do veredito preenchida](azure-warehouse/16-matriz-do-veredito.md) | done (ac4 pendente com a conta) | 12, 15 |
| 17 | [Gate de abertura da conta Azure](azure-warehouse/17-gate-de-abertura-da-conta.md) | parcial, pausada (ac2 pronto; resto aguarda Lakehouse, Kappa e o usuário) | 07, 09, 16 |
| 18 | [Teste do Synapse (D19)](azure-warehouse/18-teste-do-synapse.md) | not started | 17 |
| 19 | [Apply de base e warehouse](azure-warehouse/19-apply-base-e-warehouse.md) | not started | 18 |
| 20 | [SAS e sync do Airbyte para a landing](azure-warehouse/20-sas-e-sync-airbyte.md) | not started | 19 |
| 21 | [Cargas pelo ADF (1 a 3)](azure-warehouse/21-cargas-pelo-adf.md) | not started | 20 |
| 22 | [Veredito e encerramento](azure-warehouse/22-veredito-e-encerramento.md) | not started | 21 |

Fases: **Etapa A** (01 a 13) e **Etapa B** (14 a 16) antes da conta; gate 17; **com a conta** 18 a 22 (a 18 é a
primeira após o cadastro). Podem começar já: 01, 06 (sem bloqueio) e, depois da 01, 02, 04, 05 e 08.
