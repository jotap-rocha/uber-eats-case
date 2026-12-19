# Tasks do projeto

Dashboard das tasks locais (`tasks/{slug}/NN-titulo.md`). O `{slug}` é o mesmo de `.claude/projetos/{slug}/`.

## Pastas

| Slug | Tasks | Estado | Índice |
|---|---|---|---|
| `regeracao-f5` | 01 a 20 | 01 a 16 feitas; **17 a 20 pausadas** (ver `.claude/projetos/azure-warehouse/PENDENCIA-REGERACAO.md`) | `.claude/projetos/regeracao-f5/04-tasks-index.md` |
| `azure-warehouse` | 01 a 22 | 01 a 08 feitas (02 a 05 e 07 com um critério pendente com a conta); demais `not started` (criadas em 2026-11-20) | [04-tasks-index.md](../.claude/projetos/azure-warehouse/04-tasks-index.md) |
| `azure-lakehouse` | 01 a 18 | **18/18 feitas** (veredito: `resolve`, `DEV` / `uber_eats`, 2026-12-11; `PRD` fora de escopo por decisão do usuário) | [04-tasks-index.md](../.claude/projetos/azure-lakehouse/04-tasks-index.md) |
| `azure-kappa` | 01 a 13 | **Etapa A sem conta concluída (01–06 `done`, 07 montada e pausada)** em 2026-12-19; **Etapa B (08–13) pausada** aguardando conta Confluent | [04-tasks-index.md](../.claude/projetos/azure-kappa/04-tasks-index.md) |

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

## azure-lakehouse

**Objetivo:** Lakehouse medalhão (Bronze, Silver, Gold) dos **pedidos perdidos** (a receita que não entrou), desenho Azure executado no
Databricks Free Edition com landing no MinIO ([ADR 023](../docs/adr/023-lakehouse-no-free-edition-com-landing-no-minio.md)), sem custo e sem conta Azure.

Convenção: o que depende de execução no Databricks fica como **pendente de execução** (com waiver humano no manifesto), nunca verde.
**Gate 1** = task 03 (prova do MinIO); **gate 2** = task 09 (prova vertical, com ponto de parada). O PR só abre na entrega final.

| # | Task | Status | Bloqueada por |
|---|---|---|---|
| 01 | [Infra de teste do Lakehouse](azure-lakehouse/01-infra-de-teste-lakehouse.md) | done (2026-12-02) | none |
| 02 | [Freio do disparo do Job](azure-lakehouse/02-freio-do-disparo-do-job.md) | done (2026-12-02) | 01 |
| 03 | [Prova do MinIO e do Airbyte (gate 1)](azure-lakehouse/03-prova-do-minio-e-airbyte.md) | done (2026-12-06, ADR 024) | 01 |
| 04 | [Mapeamento Azure e inventário](azure-lakehouse/04-mapeamento-azure-e-inventario.md) | done (2026-12-06) | 03 |
| 05 | [Referência congelada](azure-lakehouse/05-referencia-congelada.md) | done (2026-12-03) | 01 |
| 06 | [Casos de mesa](azure-lakehouse/06-casos-de-mesa.md) | done (2026-12-05) | 05 |
| 07 | [Matriz do veredito preenchida](azure-lakehouse/07-matriz-do-veredito.md) | done (2026-12-03) | 05, 06 |
| 08 | [Contrato ODCS da Silver](azure-lakehouse/08-contrato-odcs-da-silver.md) | done (2026-12-03) | 01 |
| 09 | [Prova vertical no DEV (gate 2)](azure-lakehouse/09-prova-vertical-no-dev.md) | done (2026-12-08) | 03, 08 |
| 10 | [Bronze dos 11 conjuntos](azure-lakehouse/10-bronze-dos-11-conjuntos.md) | done (2026-12-11) | 09 |
| 11 | [Silver base](azure-lakehouse/11-silver-base.md) | done (2026-12-11) | 10, 08 |
| 12 | [Silver: causa, cascata e entrega falhada](azure-lakehouse/12-silver-causa-e-cascata.md) | done (2026-12-11) | 11 |
| 13 | [Silver: janelas, posição e status no tempo](azure-lakehouse/13-silver-janelas-e-status.md) | done (2026-12-11) | 11, 07 |
| 14 | [Gold G1 e conferências A1 a A5](azure-lakehouse/14-gold-g1-e-conferencias.md) | done (2026-12-11) | 06, 07, 12, 13 |
| 15 | [Gold G3 e conferência A7](azure-lakehouse/15-gold-g3-rupturas.md) | done (2026-12-11) | 07, 11 |
| 16 | [Gold G2 e conferência A6](azure-lakehouse/16-gold-g2-marca-exata.md) | done (2026-12-11) | 14 |
| 17 | [Job completo, A9, C1 e grants](azure-lakehouse/17-job-completo-e-a9.md) | done (2026-12-11) | 14, 15, 16 |
| 18 | [Veredito e encerramento](azure-lakehouse/18-veredito-e-encerramento.md) | done (2026-12-11, veredito: resolve) | 17 |

## azure-kappa

**Objetivo:** Arquitetura Kappa pura na Onda Azure (**Confluent Cloud** Kafka Basic + Schema Registry Avro `BACKWARD` + **Apache Flink Serverless**, via trial independente em `confluent.io`, + **Debezium Server** local em 2 estágios; [ADR 025](../docs/adr/025-kappa-confluent-cloud-flink-e-debezium-server.md)), encerrando a entrega nos tópicos `curated.kappa_alertas` e `curated.kappa_painel`.

| # | Task | Status | Bloqueada por |
|---|---|---|---|
| 01 | [Harness, freios e cliente-operacao](azure-kappa/01-harness-freios-e-cliente-operacao.md) | done (2026-12-19) | none |
| 02 | [Contratos Avro e Schema Registry](azure-kappa/02-contratos-avro-e-schema-registry.md) | done (2026-12-19) | 01 |
| 03 | [Terraform Confluent Cloud (Azure)](azure-kappa/03-terraform-confluent-cloud.md) | done (2026-12-19) | 01 |
| 04 | [Configs Debezium Server (2 estágios)](azure-kappa/04-configs-debezium-server.md) | done (2026-12-19) | 01, 02 |
| 05 | [Scripts Flink SQL stateful e replay v2](azure-kappa/05-scripts-flink-sql.md) | done (2026-12-19) | 02, 04 |
| 06 | [Matriz do veredito e referência Postgres](azure-kappa/06-matriz-veredito-e-referencia-postgres.md) | done (2026-12-19) | 02, 05 |
| 07 | [Gate de abertura da conta Confluent](azure-kappa/07-gate-abertura-conta-confluent.md) | parcial, pausada (2026-12-19; aguarda regeracao-f5 e conta) | 03, 04, 05, 06 |
| 08 | [Provisionamento Confluent Cloud](azure-kappa/08-provisionamento-confluent-cloud.md) | not started | 07 |
| 09 | [Estágio 1: MongoDB → tópico compactado](azure-kappa/09-estagio1-mongodb-topico-compactado.md) | not started | 08 |
| 10 | [Estágio 2: PostgreSQL → tópicos raw](azure-kappa/10-estagio2-postgres-topicos-raw.md) | not started | 09 |
| 11 | [Flink SQL Serverless contínuo](azure-kappa/11-flink-sql-serverless-continuo.md) | not started | 10 |
| 12 | [Provas Kappa, replay A10 e veredito](azure-kappa/12-provas-kappa-replay-e-veredito.md) | not started | 11 |
| 13 | [Encerramento FinOps até o Dia 25](azure-kappa/13-encerramento-finops-dia-25.md) | not started | 12 |
