# 01 — Grill: azure-kappa

**Status:** **fechado** em 2026-12-19 (decisões arquiteturais e alinhamentos de domínio aprovados pelo usuário).  
**Escopo desta etapa:** desenho e definição detalhada de componentes, papéis, tabelas/tópicos consumidos e tópicos/contratos gerados (**sem execução em ambiente**).  
**ADR gerada:** [ADR 025](../../../docs/adr/025-kappa-confluent-cloud-flink-e-debezium-server.md) (revisa a infraestrutura da [ADR 012](../../../docs/adr/012-captura-dedicada-ao-kappa-na-fase-1.md) e da [ADR 021](../../../docs/adr/021-problema-do-kappa-falhas-sistemicas.md)).

---

## 1. Diretrizes de Escopo e Restrições (Regras Duras)

- **Objetivo:** Arquitetura Kappa fiel ao desenho original — **um único motor de streaming stateful (Apache Flink Serverless)** lendo e gravando no barramento de eventos (**Confluent Cloud na Azure**), encerrando o escopo na entrega dos tópicos curados (`curated.*`) com contrato no **Schema Registry (Avro / `BACKWARD`)**.
- **Proibido (fora de escopo):**
  - Nenhum banco de serving (sem Azure SQL Database, sem Cosmos DB, sem BI/Power BI ou app consumidor). O contrato termina nos tópicos `curated.*`.
  - Sem Spark Structured Streaming / Databricks (já coberto no `azure-lakehouse`).
  - Sem Azure Event Hubs e sem Azure Stream Analytics (ASA) nesta onda (justificativa no Dossiê de Evidências, seção 5).
  - Não contratar Confluent Cloud via Azure Marketplace (crédito do Azure Free Account não cobre Marketplace — usar conta trial independente em `confluent.io`, US$ 400 / 30 dias).
  - Não usar Managed Connectors da Confluent (cobram por task-hora + GB; usar Debezium Server local = US$ 0 de conector).
- **Multi-cloud preservado:** Confluent Cloud entra **exclusivamente na Onda Azure**. Fases seguintes usam stack nativa (AWS: MSK + Managed Service for Apache Flink; GCP: Pub/Sub + Cloud Dataflow).
- **Restrição de hardware local (execução em 2 estágios):** nunca rodar MongoDB, PostgreSQL e múltiplos serviços pesados simultaneamente:
  1. **Estágio 1:** subir MongoDB local + Debezium Server (perfil Mongo) → snapshot de `restaurant_profiles` para `ref.mongo.restaurant_profiles` (`compact`, retenção infinita) → **desligar MongoDB local e Debezium Mongo**.
  2. **Estágio 2:** rodar apenas PostgreSQL local + Debezium Server (perfil Postgres) durante os testes.

---

## 2. Topologia Alvo e Papéis dos Componentes

```text
[MÁQUINA LOCAL — Execução Sequencial]                  [CONFLUENT CLOUD — Azure brazilsouth / eastus]
                                                       (Cluster Basic + Stream Governance Essentials)

ESTÁGIO 1 (Liga -> Snapshot -> DESLIGA Mongo local):
[MongoDB: restaurant_profiles]
       │ (Change Stream / Snapshot)
       ▼
[Debezium Server (perfil Mongo)] ────────────────────► Topic: ref.mongo.restaurant_profiles
                                                       (cleanup.policy=compact | retenção infinita)
                                                                            │
ESTÁGIO 2 (Ativo durante os testes):                                        │
[PostgreSQL (6 tabelas transacionais)]                                      │
       │ (WAL / wal_level=logical)                                          │
       ▼                                                                    │
[Debezium Server (perfil Postgres)] ─────────────────► Topics: raw.pg.{tabela} (6 tópicos)
                                                       Topic:  raw.pg.heartbeat (1 tópico)
                                                       (cleanup.policy=delete | retenção 7d)
                                                                            │
                                                                            ▼
                                                       ┌─────────────────────────────────────────┐
                                                       │  Confluent Cloud for Apache Flink       │
                                                       │  (Serverless — Flink SQL / Compute Pool)│
                                                       │  • Event-Time + Watermarks              │
                                                       │  • Temporal Join (PG Stream + Mongo)    │
                                                       │  • Estado longo (turnos 4h+ / atrasos)  │
                                                       └────────────────────┬────────────────────┘
                                                                            │
                                                                            ▼
                                                       ┌─────────────────────────────────────────┐
                                                       │  ENTREGA FINAL (Contrato Público Kappa) │
                                                       │  • curated.kappa_alertas (append/delete)│
                                                       │  • curated.kappa_painel  (upsert/compact│
                                                       │  + Schema Registry (Avro / BACKWARD)    │
                                                       └─────────────────────────────────────────┘
```

| Componente | Onde roda | Papel exato na arquitetura |
|---|---|---|
| **MongoDB (`restaurant_profiles`)** | Local (Estágio 1, depois desligado) | Fonte estática das janelas de funcionamento dos restaurantes (replica set `rs0`). |
| **PostgreSQL (6 tabelas)** | Local (Estágio 2) | Fonte transacional CDC (`wal_level=logical`, `pgoutput`, publication explícita + slot dedicado). |
| **Debezium Server (perfil Mongo)** | Local (Estágio 1, Quarkus standalone) | Lê snapshot inicial do MongoDB e publica em Avro no tópico compactado `ref.mongo.restaurant_profiles`, sem exigir cluster Kafka Connect. |
| **Debezium Server (perfil Postgres)** | Local (Estágio 2, Quarkus standalone) | Lê WAL das 6 tabelas + heartbeat, grava offsets em arquivo local (`pg-offsets.dat`), exclui endereço/coordenadas de `deliveries` e publica em Avro nos tópicos `raw.pg.*`. |
| **Confluent Cloud — Kafka Cluster Basic (Azure)** | Cloud Azure (`brazilsouth` ou `eastus`) | Barramento de eventos unificado: guarda `ref.mongo.*` (compactado, retenção infinita), `raw.pg.*` (delete, 7 dias, base para replay A10) e `curated.*` (serving layer). |
| **Confluent Schema Registry (Stream Governance Essentials)** | Cloud Azure (grátis até 100 schemas) | Contrato público: valida schema ID a cada mensagem em Avro e impõe evolução `BACKWARD` em `curated.*`, desacoplando produtores de consumidores futuros. |
| **Confluent Cloud for Apache Flink (Serverless)** | Cloud Azure (Compute Pool, `max_cfu = 5` ou `10`) | Motor único stateful: event-time + watermarks, deduplicação, Temporal Join (`FOR SYSTEM_TIME AS OF`) com referência compactada do MongoDB, estado longo (turnos abertos, fila, alertas abertos), perda evitável e replay determinístico. |
| **Tópicos `curated.kappa_alertas` e `curated.kappa_painel`** | Cloud Azure (Kafka Basic) | **Serving layer / entrega final do Kappa**: contrato público em streaming consumível por qualquer cliente agnóstico (dashboards, monitoria, apps, conferência). |

---

## 3. Inventário de Tópicos e Políticas (Pré-criados via Terraform/CLI)

| Tópico | Origem / Escritor | `cleanup.policy` | Retenção | Partições | Papel |
|---|---|---|---|---|---|
| `ref.mongo.restaurant_profiles` | Debezium Server (Mongo) | `compact` | Infinita (`min.compaction.lag.ms=60000`) | 3 ou 6 | Cadastro/janelas de funcionamento versionado por `restaurant_id` |
| `raw.pg.public.orders` | Debezium Server (Postgres) | `delete` | 7 dias (`604800000` ms) | 6 | Cidade e compra do pedido |
| `raw.pg.public.restaurant_orders` | Debezium Server (Postgres) | `delete` | 7 dias | 6 | Restaurante, tempo estimado, chegada e retirada |
| `raw.pg.public.restaurant_order_status_transitions` | Debezium Server (Postgres) | `delete` | 7 dias | 6 | Histórico de transições do atendimento (RN-18) |
| `raw.pg.public.deliveries` | Debezium Server (Postgres) | `delete` | 7 dias | 6 | Prazo prometido e fim da entrega (sem endereço/lat/lon) |
| `raw.pg.public.driver_assignments` | Debezium Server (Postgres) | `delete` | 7 dias | 6 | Atribuição, desistência e liberação do motorista |
| `raw.pg.public.shifts` | Debezium Server (Postgres) | `delete` | 7 dias | 6 | Turno aberto e cidade do motorista |
| `raw.pg.heartbeat` | Debezium Server (Postgres) | `delete` | 7 dias | 1 | Mantém offset avançando e ajuda a detectar fonte parada (A8) |
| `curated.kappa_alertas` | Apache Flink SQL | `delete` | 7 dias | 6 | **Entrega 1 (append-only):** alertas disparados/encerrados + perda evitável (`event_type`) |
| `curated.kappa_painel` | Apache Flink SQL | `compact` | Infinita | 6 | **Entrega 2 (upsert por chave):** último estado vivo das entidades/sintomas do painel |

---

## 4. Fases de Execução Planejadas e FinOps

- **Fase 0 — Preparação local (relógio parado):** validar Postgres (`wal_level=logical`, `PUBLICATION`, `REPLICA IDENTITY`, usuário `REPLICATION`), MongoDB (`rs0`), fechar contrato Avro + regras stateful + Terraform (`confluentinc/confluent`) + `application.properties` + scripts `.sql` do Flink.
- **Fase 1 — Provisionamento na Confluent Cloud (início dos 30 dias):** conta direto em `confluent.io` (trial US$ 400), Environment com Stream Governance Essentials, Cluster Basic (Azure `brazilsouth`/`eastus`), API Keys segregadas (Kafka / Schema Registry), Compute Pool (`max_cfu = 5` ou `10`), pré-criação dos tópicos e compatibilidade `BACKWARD` em `curated.*`.
- **Fase 2 — Carga estática do MongoDB:** Estágio 1 (snapshot → conferência em `ref.mongo.restaurant_profiles` → desligar Mongo local e Debezium Mongo).
- **Fase 3 — Ingestão contínua do Postgres:** Estágio 2 (Postgres + simulador + Debezium Postgres com offset local).
- **Fase 4 — Processamento stateful no Flink SQL Serverless:** Watermarks, tabela versionada `ref.mongo.restaurant_profiles` (`changelog.mode = 'upsert'`), Temporal Join e regras de alerta/painel gravando em `curated.*`.
- **Fase 5 — Provas de validação:**
  - Teste de desacoplamento (2 consumer groups distintos lendo `curated.kappa_alertas` em momentos diferentes).
  - Teste de replay (A10): MongoDB local desligado, query Flink v2 com `'scan.startup.mode' = 'earliest-offset'` gravando em `curated.kappa_alertas_v2`.
- **Fase 6 — Protocolo de FinOps:** `STOP` em todos os statements Flink ao fim de cada sessão (escala a zero); sem Managed Connectors; controle de volume (storage Basic cobra pós-replicação 3×); **trava do Dia 25** (coletar evidências e destruir cluster + compute pool antes do dia 30).

---

## 5. Dossiê de Evidências (Por que Confluent Cloud + Flink em vez de Event Hubs + ASA)

1. **Sem Azure SQL como serving:** ASA não lê nativamente de Postgres/MongoDB e Reference Data via Azure SQL funciona por snapshots periódicos no Storage Account, não síncrono; banco OLTP intermediário quebra o desacoplamento do Kappa original.
2. **Event Hubs Standard — cotas rígidas reais:** embora Standard suporte Log Compaction (limite 1 GB/partição), trava em **10 event hubs por namespace** e **25 versões totais de schema** no Azure Schema Registry; subir para Premium salta para US$ 1,233/h por PU (~US$ 900/mês).
3. **Limitação real do ASA para estado complexo:** embora a janela máxima seja 7 dias, ASA não possui *Event-Time Timers* nativos para ausência de evento/silêncio e perde checkpoint em service upgrades/restarts manuais (obrigando replay de toda a maior janela sem emitir saída).
4. **HDInsight on AKS aposentado:** descontinuado em 2025-01-31 — não existe Flink PaaS nativo da Microsoft na Azure.
5. **Billing / Marketplace:** Azure Free Account (US$ 200) proíbe uso em ofertas do Marketplace; conta direta em `confluent.io` dá trial independente de US$ 400/30 dias (sem disputar crédito nem relógio com o `azure-warehouse`).
6. **Viabilidade Confluent Cloud na Azure:** Apache Flink GA em `brazilsouth` e `eastus`; Cluster Basic com 1º eCKU grátis + compaction + Exactly-Once; Flink ~US$ 0,21/CFU-h escalando a zero sem statements; Stream Governance Essentials com 100 schemas grátis.
7. **Debezium Server:** Quarkus standalone dispensa Kafka Connect e os 3 tópicos internos (`offsets.dat` local); tradeoff documentado: *at-least-once* e menor HA que Connect distribuído (aceito para estudo local; produção corporativa usaria Connect distribuído).

---

## 6. Decisões finais de domínio (fechadas em 2026-12-19)

1. **Tabelas do Postgres (schema real `ubereats`):**
   - **6 transacionais** (`cleanup.policy=delete`, retenção 7 dias): `ubereats.orders`, `ubereats.restaurant_orders`, `ubereats.restaurant_order_status_transitions`, `ubereats.deliveries`, `ubereats.driver_assignments`, `ubereats.shifts` (+ `raw.pg.heartbeat`).
   - **+2 referências pequenas** (`cleanup.policy=compact`, retenção infinita): `ubereats.restaurants` (`restaurant_id`, `name`, `city_id`, `cuisine_type`, `status`) e `ubereats.cities` (`city_id`, `name`, `state_code`), eliminando a limitação de exibir só IDs numéricos no painel e nos alertas.
   - **Higiene na captura (`column.exclude.list`):** excluir `deliveries.dropoff_{address,latitude,longitude}`, `orders.customer_id` e dados cadastrais sensíveis de `restaurants` (`cnpj`, `phone_number`, `address`, `postal_code`, `latitude`, `longitude`).
2. **Colunas do MongoDB e escopo sem dinheiro:** `ref.mongo.restaurant_profiles` carrega apenas `restaurant_id` e janelas de funcionamento (horário de Brasília); nenhum valor monetário (`total_amount`) entra no Kappa (dinheiro pertence ao Warehouse).
3. **Watermark e alertas da v1:**
   - **Watermark:** `INTERVAL '30' SECOND` (tolerância a evento atrasado mantida da ADR 021), respeitando `TIMESTAMP WITHOUT TIME ZONE` em `America/Sao_Paulo` (L0 #4).
   - **4 alertas em `curated.kappa_alertas` (`event_type`):**
     1. `RESTAURANT_UNRESPONSIVE` (ADR 021): 2+ rejeições seguidas por `analysis_timeout` em até 15 min sem resposta entre elas; encerra ao responder ou no fim da janela do MongoDB.
     2. `CITY_NO_DRIVERS` (ADR 021): 5+ entregas esperando motorista há > 3 min; encerra quando fila < 3.
     3. `RESTAURANT_PREP_DELAY_SERIES` (evolução prevista na ADR 021): 3+ atendimentos do mesmo restaurante passando de `estimated_prep_min * 1.5` em janela de 30 min.
     4. `DRIVER_STALE_SHIFT` (prova de estado longo / ausência de evento no Flink): motorista com turno `open` há > 4 horas sem atribuição/evento novo.
   - **Painel em `curated.kappa_painel` (`compact`/upsert):** estado vivo das entidades e sintomas (perguntas 3 a 8 da ADR 021), enriquecidos com nome do restaurante e nome/UF da cidade.
