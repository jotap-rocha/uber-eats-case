# 04 — Índice de tasks (azure-kappa)

Arquivos em [tasks/azure-kappa/](../../../tasks/azure-kappa/). Ordem de implementação = numeração.  
Criadas em 2026-12-19 a partir do [PRD](02-prd.md), do [harness](03-harness.md) e da [ADR 025](../../../docs/adr/025-kappa-confluent-cloud-flink-e-debezium-server.md). Dashboard: [tasks/README.md](../../../tasks/README.md).

**Progresso:** **Etapa A concluída (01 a 06 `done`, 07 montada e pausada)** em 2026-12-19; **Etapa B (08 a 13) pausada** até a abertura da conta trial em `confluent.io` pelo usuário.

**Regra:** o que depende do trial Confluent Cloud (`confluent.io`, US$ 400 / 30 dias, independente da Azure Free Account) fica na **Etapa B** e só começa depois do gate da task 07.

## Etapa A — Sem conta (relógio parado)

| # | Task | Bloqueada por | Gate |
|---|---|---|---|
| 01 | [Harness, freios e cliente-operacao](../../../tasks/azure-kappa/01-harness-freios-e-cliente-operacao.md) | none | leve |
| 02 | [Contratos Avro e Schema Registry](../../../tasks/azure-kappa/02-contratos-avro-e-schema-registry.md) | 01 | leve |
| 03 | [Terraform Confluent Cloud (Azure)](../../../tasks/azure-kappa/03-terraform-confluent-cloud.md) | 01 | leve (`fmt/validate`) |
| 04 | [Configs Debezium Server (2 estágios)](../../../tasks/azure-kappa/04-configs-debezium-server.md) | 01, 02 | leve |
| 05 | [Scripts Flink SQL stateful e replay v2](../../../tasks/azure-kappa/05-scripts-flink-sql.md) | 02, 04 | leve |
| 06 | [Matriz do veredito e referência Postgres](../../../tasks/azure-kappa/06-matriz-veredito-e-referencia-postgres.md) | 02, 05 | leve |
| 07 | [Gate de abertura da conta Confluent](../../../tasks/azure-kappa/07-gate-abertura-conta-confluent.md) | 03, 04, 05, 06 | waiver humano |

## Etapa B — Com trial Confluent Cloud (30 dias, trava no Dia 25)

| # | Task | Bloqueada por | Gate |
|---|---|---|---|
| 08 | [Provisionamento Confluent Cloud](../../../tasks/azure-kappa/08-provisionamento-confluent-cloud.md) | 07 | cloud (`plan` + ok) |
| 09 | [Estágio 1: MongoDB → tópico compactado](../../../tasks/azure-kappa/09-estagio1-mongodb-topico-compactado.md) | 08 | cloud + local (desliga Mongo) |
| 10 | [Estágio 2: PostgreSQL → tópicos raw](../../../tasks/azure-kappa/10-estagio2-postgres-topicos-raw.md) | 09 | cloud + local |
| 11 | [Flink SQL Serverless contínuo](../../../tasks/azure-kappa/11-flink-sql-serverless-continuo.md) | 10 | cloud (`STOP` no fim) |
| 12 | [Provas Kappa, replay A10 e veredito](../../../tasks/azure-kappa/12-provas-kappa-replay-e-veredito.md) | 11 | `cliente-operacao` |
| 13 | [Encerramento FinOps até o Dia 25](../../../tasks/azure-kappa/13-encerramento-finops-dia-25.md) | 12 | `destroy` + ok |

## Dependências externas registradas

- **Pendência para `regeracao-f5`:** cenários de falha dirigidos no simulador (restaurante X ignorando tudo com ~1 pedido/2 min; cidade Y parando de abrir turnos) + ajuste de `shm_size` do `postgres-ubereats`. Conferida no gate da task 07 antes de abrir a conta em `confluent.io`.
- **Independência da Azure Free Account:** como o trial Confluent (`confluent.io`) é independente, a Etapa B do `azure-kappa` não compete por crédito nem relógio com o `azure-warehouse`.
