# regeracao-f5 — Retrospectiva de Ship

**Ship em:** 2026-12-20  
**Branch:** `feat/regeracao-f5-retomada` (a partir da `main` `636b04c`, com ADRs 014, 021 e 025)

## Métricas de entrega

| Métrica | Valor |
|---|---|
| Tasks entregues | 20 / 20 (1–12 retroativas; 13–16 em 2026-11-10 a 2026-11-20; 17–20 em 2026-12-19 a 2026-12-20) |
| Critérios de aceite atendidos | 100% (tasks 17–20: 11/11 critérios com evidência real) |
| Tentativas medianas até gate verde (tasks 17–20) | 1 (Task 17: 1; Task 18: 2 — ajuste de tipo `Window` nos testes; Task 19: 1; Task 20: 1) |
| Gate final do banco (`python -m simulator.gate`) | **47/47** verde com paralelismo padrão (`max_parallel_workers_per_gather=2`, `shm_size: 256m`) |
| Suíte unitária do simulador (`pytest` + `ruff`) | **94/94 passed**, `ruff check` **All checks passed!** |
| Validação de roteador (`validate-agent-router.py`) | **OK** (`82 agentes, 33 hints`) |

> **Nota:** Tasks 1 a 12 foram registradas retroativamente na adoção do harness (2026-11-10), com `tentativas_ate_verde`, `revisor` e `intervencoes_humanas` como `null` / `nao_revisado` em `metrics/entregas.jsonl`.

## O que funcionou bem

- **Pausa disciplinada + `harness-iterate`:** pausar antes das antigas tasks 17–20 (2026-11-20) evitou subir Redpanda, Kafka Connect e conectores Debezium locais que as ADRs 014 e 025 eliminaram. A reescrita em cascata (`00-ideia` → `02-prd` → `04-tasks-index` → `tasks/17–20` + nota de revisão na ADR 013) manteve toda a rastreabilidade sem desperdiçar o histórico de 1 ano já gerado.
- **Invariante de produção local respeitado ponta a ponta:** nenhuma operação destrutiva (`DROP`/`TRUNCATE`/`down -v`) foi executada; a recriação do `postgres-ubereats` para aplicar `shm_size: 256m` preservou 100% do volume `postgres_data` (`400.743` → `400.768` pedidos após a janela controlada).
- **Design isolado dos cenários dirigidos (ADR 021):** `shared/gen/simulator/scenarios.py` manteve o comportamento padrão 100% inalterado quando nenhum flag é informado, com 11 testes unitários cobrindo cadência direcionada (~1 pedido/2 min), ignorar atendimentos e bloqueio de abertura de turnos na cidade alvo.
- **Gestão consciente de RAM local:** encerrar `oracle-ubereats` (~3 GB) antes de subir o Airbyte e desligar ambos (`airbyte-abctl-control-plane` e `oracle-ubereats`) ao fim das provas evitou travamentos da VM Docker.

## O que melhorar

- **Tempo do gate completo no Postgres (~8–9 min):** com 400k+ pedidos e `cpus: 0.5` no `postgres-ubereats`, `python -m simulator.gate` leva ~9 minutos (mesmo com paralelismo padrão reativado). Vale documentar a expectativa de tempo e considerar índices auxiliares apenas se virar gargalo recorrente.
- **Estabilidade do `airbyte-abctl-server` em pouca memória:** o servidor web do `abctl` entrou em `CrashLoopBackOff` por memória na VM local, exigindo desativação das 8 conexões `manual` diretamente no `airbyte-db-0`.

## Armadilhas encontradas (para os próximos projetos)

1. **`/dev/shm` padrão de 64 MB no Postgres:** estoura workers paralelos (`max_parallel_workers_per_gather=2`) quando o banco passa de centenas de milhares de pedidos. Resolvido definitivamente com `shm_size: 256m` (dentro de `mem_limit: 768m`) em `docker-compose.yml`.
2. **Slot de replicação órfão (`ab_pedido_slot`):** deixado inativo no Postgres por sincronizações anteriores do Airbyte. Sempre checar `pg_replication_slots` antes de ligar o simulador para não acumular WAL (risco da ADR 014).
3. **Archivelogs no Oracle (`dbs/arch`):** 28 arquivos (~4,8 GB) acumulados sem consumidor desde que o Debezium saiu do Oracle (ADRs 014/025). Monitorar espaço em disco antes de grandes cargas no Oracle.
4. **Catch-up no `-Live` após semanas parado:** rodar `run-simulator.ps1 -Live` sem limite após 38 dias de pausa faria catch-up de todo o intervalo antes de entrar em tempo real. Para validações rápidas, usar `python -m simulator run --max-events N` (documentado na skill `simulador-operar`).

## ADRs desta implementação

- [ADR 006](../../../docs/adr/006-inversao-de-dominios-entre-oracle-e-postgres.md): inversão de domínios (Pedido/Catálogo no Postgres, Pessoas no Oracle).
- [ADR 007](../../../docs/adr/007-estoque-por-movimentos-e-gerador-hibrido.md) e [ADR 009](../../../docs/adr/009-simulador-cria-a-compra-numa-transacao.md): estoque por movimentos e simulador transacional (consequência fechada pela skill `simulador-operar`).
- [ADR 010](../../../docs/adr/010-minio-fora-do-escopo-da-geracao.md) e [ADR 011](../../../docs/adr/011-cdc-debezium-3-7-e-replica-set-no-mongodb.md): MinIO fora da geração; MongoDB em replica set `rs0`.
- [ADR 013](../../../docs/adr/013-snapshot-inicial-aceito-na-regeracao.md): snapshot inicial aceito (nota de revisão em 2026-12-19: parcialmente superada pela ADR 014 no batch e pela ADR 025 no Kappa).
- [ADR 014](../../../docs/adr/014-ingestao-batch-pelo-airbyte-e-debezium-so-no-kappa.md), [ADR 021](../../../docs/adr/021-problema-do-kappa-falhas-sistemicas.md) e [ADR 025](../../../docs/adr/025-kappa-confluent-cloud-flink-e-debezium-server.md): guias do `harness-iterate` final (batch por Airbyte, 2 cenários de falha dirigidos no simulador e Kappa por Confluent Cloud + Debezium Server).

## Harness — o que aprendemos

- **Nova skill criada:** `.claude/skills/simulador-operar/SKILL.md` fecha a lacuna operacional da ADR 007 e já inclui receitas prontas para os 2 cenários dirigidos da ADR 021.
- **Drift de contexto (`check_context_drift.py --warn`):** nenhum drift novo introduzido pelas tasks 17–20; permanece apenas o drift pré-existente de serviços/variáveis de `.env.example` do repositório (a tratar em revisão dedicada de `/sync-context`, se desejado).
