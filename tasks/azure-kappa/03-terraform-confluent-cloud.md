# Infraestrutura Terraform — Confluent Cloud na Azure

**Status:** done (2026-12-19)  
**Blocked by:** tasks/azure-kappa/01-harness-freios-e-cliente-operacao.md

## What to build

Criar o módulo Terraform em `azure/kappa/infra/` usando o provider `confluentinc/confluent` para provisionar na Azure (`brazilsouth` ou `eastus`): Environment com Stream Governance Essentials, Kafka Cluster Basic, API Keys segregadas (Kafka/Debezium e Schema Registry), Flink Compute Pool (`max_cfu` configurável, padrão `5`), pré-criação dos 12 tópicos (mais `curated.kappa_alertas_v2` opcional via flag de replay) com `cleanup.policy` e retenções explícitas, e compatibilidade `BACKWARD` nos subjects `curated.*`. Incluir `.tfvars.example` sem segredos.

## Acceptance criteria

- [ ] `ac1` `terraform fmt -check` e `terraform validate` passam sem erros (sem conta e sem `apply`).
- [ ] `ac2` Todos os 12 tópicos pré-criados com políticas corretas: `compact` em `ref.mongo.restaurant_profiles`, `raw.pg.ubereats.restaurants`, `raw.pg.ubereats.cities` e `curated.kappa_painel`; `delete` (7 dias) nos 6 transacionais, `raw.pg.heartbeat` e `curated.kappa_alertas`.
- [ ] `ac3` Compute Pool Flink declara `max_cfu <= 10` e nenhum Managed Connector da Confluent é declarado.
- [ ] `ac4` Teste estático garante zero referência a Event Hubs, ASA, Azure SQL, Cosmos DB, Databricks ou Azure Marketplace, e zero credencial real no repositório.

## Notes

Referência: [02-prd.md](../../.claude/projetos/azure-kappa/02-prd.md), seções 2, 3 e 5; [ADR 025](../../docs/adr/025-kappa-confluent-cloud-flink-e-debezium-server.md). Nenhum `terraform apply` nesta task.
