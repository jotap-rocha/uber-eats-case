# azure-kappa — PRD (Especificação Detalhada da Arquitetura)

**Gerado em:** 2026-12-19  
**Fontes:** [00-ideia.md](00-ideia.md), [01-grill.md](01-grill.md), [ADR 021](../../../docs/adr/021-problema-do-kappa-falhas-sistemicas.md), [ADR 025](../../../docs/adr/025-kappa-confluent-cloud-flink-e-debezium-server.md), [seção 3 de OBJETIVOS_DE_NEGOCIO_POR_ARQUITETURA.md](../../../shared/docs/OBJETIVOS_DE_NEGOCIO_POR_ARQUITETURA.md) e DDLs reais em `shared/sql/postgres/01_catalogo.sql` e `02_operacao.sql`.  
**Modo desta etapa:** **somente desenho e definição detalhada** (nenhuma execução em nuvem ou ambiente local).

---

## 1. Problema de Negócio e Solução

A operação do delivery precisa enxergar **falhas sistêmicas em tempo real** (em minutos, não no fechamento do dia) e medir a **perda evitável em pedidos** — sem invadir o escopo do Warehouse (dinheiro/fechamento financeiro) nem do Lakehouse (análise histórica de pedidos perdidos).

A solução é uma **Arquitetura Kappa pura** na Onda Azure:
- **Barramento único:** **Confluent Cloud (Kafka Cluster Basic na Azure — `brazilsouth` ou `eastus`)** com **Stream Governance Essentials (Schema Registry Avro)**.
- **Motor único stateful:** **Confluent Cloud for Apache Flink (Serverless)** lendo os tópicos brutos e de referência do Kafka e publicando nos tópicos curados.
- **Ingestão local enxuta em 2 estágios:** **Debezium Server (Quarkus standalone)** conectando no MongoDB (Estágio 1, snapshot para tópico compactado e depois desligado) e no PostgreSQL (Estágio 2, CDC contínuo via `pgoutput`).
- **Entrega final (Serving Layer):** dois tópicos curados (`curated.kappa_alertas` e `curated.kappa_painel`) com schemas Avro versionados (`BACKWARD`) no Schema Registry, prontos para qualquer consumidor agnóstico (dashboards, monitoria, alertas, apps, conferência).

---

## 2. Regras Duras de Escopo (Proibições Explícitas)

| Regra | Detalhe |
|---|---|
| **Sem banco de serving** | Proibido criar Azure SQL Database, Cosmos DB, Power BI ou app consumidor. O contrato público encerra nos tópicos `curated.*`. |
| **Sem Spark / Databricks** | Já coberto no `azure-lakehouse`. |
| **Sem Event Hubs / ASA** | Substituídos por Confluent Cloud + Flink (ADR 025). |
| **Sem Azure Marketplace** | O crédito da Azure Free Account proíbe Marketplace. Conta Confluent criada direto em `confluent.io` (trial independente de US$ 400 / 30 dias). |
| **Sem Managed Connectors** | Debezium Server local mantém custo de ingestão em US$ 0 de conector. |
| **Multi-cloud preservado** | Confluent Cloud aplica-se só à Onda Azure. AWS usa MSK + Managed Flink; GCP usa Pub/Sub + Dataflow. |
| **Hardware local (2 estágios)** | Nunca rodar MongoDB e PostgreSQL + múltiplos serviços pesados juntos: Estágio 1 (Mongo → snapshot → desliga Mongo) → Estágio 2 (só Postgres + simulador + Debezium Postgres). |
| **Sem dinheiro e sem Oracle** | Nenhum valor monetário (`total_amount`) entra no Kappa; Oracle (`customers`, `drivers`) fica 100% fora. |

---

## 3. Componentes e Papéis

| Componente | Ambiente | Responsabilidade |
|---|---|---|
| **MongoDB (`restaurant_profiles`, `rs0`)** | Local (Estágio 1) | Fonte das janelas de funcionamento por `restaurant_id` (horário de Brasília). Desligado após o snapshot inicial. |
| **PostgreSQL (`ubereats.*`)** | Local (Estágio 2) | Fonte transacional e de referência com `wal_level=logical`, `PUBLICATION ubereats_kappa_pub`, slot dedicado `debezium_ubereats_kappa`. |
| **Debezium Server — perfil Mongo** | Local (Estágio 1) | Captura snapshot (`snapshot.mode=initial`) de `restaurant_profiles`, serializa em Avro via Schema Registry e publica em `ref.mongo.restaurant_profiles`. |
| **Debezium Server — perfil Postgres** | Local (Estágio 2) | Captura WAL das 8 tabelas (`ubereats.*`) + heartbeat, aplica `column.exclude.list`, persiste offsets em `/debezium/data/pg-offsets.dat` e publica em Avro via Schema Registry. |
| **Confluent Cloud — Kafka Cluster Basic** | Azure (`brazilsouth`/`eastus`) | Log durável e barramento único: armazena `ref.*` (compactados), `raw.pg.*` (retenção 7 dias para replay A10) e `curated.*` (serving layer). |
| **Confluent Schema Registry** | Azure (Essentials, 100 schemas grátis) | Valida schema ID a cada mensagem Avro e impõe compatibilidade `BACKWARD` nos subjects `curated.*`, garantindo desacoplamento produtor × consumidor. |
| **Confluent Cloud for Apache Flink** | Azure (Compute Pool serverless, `max_cfu = 5..10`) | Executa Flink SQL contínuo: *event-time* + watermarks (30 s), deduplicação, Temporal Joins (`FOR SYSTEM_TIME AS OF`), estado longo (turnos, filas, alertas), perda evitável e replay (A10). |
| **Terraform (`confluentinc/confluent`)** | Repositório (`azure/kappa/infra/`) | Provisiona Environment, Cluster Basic, Schema Registry, API Keys segregadas, Compute Pool e pré-criação dos tópicos com políticas explícitas. |

---

## 4. Fontes de Entrada, Chaves e Exclusão de Colunas

### 4.1. PostgreSQL — schema `ubereats` (8 tabelas)

> **Convenção de fuso (L0 #4):** todas as colunas `timestamp` do Postgres são `TIMESTAMP WITHOUT TIME ZONE` gravadas em **Horário de Brasília (`America/Sao_Paulo`, UTC-3 fixo)**. O Debezium emite `timestamp` sem fuso como epoch assumindo UTC; o Flink SQL deve tratar explicitamente o fuso `America/Sao_Paulo` para evitar deslocamento de 3 horas no Event Time e no join com as janelas do MongoDB.

| Tabela (`ubereats.*`) | Tipo de uso | PK / Kafka Key | Coluna de Event Time | `REPLICA IDENTITY` | Colunas excluídas (`column.exclude.list`) |
|---|---|---|---|---|---|
| `ubereats.orders` | Transacional | `order_id` | `updated_at` (`placed_at` na criação) | `DEFAULT` | `ubereats.orders.customer_id` |
| `ubereats.restaurant_orders` | Transacional | `restaurant_order_id` | `updated_at` (`accepted_at`, `driver_arrived_at`, `picked_up_at`) | `DEFAULT` | — |
| `ubereats.restaurant_order_status_transitions` | Transacional (append) | `(restaurant_order_id, sequence_number)` | `occurred_at` | `DEFAULT` | — |
| `ubereats.deliveries` | Transacional | `delivery_id` (`order_id` único) | `updated_at` (`promised_at`, `finished_at`) | `DEFAULT` | `ubereats.deliveries.dropoff_address`, `dropoff_latitude`, `dropoff_longitude` |
| `ubereats.driver_assignments` | Transacional | `(delivery_id, assignment_number)` | `updated_at` (`assigned_at`, `released_at`) | `DEFAULT` | — |
| `ubereats.shifts` | Transacional | `shift_id` | `updated_at` (`opened_at`, `closed_at`) | `DEFAULT` | — |
| `ubereats.restaurants` | Referência (~235 linhas) | `restaurant_id` | `updated_at` | `DEFAULT` | `cnpj`, `phone_number`, `address`, `postal_code`, `latitude`, `longitude` |
| `ubereats.cities` | Referência | `city_id` (IBGE) | `updated_at` | `DEFAULT` | — |

### 4.2. MongoDB — coleção `restaurant_profiles` (1 coleção)

| Coleção | Chave Kafka | Campos retidos | Campos ignorados |
|---|---|---|---|
| `restaurant_profiles` | `restaurant_id` (`_id`) | `restaurant_id`, `operating_hours` (janelas por dia/faixa em horário de Brasília), `updated_at` | cardápio / itens de menu (não respondem nenhuma pergunta do Kappa) |

---

## 5. Catálogo de Tópicos Kafka (Pré-criados — sem auto-create)

| # | Tópico | Escritor | `cleanup.policy` | Retenção / Lag | Partições | Compatibilidade SR |
|---|---|---|---|---|---|---|
| 1 | `ref.mongo.restaurant_profiles` | Debezium Mongo | `compact` | Infinita (`min.compaction.lag.ms=60000`) | 3 | `BACKWARD` |
| 2 | `raw.pg.ubereats.restaurants` | Debezium Postgres | `compact` | Infinita (`min.compaction.lag.ms=60000`) | 3 | `BACKWARD` |
| 3 | `raw.pg.ubereats.cities` | Debezium Postgres | `compact` | Infinita (`min.compaction.lag.ms=60000`) | 3 | `BACKWARD` |
| 4 | `raw.pg.ubereats.orders` | Debezium Postgres | `delete` | 7 dias (`604800000` ms) | 6 | `BACKWARD` |
| 5 | `raw.pg.ubereats.restaurant_orders` | Debezium Postgres | `delete` | 7 dias | 6 | `BACKWARD` |
| 6 | `raw.pg.ubereats.restaurant_order_status_transitions` | Debezium Postgres | `delete` | 7 dias | 6 | `BACKWARD` |
| 7 | `raw.pg.ubereats.deliveries` | Debezium Postgres | `delete` | 7 dias | 6 | `BACKWARD` |
| 8 | `raw.pg.ubereats.driver_assignments` | Debezium Postgres | `delete` | 7 dias | 6 | `BACKWARD` |
| 9 | `raw.pg.ubereats.shifts` | Debezium Postgres | `delete` | 7 dias | 6 | `BACKWARD` |
| 10 | `raw.pg.heartbeat` | Debezium Postgres | `delete` | 7 dias | 1 | `BACKWARD` |
| 11 | `curated.kappa_alertas` | Apache Flink SQL | `delete` | 7 dias | 6 | **`BACKWARD` (obrigatório)** |
| 12 | `curated.kappa_painel` | Apache Flink SQL | `compact` | Infinita | 6 | **`BACKWARD` (obrigatório)** |
| *(teste A10)* | `curated.kappa_alertas_v2` | Flink SQL (replay) | `delete` | 7 dias | 6 | `BACKWARD` |

---

## 6. Contratos Públicos de Entrega (Schemas Avro — Serving Layer)

### 6.1. Tópico `curated.kappa_alertas` (`append-only` / `delete`)

- **Chave Kafka:** `alert_key` (`STRING`, formato `{alert_type}:{entity_id}`) — garante ordenação de abertura/atualização/encerramento do mesmo alerta na mesma partição.
- **Eventos publicados (`event_type`):** `ALERT_OPENED`, `ALERT_CLOSED`, `AVOIDABLE_LOSS_RECORDED`, `LATE_EVENT_DETECTED`, `SOURCE_STALLED`.

| Campo | Tipo Avro / Flink | Nulável | Descrição |
|---|---|---|---|
| `alert_id` | `STRING` | Não | Identificador determinístico da instância do alerta (`{alert_type}:{entity_id}:{opened_at_epoch_ms}`) |
| `event_type` | `STRING` | Não | `ALERT_OPENED`, `ALERT_CLOSED`, `AVOIDABLE_LOSS_RECORDED`, `LATE_EVENT_DETECTED`, `SOURCE_STALLED` |
| `alert_type` | `STRING` | Não | `RESTAURANT_UNRESPONSIVE`, `CITY_NO_DRIVERS`, `RESTAURANT_PREP_DELAY_SERIES`, `DRIVER_STALE_SHIFT`, `SYSTEM_HEALTH` |
| `entity_type` | `STRING` | Não | `restaurant`, `city`, `driver_shift`, `pipeline` |
| `entity_id` | `STRING` | Não | `restaurant_id`, `city_id` ou `shift_id` |
| `entity_name` | `STRING` | Sim | Nome do restaurante (`restaurants.name`) ou cidade/UF (`cities.name - state_code`) |
| `city_id` | `INT` | Sim | Código IBGE da cidade afetada |
| `city_name` | `STRING` | Sim | Nome da cidade (`cities.name`) |
| `rule_version` | `STRING` | Não | Versão do conjunto de parâmetros (ex.: `v1`, `v2-replay`) |
| `trigger_metric_value` | `DOUBLE` | Sim | Valor observado no disparo (ex.: nº de rejeições, tamanho da fila, horas de turno) |
| `avoidable_lost_orders` | `INT` | Sim | Contagem acumulada de pedidos perdidos após o disparo (Pergunta 9; sem dinheiro) |
| `event_time` | `TIMESTAMP_LTZ(3)` | Não | Horário de negócio em que a condição se tornou verdadeira (ou encerrou) |
| `emitted_at` | `TIMESTAMP_LTZ(3)` | Não | Horário de processamento/emissão no Flink (base para medir latência A4) |
| `close_reason` | `STRING` | Sim | Motivo do encerramento (`restaurant_responded`, `window_closed`, `queue_normalized`, `shift_closed`, `assignment_received`) |
| `details_json` | `STRING` | Sim | Metadados estruturados de auditoria (IDs dos atendimentos/entregas que dispararam a regra) |

### 6.2. Tópico `curated.kappa_painel` (`upsert` / `compact`)

- **Chave Kafka:** `panel_key` (`STRING`, formato `{entity_type}:{entity_id}`) — mantém sempre o **último estado vivo** de cada entidade para qualquer painel, planilha ou consumidor que conectar depois.
- **Entidades projetadas (`entity_type`):**
  - `city_snapshot` (`city:{city_id}`): responde **Pergunta 3** (pedidos abertos × motoristas livres lado a lado, sem razão) e resumo de fila/atrasos + marca d'água (`data_up_to_ts`, A8).
  - `delivery_state` (`delivery:{delivery_id}`): responde **Perguntas 4 e 7** (esperando motorista há quanto tempo; risco de estouro de prazo ≤ 10 min ou vencido).
  - `restaurant_order_state` (`ro:{restaurant_order_id}`): responde **Perguntas 5, 6 e 8** (em análise ≥ 4 min; atraso de preparo > estimado + 50%; motorista esperando retirada).

| Campo | Tipo Avro / Flink | Nulável | Descrição |
|---|---|---|---|
| `panel_key` | `STRING` (PK) | Não | Chave de compactação (`city:{id}`, `delivery:{id}`, `ro:{id}`) |
| `entity_type` | `STRING` | Não | `city_snapshot`, `delivery_state`, `restaurant_order_state` |
| `city_id` | `INT` | Não | Código IBGE da cidade |
| `city_name` | `STRING` | Sim | Nome + UF (`cities`) |
| `restaurant_id` | `BIGINT` | Sim | ID do restaurante (quando aplicável) |
| `restaurant_name` | `STRING` | Sim | Nome do restaurante (`restaurants`) |
| `order_id` | `BIGINT` | Sim | ID do pedido (quando aplicável) |
| `status` | `STRING` | Não | Status atual da entidade ou `active` para snapshot da cidade |
| `open_orders_count` | `INT` | Sim | Pedidos abertos na cidade (Pergunta 3) |
| `free_drivers_count` | `INT` | Sim | Motoristas com turno `open` e sem atribuição vigente (RN-06, Pergunta 3) |
| `waiting_driver_count` | `INT` | Sim | Entregas esperando motorista na cidade (Pergunta 4) |
| `wait_minutes` | `DOUBLE` | Sim | Tempo de espera/análise/preparo/retirada em minutos (Perguntas 4, 5, 6, 8) |
| `symptom_flags` | `ARRAY<STRING>` | Não | Lista de sintomas ativos: `IN_ANALYSIS_4M`, `PREP_LATE_50PCT`, `SLA_RISK_10M`, `SLA_BREACHED`, `DRIVER_WAITING_PICKUP`, `WAITING_DRIVER_3M` |
| `is_within_window` | `BOOLEAN` | Sim | Enriquecido via Temporal Join com `ref.mongo.restaurant_profiles` |
| `late_events_count` | `BIGINT` | Sim | Contador de eventos atrasados (> 30 s) recebidos na cidade/entidade (A8) |
| `event_time` | `TIMESTAMP_LTZ(3)` | Não | Horário de negócio do último evento aplicado |
| `data_up_to_ts` | `TIMESTAMP_LTZ(3)` | Não | Maior *event_time* / watermark conhecido (mostra até que horário os dados vão se a fonte parar — A8) |
| `emitted_at` | `TIMESTAMP_LTZ(3)` | Não | Horário de emissão no Flink (base para latência A5) |

---

## 7. Regras Stateful no Apache Flink SQL Serverless

1. **Event Time, Watermark e Atrasados (A4, A5, A8):**
   - `WATERMARK FOR event_time AS event_time - INTERVAL '30' SECOND` nos 6 streams transacionais do Postgres.
   - Eventos com atraso ≤ 30 s entram normalmente no processamento ordenado.
   - Eventos com atraso > 30 s atualizam o estado em `curated.kappa_painel` (incrementando `late_events_count`) e emitem `LATE_EVENT_DETECTED` em `curated.kappa_alertas`; nunca apagam alerta já disparado nem criam alerta retroativo.
   - **Deduplicação (*at-least-once* do Debezium Server):** deduplicação por PK + `(cdc_ts, lsn)` antes das agregações stateful.
2. **Enriquecimento Determinístico (Temporal Join):**
   - `ref.mongo.restaurant_profiles`, `raw.pg.ubereats.restaurants` e `raw.pg.ubereats.cities` mapeadas como tabelas versionadas (`changelog.mode = 'upsert'`, `PRIMARY KEY (...) NOT ENFORCED`).
   - Joins feitos com `FOR SYSTEM_TIME AS OF stream.event_time`, garantindo determinismo no replay (A10) mesmo com o MongoDB local desligado.
3. **4 Alertas Stateful (`curated.kappa_alertas`):**
   - **`RESTAURANT_UNRESPONSIVE` (ADR 021):** 2+ atendimentos seguidos do mesmo `restaurant_id` com `to_status = 'rejected'` e `reason = 'analysis_timeout'` em janela de 15 min sem nenhum evento de resposta do restaurante (`accepted` ou `restaurant_declined`) entre eles. Encerra com resposta do restaurante ou fechamento da janela (`ref.mongo.restaurant_profiles`).
   - **`CITY_NO_DRIVERS` (ADR 021):** contagem por `city_id` de entregas com atendimento `ready_for_pickup` (ou após `driver_gave_up`) aguardando atribuição há > 3 min atinge ≥ 5. Encerra quando essa fila cai abaixo de 3.
   - **`RESTAURANT_PREP_DELAY_SERIES`:** 3+ atendimentos do mesmo `restaurant_id` ultrapassando `estimated_prep_min * 1.5` sem ficar pronto dentro de janela de 30 min. Encerra após janela limpa sem novos atrasos ou fim da janela de funcionamento.
   - **`DRIVER_STALE_SHIFT`:** turno em `shifts` com `status = 'open'` há > 4 horas sem nenhuma atribuição em `driver_assignments` no período (prova de estado longo + detecção de silêncio no Flink). Encerra ao fechar o turno ou receber atribuição.
4. **Perda Evitável (Pergunta 9, em pedidos, sem dinheiro):**
   - Para `RESTAURANT_UNRESPONSIVE`: atendimentos do restaurante rejeitados ou cancelados entre `opened_at` e `closed_at` do alerta.
   - Para `CITY_NO_DRIVERS`: entregas da cidade que esperaram motorista com o alerta aberto e finalizaram após `promised_at`.

---

## 8. Reprocessamento (A10), Estado Inicial e Validação

- **Teste de Desacoplamento:** 2 consumer groups distintos (`grupo-a` e `grupo-b`) lendo `curated.kappa_alertas` em momentos diferentes recebem o fluxo integral sem interferência.
- **Teste de Replay (A10):** com o **MongoDB local desligado**, subir uma query Flink `v2` (alterando parâmetro da fila de `5` para `3`) com `'scan.startup.mode' = 'earliest-offset'`, publicando em `curated.kappa_alertas_v2` — resultado deve bater 100% com a referência calculada no Postgres para a regra `v2`, e reler uma segunda vez deve produzir o mesmo resultado.
- **Estado inicial no replay:** todos os turnos e pedidos abertos da janela de teste nascem dentro da retenção de 7 dias dos tópicos `raw.pg.*`, enquanto cadastros/janelas residem permanentemente nos tópicos compactados (`ref.mongo.*`, `raw.pg.ubereats.restaurants`, `raw.pg.ubereats.cities`).
- **Critérios de Aceite (A1 a A10 + C1/C2):** mantidos os 10 critérios da seção 3 de `OBJETIVOS_DE_NEGOCIO_POR_ARQUITETURA.md`, acrescidos de:
  - **C1 (Schema Registry):** 100% das mensagens de `curated.*` válidas em Avro com compatibilidade `BACKWARD`.
  - **C2 (Desacoplamento):** 2 consumer groups independentes recebem o mesmo fluxo completo.
  - **C3 (Alertas estendidos):** `RESTAURANT_PREP_DELAY_SERIES` e `DRIVER_STALE_SHIFT` conferidos contra a consulta de referência no Postgres (zero divergência).
- **Auditoria do `cliente-operacao`:** um leitor temporário de auditoria (script/CLI somente leitura fora da arquitetura de produção) lê `curated.*` para comparar contra as consultas de referência do Postgres na futura `azure/docs/MATRIZ_VEREDITO_OPERACAO.md`.

---

## 9. FinOps e Pendências Cruzadas

- **Crédito:** trial independente de **US$ 400 por 30 dias** direto em `confluent.io` (não toca os US$ 200 da Azure Free Account).
- **Travas obrigatórias:**
  - `max_cfu = 5` (ou `10`) no Compute Pool do Flink.
  - `STOP` em todos os statements Flink ao fim de cada sessão (escala a zero).
  - Zero Managed Connectors (Debezium Server local = US$ 0).
  - Controle de volume de teste (storage Basic cobra pós-replicação 3×).
  - **Trava do Dia 25:** coletar evidências e destruir cluster + compute pool antes do dia 30.
- **Pendência para o `regeracao-f5` (não executada aqui):** implementar os 2 cenários de falha dirigidos no simulador (restaurante X ignorando tudo com ~1 pedido a cada 2 min; cidade Y parando de abrir turnos) + ajuste de `shm_size` do `postgres-ubereats`.
