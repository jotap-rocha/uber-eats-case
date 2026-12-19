# Pendência cruzada: voltar à regeração (registrada em 2026-11-20 — retomada em 2026-12-19)

> **Status:** **ENCERRADA / RETOMADA em 2026-12-19** na branch `feat/regeracao-f5-retomada` (a partir da `main` `636b04c`, com ADRs 014, 021 e 025). Nota de revisão aplicada na ADR 013 e tasks 17–20 reescritas via `harness-iterate` (incluindo `shm_size` do `postgres-ubereats` e os 2 cenários de falha dirigidos da ADR 021). Ver `.claude/projetos/regeracao-f5/STATUS.md`.

> Arquivo de **passagem de bastão** entre a janela do `azure-warehouse` (desenho das arquiteturas) e a janela do
> projeto `regeracao-f5` (avanço prático dos dados). Quem ler isto numa sessão nova deve seguir o que está aqui.

## Estado

O projeto `regeracao-f5` está **PAUSADO nas tasks 17 a 20**. Tasks 1 a 16 estão fechadas (histórico de 1 ano com
400.743 pedidos e gate do banco 47/47; PR #25, branch `chore/regeracao-f5-gate`).

As tasks 17 a 20 planejam Redpanda, Kafka Connect e conectores Debezium para o batch. A
[ADR 014](../../../docs/adr/014-ingestao-batch-pelo-airbyte-e-debezium-so-no-kappa.md) substituiu isso: Airbyte no batch de
Warehouse e Lakehouse, Debezium e Kafka Connect só no Kappa, registrados na fase dele. A ADR 014 vive na branch
`feat/planejamento-conta-azure` e ainda não chegou à `main`.

**Nada de Redpanda, Kafka Connect, conector Debezium ou slot foi iniciado. Não executar as tasks 17 a 20 como estão escritas.**

## O que o usuário está fazendo aqui

Refinando o desenho das três arquiteturas: **Warehouse** (já tem grill), **Lakehouse** e **Kappa**. As decisões ainda
abertas dessas duas últimas podem mudar o que a regeração precisa entregar (por exemplo, quais tabelas o Kappa captura e
como o Airbyte lê Postgres e Oracle).

## Quando o desenho das três arquiteturas terminar

1. Commitar o que for da Azure e abrir PR da `feat/planejamento-conta-azure` para a `main`, para a ADR 014 (e as 015 e
   016) existirem na `main`.
2. **Voltar à janela do projeto `regeracao-f5`** e dizer: "voltei, pode retomar a regeração".
3. Lá o agente vai: confirmar que a ADR 014 está na `main`, reler as tasks 17 a 20, rodar `harness-iterate` para
   reescrevê-las conforme a ADR 014 e propor a revisão da ADR 013 (nota ou ADR nova). **Só com o ok explícito do
   usuário.**

## Pendência independente

`shm_size` do contêiner `postgres-ubereats` (o padrão de 64 MB de `/dev/shm` estoura nas consultas paralelas do gate com
o banco cheio). Mudança própria, com confirmação do usuário, fora do desenho das arquiteturas.

## Onde está o outro lado do registro

- Seção "Pausa (2026-11-20): retomar aqui" em `.claude/projetos/regeracao-f5/STATUS.md` (no PR #25).
- Memória do agente da janela da regeração: `regeracao-f5-pausada-aguardando-arquiteturas`.
