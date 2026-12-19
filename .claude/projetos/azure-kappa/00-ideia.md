# 00 — Ideia: azure-kappa

## Ideia (palavras do usuário, 2026-12-17)

> Eu quero apenas desenhar e definir o que será feito na arquitetura Kappa. Percebi que nos outros desenhos você de fato queria executar coisas nos ambientes, que só foi possível no lakehouse Databricks. Dessa vez, que fique claro, só quero definir, no detalhe, quais componentes vão entrar nessa arquitetura e os papéis que serão desempenhados. Até mesmo tabelas usadas e que podem ser geradas.

**Fontes já fechadas (não reabertas neste projeto):**
- [Seção 3 de OBJETIVOS_DE_NEGOCIO_POR_ARQUITETURA.md](../../../shared/docs/OBJETIVOS_DE_NEGOCIO_POR_ARQUITETURA.md) — problema, 2 alertas, perguntas 1 a 9, latência, evento atrasado e critérios A1 a A10.
- [ADR 021](../../../docs/adr/021-problema-do-kappa-falhas-sistemicas.md) — falhas sistêmicas, 6 tabelas do Postgres, 10 event hubs (sem folga), reprocessamento A10 e pendências técnicas.
- [ADR 012](../../../docs/adr/012-captura-dedicada-ao-kappa-na-fase-1.md) e [ADR 014](../../../docs/adr/014-ingestao-batch-pelo-airbyte-e-debezium-so-no-kappa.md) — Debezium dedicado só ao Kappa no Event Hubs Standard.
- [ADR 015](../../../docs/adr/015-orquestrador-e-relogio-da-free-account-azure.md) — conta Azure só abre com as arquiteturas prontas; 25% do crédito em reserva.
- [ADR 024](../../../docs/adr/024-ingestao-direta-no-databricks-via-airbyte.md) — o Lakehouse foi executado no Databricks Free Edition sem ADLS (impacta a origem da cópia de referência do MongoDB para o Kappa).

## Escopo desta fase (somente desenho e definição)

- **Entra:** definição detalhada de todos os componentes da arquitetura Kappa na Azure, o papel de cada componente, o fluxo ponta a ponta (captura → barramento → processamento → saídas/tabelas geradas), contratos de entrada/saída, tratamento de tempo de evento / atraso / deduplicação / reprocessamento (A10), pendências para o simulador (`regeracao-f5`) e matriz de veredito (`cliente-operacao`).
- **Fica explicitamente fora:** qualquer execução em nuvem ou em ambiente local (não abrir conta, não rodar `terraform apply`, não subir Debezium/Redpanda/Airbyte/simulador).

## Problema de negócio (vigente — ADR 021)

**Torre de controle operacional por cidade:** detectar **falhas sistêmicas** enquanto acontecem e medir a **perda evitável em pedidos** (sem dinheiro). Só produz o sinal; quem age é a operação.

- **2 alertas (v1):** (1) restaurante que parou de responder; (2) cidade sem motorista.
- **Painel (sintomas, perguntas 3 a 8):** pedidos abertos × motoristas livres por cidade, fila esperando motorista, em análise ≥ 4 min, atraso de preparo, risco de estouro de prazo, motorista esperando retirada.
- **Resultado (pergunta 9):** perda evitável em pedidos por alerta.
- **Agente-cliente:** `cliente-operacao` (somente leitura).

## Fontes de entrada já definidas (ADR 021)

- **Postgres (conector Debezium dedicado, slot próprio → Event Hubs Standard):** 6 tabelas — `orders`, `restaurant_orders`, `restaurant_order_status_transitions`, `deliveries`, `driver_assignments`, `shifts` (+ 3 tópicos internos do Connect + 1 heartbeat = **10 event hubs**, teto do tier Standard).
- **MongoDB (referência estática):** somente `_id` (identificador do restaurante) e janelas de funcionamento (horário de Brasília) de `restaurant_profiles`.
- **Fora da captura:** Oracle (`CUSTOMERS`, `DRIVERS`, `CITIES`), `order_status_transitions` e demais tabelas do Postgres.

## SI Assessment

Nível **a** (herdado dos invariantes do `CLAUDE.md`, a confirmar no grill): todo dado é sintético. Sem PII real e sem `[AVISO_LGPD]`.
- Ponto de atenção específico (ADR 021): `deliveries` contém endereço e coordenadas de entrega que nenhum alerta ou pergunta usa — o desenho do conector deve avaliar a exclusão dessas colunas na origem (`column.exclude.list`).

## Tipo de projeto

**c**, pipeline de dados em nuvem (Azure), arquitetura **Kappa** (streaming puro: lê só do barramento + referência de janelas, nunca do storage batch).

## Pontos a fechar no grill técnico (`01-grill.md`)

1. **Motor de processamento e destino das saídas (tabelas geradas):** papel de cada componente para suportar estado de longa duração (turnos/pedidos abertos), alertas, painel consultável e reprocessamento (A10).
2. **Captura e barramento (Debezium + Kafka Connect + Event Hubs Standard):** topologia dos 10 event hubs, chaves de partição, exclusão de colunas sensíveis em `deliveries`, formato de mensagem e retenção de 7 dias.
3. **Referência do MongoDB (identificador + janelas):** como chega ao storage/motor sem depender do Lakehouse (que usou Free Edition sem ADLS — ADR 024).
4. **Tempo de evento, atrasados (> 30 s), deduplicação e pausa (A4, A5, A8):** mecânica exata de *watermark*, contagem de atrasados, marca d'água visível quando a fonte para e medição de latência.
5. **Reprocessamento (A10) e estado inicial:** como garantir releitura determinística dentro dos 7 dias com turnos e pedidos já abertos no início da janela.
6. **Catálogo de tabelas/saídas geradas e contratos:** quais tabelas/views/streams o Kappa produz para responder às perguntas 1 a 9 e alimentar a conferência A1–A10.
7. **Pendências para `regeracao-f5` e orçamento:** escopo exato dos 2 cenários dirigidos no simulador e estimativa/teto de custo na free account.

## Git

- Branch: `feat/azure-kappa` (a partir da `main` em `8ec39b3`).
- Commit e push somente com confirmação explícita do usuário.
