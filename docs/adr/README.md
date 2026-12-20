# Architecture Decision Records

Registro de decisões arquiteturais significativas deste projeto.

Criadas via `/new-adr` (skill `.claude/skills/new-adr/`). ADRs são **imutáveis**: uma decisão
revista não é editada — ganha uma ADR nova que a substitui.

## Decisões

| # | Título | Status | Data |
|---|---|---|---|
| [001](001-sincronia-de-contexto-no-fechamento.md) | Sincronia de contexto no fechamento do fluxo | Aceita | 2026-08-05 |
| [002](002-pacote-e-keyvault-cloud-dual-install.md) | Pacote E keyvault-cloud + skill dual + install vault | Aceita | 2026-08-12 |
| [003](003-kernel-agent-policies-dual-runtime.md) | Kernel agent-policies dual-runtime (deny/ask + foundation) | Aceita | 2026-08-13 |
| [004](004-kernel-evidence-gate.md) | Kernel evidence-gate (collect/check + foundation) | Aceita | 2026-08-13 |
| [005](005-kernel-fluxo-events.md) | Kernel fluxo-events (telemetria live SDD) | Aceita | 2026-08-13 |
| [006](006-inversao-de-dominios-entre-oracle-e-postgres.md) | Inversão de domínios entre Oracle e Postgres (pedido e catálogo no Postgres) | Aceita (decisão 5 revista pela 012; decisão 4 revista pela 014) | 2026-10-18 |
| [007](007-estoque-por-movimentos-e-gerador-hibrido.md) | Estoque por ficha técnica e movimentos, com gerador híbrido | Aceita (fronteira do gerador revista pela 009) | 2026-11-02 |
| [008](008-historico-de-status-em-tabelas-de-transicao.md) | Histórico de status em tabelas de transição, não só em CDC | Aceita | 2026-11-02 |
| [009](009-simulador-cria-a-compra-numa-transacao.md) | O simulador de operação cria a compra numa transação | Aceita (`kafka/gps` revisto pela 010; adendos: MongoDB, cidades, catálogo e histórico no seed e no simulador) | 2026-11-03 |
| [010](010-minio-fora-do-escopo-da-geracao.md) | MinIO fora do escopo da geração e do modelo | Aceita | 2026-11-04 |
| [011](011-cdc-debezium-3-7-e-replica-set-no-mongodb.md) | CDC na regeração: Debezium 3.7 e MongoDB em replica set | Aceita | 2026-11-04 |
| [012](012-captura-dedicada-ao-kappa-na-fase-1.md) | Captura dedicada ao Kappa na Fase 1 (Azure) | Aceita (decisão 1 revista pela 014) | 2026-11-04 |
| [013](013-snapshot-inicial-aceito-na-regeracao.md) | Snapshot inicial aceito na regeração (conectores depois da carga) | Aceita (parcialmente superada pela 014 no batch e pela 025 no Kappa) | 2026-11-10 |
| [014](014-ingestao-batch-pelo-airbyte-e-debezium-so-no-kappa.md) | Ingestão batch pelo Airbyte e Debezium só no Kappa | Aceita | 2026-11-12 |
| [015](015-orquestrador-e-relogio-da-free-account-azure.md) | Orquestrador que pausa o pool e relógio da free account da Azure | Aceita (decisão 5 revista pela 022 para o Lakehouse) | 2026-11-12 |
| [016](016-promocao-dsv-prd-por-tag-e-aprovacao.md) | Promoção dsv → prd por tag, com aprovação humana | Aceita | 2026-11-12 |
| [017](017-delete-no-oracle-aceito-como-risco.md) | DELETE no Oracle não é capturado: risco aceito | Aceita | 2026-11-23 |
| [018](018-fechamento-diario-e-reabertura-de-periodo.md) | Fechamento diário e reabertura de período no `dw` | Aceita | 2026-11-23 |
| [019](019-heartbeat-do-airbyte-no-postgres.md) | Heartbeat do Airbyte no Postgres (escrita num banco tratado como produção) | Aceita | 2026-11-23 |
| [020](020-esteira-de-cd-depois-da-conta-azure.md) | Esteira de CD depois da conta Azure | Aceita (revisa 015 e 016) | 2026-11-26 |
| [021](021-problema-do-kappa-falhas-sistemicas.md) | Problema do Kappa: falhas sistêmicas, seis tabelas e reprocessamento | Aceita | 2026-11-29 |
| [022](022-lakehouse-pedidos-perdidos-no-azure-databricks.md) | Lakehouse: pedidos perdidos, no Azure Databricks serverless | Aceita (revisa 015; decisões 3 a 6 revistas pela 023) | 2026-12-01 |
| [023](023-lakehouse-no-free-edition-com-landing-no-minio.md) | Lakehouse no Databricks Free Edition, com landing no MinIO | Aceita (decisões 2 e 3 revistas pela 024 após Gate 1) | 2026-12-02 |
| [024](024-ingestao-direta-no-databricks-via-airbyte.md) | Ingestão direta no Databricks Free Edition via Airbyte (`destination-databricks`) | Aceita (revisa 023) | 2026-12-06 |
| [025](025-kappa-confluent-cloud-flink-e-debezium-server.md) | Kappa na Onda Azure: Confluent Cloud (Kafka + Flink Serverless), Schema Registry e Debezium Server | Aceita (revisa 012 e 021) | 2026-12-19 |
