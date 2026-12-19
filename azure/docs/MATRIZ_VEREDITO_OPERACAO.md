# Matriz de Veredito — Operação (`azure-kappa`)

**Agente-cliente:** `cliente-operacao` (somente leitura)  
**Fontes:** seção 3 de [`OBJETIVOS_DE_NEGOCIO_POR_ARQUITETURA.md`](../../shared/docs/OBJETIVOS_DE_NEGOCIO_POR_ARQUITETURA.md), [ADR 021](../../docs/adr/021-problema-do-kappa-falhas-sistemicas.md), [ADR 025](../../docs/adr/025-kappa-confluent-cloud-flink-e-debezium-server.md) e [02-prd.md](../../.claude/projetos/azure-kappa/02-prd.md).  
**Consultas de referência (somente leitura no Postgres):** [`azure/kappa/matrix/reference_queries.sql`](../kappa/matrix/reference_queries.sql).  
**Estado:** preenchida na Etapa A (sem conta); colunas `Obtido` e `Evidência` serão preenchidas na **Etapa B (task 12)** durante a rodada ao vivo no trial Confluent Cloud.

---

## 1. Critérios de Aceite (A1–A10 + C1–C3)

| # | Critério | Pergunta / Escopo | Esperado | Tolerância | Obtido | Evidência |
|---|---|---|---|---|---|---|
| A1 | Restaurante que parou (`RESTAURANT_UNRESPONSIVE`) | P1 | Alerta no restaurante injetado, único enquanto durar; encerra se responder ou janela fechar | obrigatório | _pendente (Etapa B)_ | _task 12_ |
| A2 | Cidade sem motorista (`CITY_NO_DRIVERS`) | P2 | Alerta na cidade injetada; encerra quando fila < 3 | obrigatório | _pendente (Etapa B)_ | _task 12_ |
| A3 | Alertas corretos | P1, P2 | Todos os alertas da rodada (inclusive naturais) batem com `reference_queries.sql` | nenhum a mais, nenhum a menos | _pendente (Etapa B)_ | _task 12_ |
| A4 | Latência dos alertas | P1, P2 | `emitted_at - event_time` em `curated.kappa_alertas` | todos ≤ 2 min | _pendente (Etapa B)_ | _task 12_ |
| A5 | Latência do painel | P3–P8 | `emitted_at - event_time` em `curated.kappa_painel` | 95% ≤ 1 min, máximo ≤ 2 min | _pendente (Etapa B)_ | _task 12_ |
| A6 | Painel correto | P3–P8 | Perguntas 3 a 8 conferidas em 3 instantes da rodada contra `reference_queries.sql` | zero de diferença | _pendente (Etapa B)_ | _task 12_ |
| A7 | Perda evitável por alerta | P9 | Pedidos perdidos após disparo, contados após encerramento (sem dinheiro) | zero de diferença | _pendente (Etapa B)_ | _task 12_ |
| A8 | Evento atrasado / fonte parada | P3–P8 | Com captura pausada, `data_up_to_ts` indica até onde os dados vão, atrasados (> 30 s) contados em `late_events_count`, nenhum alerta apagado | obrigatório | _pendente (Etapa B)_ | _task 12_ |
| A9 | Só o barramento | Arquitetura | Única leitura externa é o tópico compactado `ref.mongo.restaurant_profiles` (Mongo local desligado); zero leitura de ADLS/batch | obrigatório | _pendente (Etapa B)_ | _task 12_ |
| A10 | Reprocessamento (Replay) | Kappa | Alterar fila de 5 → 3 (`05_replay_v2.sql`), reler `raw.pg.*` (`earliest-offset`) com Mongo desligado gravando em `curated.kappa_alertas_v2`; 2ª releitura idêntica | zero de diferença | _pendente (Etapa B)_ | _task 12_ |
| C1 | Contrato Avro / Schema Registry | Serving Layer | 100% das mensagens de `curated.*` válidas em Avro com compatibilidade `BACKWARD` | obrigatório | _pendente (Etapa B)_ | _task 11/12_ |
| C2 | Desacoplamento de consumidores | Serving Layer | 2 consumer groups distintos (`grupo-a`, `grupo-b`) leem `curated.kappa_alertas` em momentos diferentes e recebem o fluxo integral | obrigatório | _pendente (Etapa B)_ | _task 12_ |
| C3 | Alertas estendidos stateful | Flink | `RESTAURANT_PREP_DELAY_SERIES` e `DRIVER_STALE_SHIFT` conferidos contra `reference_queries.sql` | zero de diferença | _pendente (Etapa B)_ | _task 12_ |

## 2. Regra de Veredito (`cliente-operacao`)

- **`resolve`:** A1–A10 e C1–C3 todos verdes, sem nenhum registro cru de `customers`/`drivers` nas evidências.
- **`resolve parcialmente`:** A1–A7, A9 e C1–C2 passam, mas falha algum de A8, A10 ou C3.
- **`não resolve`:** falha em qualquer de A1–A7, A9 ou C1.
