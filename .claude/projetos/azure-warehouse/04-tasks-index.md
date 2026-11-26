# 04 — Índice de tasks (azure-warehouse)

Arquivos em [tasks/azure-warehouse/](../../../tasks/azure-warehouse/). Ordem de implementação = numeração.
Criadas em 2026-11-20 pelo `/to-tasks` a partir do [PRD](02-prd.md) e do [harness](03-harness.md). Dashboard:
[tasks/README.md](../../../tasks/README.md).

**Progresso:** 01 a 12 e 14 a 16 feitas (02 a 05, 07, 10 e 12 com um critério pendente com a conta; 09 com o ac2 pendente da ingestão de produção). A 17 (gate) está montada e **pausada** até as três arquiteturas ficarem prontas; a 13 (esteira) ficou para depois da conta (ADR 020).

Regra: o que depende da conta Azure é **pendente com a conta**, nunca verde. A conta só abre depois da task 17.

## Etapa A, sem conta

| # | Task | Bloqueada por | Gate |
|---|---|---|---|
| 01 | [Infra de teste](../../../tasks/azure-warehouse/01-infra-de-teste.md) | none | leve |
| 02 | [Terraform base](../../../tasks/azure-warehouse/02-terraform-base.md) | 01 | leve |
| 03 | [Terraform warehouse](../../../tasks/azure-warehouse/03-terraform-warehouse.md) | 02 | leve |
| 04 | [Schemas SQL e ctl](../../../tasks/azure-warehouse/04-schemas-sql-e-ctl.md) | 01 | pesado |
| 05 | [Pausa de emergência e estado do pool](../../../tasks/azure-warehouse/05-pausa-de-emergencia.md) | 01 | leve |
| 06 | [Confirmar DELETE no simulador](../../../tasks/azure-warehouse/06-confirmar-delete-simulador.md) | none | leve |
| 07 | [Pipeline do ADF no Terraform](../../../tasks/azure-warehouse/07-pipeline-adf-terraform.md) | 03, 04 | leve |
| 08 | [Medição de volume](../../../tasks/azure-warehouse/08-medicao-de-volume.md) | 01 | leve |
| 09 | [Prova local do Airbyte](../../../tasks/azure-warehouse/09-prova-local-airbyte.md) | 08 | leve (execução assistida) |
| 10 | [Carga da stg](../../../tasks/azure-warehouse/10-carga-da-stg.md) | 04, 09 | pesado |
| 11 | [Contrato CDC e dedup](../../../tasks/azure-warehouse/11-contrato-cdc-e-dedup.md) | 10 | pesado |
| 12 | [Reconciliação monetária](../../../tasks/azure-warehouse/12-reconciliacao-monetaria.md) | 10 | pesado |
| 13 | [Acompanhar esteira github-cd](../../../tasks/azure-warehouse/13-esteira-github-cd-stub.md) | externo | waiver |

## Etapa B, sem conta

| # | Task | Bloqueada por | Gate |
|---|---|---|---|
| 14 | [Modelagem do dw](../../../tasks/azure-warehouse/14-modelagem-do-dw.md) | 08, 09 | leve |
| 15 | [Scripts do dw e RN-33](../../../tasks/azure-warehouse/15-scripts-do-dw.md) | 11, 14 | pesado |
| 16 | [Matriz do veredito](../../../tasks/azure-warehouse/16-matriz-do-veredito.md) | 12, 15 | pesado |
| 17 | [Gate de abertura da conta](../../../tasks/azure-warehouse/17-gate-de-abertura-da-conta.md) | 07, 09, 13, 16 | waiver |

## Com a conta (30 dias)

| # | Task | Bloqueada por |
|---|---|---|
| 18 | [Teste do Synapse (D19)](../../../tasks/azure-warehouse/18-teste-do-synapse.md) | 17 |
| 19 | [Apply de base e warehouse](../../../tasks/azure-warehouse/19-apply-base-e-warehouse.md) | 18 |
| 20 | [SAS e sync do Airbyte](../../../tasks/azure-warehouse/20-sas-e-sync-airbyte.md) | 19 |
| 21 | [Cargas pelo ADF](../../../tasks/azure-warehouse/21-cargas-pelo-adf.md) | 20 |
| 22 | [Veredito e encerramento](../../../tasks/azure-warehouse/22-veredito-e-encerramento.md) | 21 |

## Decisões desta fase

- **Ordem corrigida:** a prova do Airbyte (09) precede a carga da `stg` (10), o contrato CDC (11) e a reconciliação
  (12), porque define o contrato real da `stg`. A modelagem do `dw` (14) não depende da saída do Airbyte, só da
  granularidade do SCD2 do Oracle.
- **O histórico de 1 ano já existe** (`regeracao-f5`, tasks 1 a 16), então 08 e 09 não esperam geração.
- **Task 13 é acompanhamento** da esteira `github-cd`, não construção; adiada para depois da conta (ADR 020).
- **Gate pesado (container SQL Server local) nas tasks 04, 10, 11, 12, 15 e 16:** as 15 e 16 estendem a opção C
  (cinco peças de lógica) aos testes de negócio do `dw` sobre fixtures. Ver `03-harness.md`.
- Pendência cruzada: [PENDENCIA-REGERACAO.md](PENDENCIA-REGERACAO.md).
