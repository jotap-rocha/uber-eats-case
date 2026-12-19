---
# Pergunta que responde: "como o Kappa da Onda Azure (Confluent Cloud + Apache Flink Serverless + Debezium Server) deve ser desenhado, configurado e validado?"
# Quem lê: `iac-engineer`, `data-contracts-engineer`, `cliente-operacao`, qualquer agente que edite `azure/kappa/**`.
# Fonte: PRD azure-kappa (.claude/projetos/azure-kappa/02-prd.md), ADRs 021 e 025, CLAUDE.md (invariantes).
paths:
  - "azure/kappa/**"
  - "azure/docs/MATRIZ_VEREDITO_OPERACAO.md"
  - "azure/docs/GATE_CONTA_CONFLUENT.md"
---

# Kappa na Onda Azure (Confluent Cloud + Apache Flink Serverless + Debezium Server)

Valem os invariantes de custo, ambiente e dados do `CLAUDE.md`. Aqui ficam as regras duras da [ADR 025](../../docs/adr/025-kappa-confluent-cloud-flink-e-debezium-server.md).

## Proibições duras (fora de escopo)

- **Nenhum banco de serving:** proibido sugerir ou provisionar Azure SQL Database, Cosmos DB, Power BI ou app consumidor. O contrato público termina nos tópicos `curated.kappa_alertas` e `curated.kappa_painel` com Schema Registry Avro (`BACKWARD`).
- **Sem Event Hubs nem Azure Stream Analytics (ASA)** na Onda Azure (substituídos pela ADR 025).
- **Sem Spark Structured Streaming nem Databricks** (já coberto no `azure-lakehouse`).
- **Sem Azure Marketplace:** o crédito da Azure Free Account proíbe Marketplace. A conta trial Confluent (US$ 400 / 30 dias) é criada diretamente em `confluent.io`.
- **Sem Managed Connectors da Confluent:** usar Debezium Server local (US$ 0 de conector).
- **Sem dinheiro e sem Oracle:** nenhum campo monetário (`total_amount`, `price`, `fee`) entra no Kappa; Oracle (`customers`, `drivers`) fica fora.

## Fontes, schema e higiene

- **Schema real do Postgres:** `ubereats` (nunca `public`).
- **8 tabelas do Postgres:** 6 transacionais (`orders`, `restaurant_orders`, `restaurant_order_status_transitions`, `deliveries`, `driver_assignments`, `shifts` → `delete`, 7 dias) + 2 de referência (`restaurants`, `cities` → `compact`, retenção infinita) + `raw.pg.heartbeat`.
- **Exclusão obrigatória na origem (`column.exclude.list`):** `ubereats.deliveries.dropoff_{address,latitude,longitude}`, `ubereats.orders.customer_id` e `ubereats.restaurants.{cnpj,phone_number,address,postal_code,latitude,longitude}`.
- **MongoDB (`restaurant_profiles`):** somente `restaurant_id` e janelas de funcionamento (horário de Brasília), sem cardápio, em `ref.mongo.restaurant_profiles` (`compact`, retenção infinita).
- **Fuso e Watermark:** todas as colunas `timestamp` do Postgres são `TIMESTAMP WITHOUT TIME ZONE` em `America/Sao_Paulo` (L0 #4). Watermark obrigatório: `INTERVAL '30' SECOND`.

## Hardware local — protocolo em 2 estágios

- Nunca rodar MongoDB, PostgreSQL e múltiplos serviços pesados simultaneamente:
  1. **Estágio 1:** MongoDB local + Debezium Server (`mongo-stage1`) → snapshot para `ref.mongo.restaurant_profiles` → **desligar MongoDB local e Debezium Mongo**.
  2. **Estágio 2:** PostgreSQL local + simulador + Debezium Server (`postgres-stage2`, offset local em `/debezium/data/pg-offsets.dat`).

## FinOps e encerramento de sessão

- Compute Pool Flink com teto conservador (`max_cfu <= 10`).
- **Ao fim de toda sessão com statements ativos:** executar `STOP` em todos os statements Flink (escala a zero) e conferir que nenhum statement ficou rodando.
- **Trava do Dia 25:** coletar evidências e destruir cluster + compute pool (`terraform destroy`, sempre com confirmação do usuário) antes do dia 30 do trial.
- **Segredos fora do git:** API keys Kafka/Schema Registry e credenciais locais nunca entram no repositório.
