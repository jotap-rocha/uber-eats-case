# 04 — Índice de tasks (azure-lakehouse)

Arquivos em [tasks/azure-lakehouse/](../../../tasks/azure-lakehouse/). Ordem de implementação = numeração.
Criadas em 2026-12-02 pelo `/to-tasks` a partir do [PRD](02-prd.md) e do [harness](03-harness.md). Dashboard:
[tasks/README.md](../../../tasks/README.md).

**Gates:** 03 (prova do MinIO e do Airbyte) e 09 (prova vertical no `DEV`, com ponto de parada). Quem dispara o Airbyte, o Job e o
acesso ao MinIO é o usuário.

| # | Task | Status | Bloqueada por |
|---|---|---|---|
| 01 | [Infra de teste do Lakehouse](../../../tasks/azure-lakehouse/01-infra-de-teste-lakehouse.md) | done (2026-12-02) | none |
| 02 | [Freio do disparo do Job](../../../tasks/azure-lakehouse/02-freio-do-disparo-do-job.md) | done (2026-12-02) | 01 |
| 03 | [Prova do MinIO e do Airbyte (gate 1)](../../../tasks/azure-lakehouse/03-prova-do-minio-e-airbyte.md) | done (2026-12-06, ADR 024) | 01 |
| 04 | [Mapeamento Azure e inventário](../../../tasks/azure-lakehouse/04-mapeamento-azure-e-inventario.md) | done (2026-12-06) | 03 |
| 05 | [Referência congelada](../../../tasks/azure-lakehouse/05-referencia-congelada.md) | done (2026-12-03) | 01 |
| 06 | [Casos de mesa](../../../tasks/azure-lakehouse/06-casos-de-mesa.md) | done (2026-12-05) | 05 |
| 07 | [Matriz do veredito preenchida](../../../tasks/azure-lakehouse/07-matriz-do-veredito.md) | done (2026-12-03) | 05, 06 |
| 08 | [Contrato ODCS da Silver](../../../tasks/azure-lakehouse/08-contrato-odcs-da-silver.md) | done (2026-12-03) | 01 |
| 09 | [Prova vertical no DEV (gate 2)](../../../tasks/azure-lakehouse/09-prova-vertical-no-dev.md) | done (2026-12-08) | 03, 08 |
| 10 | [Bronze dos 11 conjuntos](../../../tasks/azure-lakehouse/10-bronze-dos-11-conjuntos.md) | in progress (ac1-ac3 ok; ac4-ac5 pendentes de execução no DEV) | 09 |
| 11 | [Silver base](../../../tasks/azure-lakehouse/11-silver-base.md) | in progress (ac1-ac4 ok; ac5 pendente de execução no DEV) | 10, 08 |
| 12 | [Silver: causa, cascata e entrega falhada](../../../tasks/azure-lakehouse/12-silver-causa-e-cascata.md) | in progress (ac1-ac2 ok; ac3-ac5 pendentes de execução no DEV) | 11 |
| 13 | [Silver: janelas, posição e status no tempo](../../../tasks/azure-lakehouse/13-silver-janelas-e-status.md) | in progress (ac2, ac5 ok; ac1, ac3, ac4 pendentes de execução no DEV) | 11, 07 |
| 14 | [Gold G1 e conferências A1 a A5](../../../tasks/azure-lakehouse/14-gold-g1-e-conferencias.md) | in progress (ac1 ok; ac2-ac7 pendentes de execução no DEV) | 06, 07, 12, 13 |
| 15 | [Gold G3 e conferência A7](../../../tasks/azure-lakehouse/15-gold-g3-rupturas.md) | in progress (ac2, ac5 ok; ac1, ac3, ac4 pendentes de execução no DEV) | 07, 11 |
| 16 | [Gold G2 e conferência A6](../../../tasks/azure-lakehouse/16-gold-g2-marca-exata.md) | in progress (ac1-ac5 ok; ac6 pendente de execução no DEV) | 14 |
| 17 | [Job completo, A9, C1 e grants](../../../tasks/azure-lakehouse/17-job-completo-e-a9.md) | in progress (ac1, ac2, ac7 ok; ac3-ac6 pendentes de execução no DEV) | 14, 15, 16 |
| 18 | [Veredito e encerramento](../../../tasks/azure-lakehouse/18-veredito-e-encerramento.md) | not started | 17 |

## Convenção dos critérios

Python puro (exportador da referência, contrato ODCS, casos de mesa, relatórios) tem `pytest` em `azure/lakehouse/tests/`. O que roda no
Databricks Free Edition tem **conferência do Job** (`ctl.conferencias`) + **waiver humano** no manifesto do evidence-gate: não há teste local de Spark.
