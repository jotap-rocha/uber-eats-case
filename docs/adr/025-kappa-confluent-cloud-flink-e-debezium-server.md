# 025 — Kappa na Onda Azure: Confluent Cloud (Kafka + Flink Serverless), Schema Registry e Debezium Server

**Status:** Aceita  
**Data:** 2026-12-19  
**Autores:** time  
**Revisa:** [ADR 012](012-captura-dedicada-ao-kappa-na-fase-1.md) (substitui Event Hubs Standard + Kafka Connect por Confluent Cloud + Debezium Server) e a camada de infraestrutura/motor da [ADR 021](021-problema-do-kappa-falhas-sistemicas.md) (mantendo o problema de negócio, critérios A1–A10 e expandindo para +2 tabelas de referência e +2 alertas stateful).

---

## Contexto

O desenho anterior da Fase 1 (Azure) previa **Kafka Connect + Event Hubs Standard + Azure Stream Analytics (ASA)** para o Kappa. A verificação em documentação oficial (Microsoft Learn, preços/termos Azure, release notes Confluent e docs Debezium) expôs travas reais nesse caminho:

1. **Cotas rígidas no Event Hubs Standard:** limite de **10 event hubs por namespace**, **1 GB/partição** em tópicos compactados e **25 versões totais de schema** no Azure Schema Registry. Subir para Premium salta para US$ 1,233/h por PU (~US$ 900/mês).
2. **Limitações do ASA para estado complexo:** embora aceite janelas de até 7 dias, o ASA não possui *Event-Time Timers* nativos para detectar ausência de evento/silêncio e perde o checkpoint em *service upgrades* ou restarts manuais (exigindo replay de toda a maior janela sem emitir saída). Além disso, não há Flink PaaS nativo da Microsoft (Azure HDInsight on AKS foi aposentado em 2025-01-31).
3. **Banco de serving intermediário quebra o Kappa original:** adicionar Azure SQL Database como *serving layer* cria gargalo de escrita OLTP, custo fixo e descaracteriza a entrega em streaming desacoplada.
4. **Regra de billing da Azure Free Account:** o crédito de US$ 200 proíbe contratação de ofertas de terceiros via Azure Marketplace.

## Decisão

1. **Barramento e motor (Confluent Cloud na Azure):** usar **Confluent Cloud** hospedado na cloud **Azure** (`brazilsouth` ou `eastus`), contratado via **trial independente em `confluent.io`** (US$ 400 / 30 dias — proibido via Azure Marketplace):
   - **Kafka Cluster Basic** (1º eCKU gratuito, suporte a `cleanup.policy=compact` e Exactly-Once).
   - **Stream Governance Essentials** (Schema Registry Avro gratuito até 100 schemas, compatibilidade `BACKWARD` nos tópicos `curated.*`).
   - **Confluent Cloud for Apache Flink (Serverless)** com Compute Pool limitado (`max_cfu = 5` ou `10`), cobrado por CFU-minuto ativo e escalando a zero quando statements estão em `STOP`.
2. **Ingestão local via Debezium Server em 2 estágios (proteção de hardware local):**
   - **Estágio 1:** MongoDB (`restaurant_profiles`) → Debezium Server (perfil Mongo) → `ref.mongo.restaurant_profiles` (`compact`, retenção infinita) → desligar MongoDB local e Debezium Mongo.
   - **Estágio 2:** PostgreSQL (`ubereats.*`) → Debezium Server (perfil Postgres, offset local `pg-offsets.dat`, sem Kafka Connect distribuído e sem Managed Connectors) → 6 tópicos transacionais (`delete`, 7 dias) + 2 tópicos de referência (`compact`, retenção infinita) + `raw.pg.heartbeat`.
3. **Tabelas capturadas do Postgres (schema `ubereats`):** as 6 transacionais da ADR 021 (`orders`, `restaurant_orders`, `restaurant_order_status_transitions`, `deliveries`, `driver_assignments`, `shifts`) + 2 tabelas pequenas de referência (`restaurants`, `cities`) para enriquecer painel e alertas com nomes em vez de IDs numéricos. Colunas sensíveis excluídas na origem (`column.exclude.list`).
4. **Entrega final (Serving Layer em streaming):** o escopo do Kappa **termina nos dois tópicos curados** com contrato Avro no Schema Registry:
   - `curated.kappa_alertas` (`delete`, 7 dias, append-only com `event_type`): 4 alertas stateful (`RESTAURANT_UNRESPONSIVE`, `CITY_NO_DRIVERS`, `RESTAURANT_PREP_DELAY_SERIES`, `DRIVER_STALE_SHIFT`) + eventos de perda evitável.
   - `curated.kappa_painel` (`compact`, upsert por chave): estado vivo das entidades e sintomas do painel (perguntas 3–8 da ADR 021), sem valores monetários.
   - **Proibido** provisionar banco de serving (Azure SQL/Cosmos DB), Databricks/Spark ou BI/app consumidor neste projeto.
5. **Watermark e fuso:** `INTERVAL '30' SECOND` (ADR 021), tratando explicitamente `TIMESTAMP WITHOUT TIME ZONE` em `America/Sao_Paulo` (L0 #4).
6. **Multi-cloud preservado:** Confluent Cloud aplica-se **exclusivamente à Onda Azure**; AWS (MSK + Managed Flink) e GCP (Pub/Sub + Dataflow) mantêm serviços nativos.
7. **FinOps obrigatório:** `STOP` em todos os statements Flink ao fim de cada sessão; nenhum Managed Connector; trava do Dia 25 (coletar evidências e destruir cluster + compute pool antes do dia 30).

## Alternativas consideradas

| Alternativa | Por que não |
|---|---|
| Event Hubs Standard + ASA + Azure SQL | Cotas rígidas (10 hubs, 25 versões de schema), sem Event-Time Timers no ASA, banco OLTP intermediário quebra desacoplamento Kappa. |
| Event Hubs Premium | US$ 1,233/h por PU (~US$ 900/mês) inviabiliza POC. |
| Azure HDInsight on AKS (Flink) | Aposentado em 2025-01-31. |
| Spark Structured Streaming / Databricks | Repete a stack do Lakehouse (`azure-lakehouse`) em vez de entregar Kappa puro com Flink. |
| Confluent Cloud via Azure Marketplace | Proibido pelos termos do crédito gratuito da Azure Free Account. |

## Consequências

### Positivas
- Arquitetura Kappa 100% fiel ao desenho original (barramento + engine stateful única + tópicos curados com Schema Registry Avro).
- Desacopla completamente o relógio e o crédito do `azure-kappa` (trial Confluent US$ 400) do `azure-warehouse` (Azure Free Account US$ 200).
- Resolve enriquecimento com nomes de restaurantes e cidades sem depender de storage batch nem do Lakehouse.
- Replay (A10) funciona com MongoDB local desligado graças ao tópico compactado `ref.mongo.restaurant_profiles` + Temporal Join (`FOR SYSTEM_TIME AS OF`).

### Negativas / Tradeoffs
- Debezium Server standalone tem semântica *at-least-once* e menor HA que Kafka Connect distribuído (aceito para estudo local; deduplicação garantida no Flink).
- Exige disciplina rígida de FinOps (`STOP` de statements ao fim de cada sessão e destruição antes do dia 30 do trial).

## Impacto em SI/LGPD

Todo dado é sintético. Oracle (`customers`, `drivers`) permanece fora. No Debezium Postgres, `column.exclude.list` remove `ubereats.deliveries.dropoff_{address,latitude,longitude}`, `ubereats.orders.customer_id` e `ubereats.restaurants.{cnpj,phone_number,address,postal_code,latitude,longitude}` antes de os dados saírem da máquina local.
