# 02 — PRD

> **Atualizado em 2026-12-19 (`harness-iterate`):** Redpanda, Kafka Connect, conectores Debezium locais e conexão de teste MongoDB no Airbyte saíram do escopo (ADRs 014, 024 e 025); entraram `shm_size` do `postgres-ubereats` e os 2 cenários de falha dirigidos no simulador (ADR 021).

Neste projeto os modelos aprovados fazem o papel de PRD. Não há cópia: a fonte é única.

| Camada | Documento |
|---|---|
| Regras de negócio (RN-01 a RN-43) | [01-regras-de-negocio.md](../../../shared/docs/modelagem/01-regras-de-negocio.md) |
| Modelo conceitual | [02-modelo-conceitual.md](../../../shared/docs/modelagem/02-modelo-conceitual.md) |
| Modelo lógico (L0 a L4) | [03-modelo-logico.md](../../../shared/docs/modelagem/03-modelo-logico.md) |
| Modelo físico (F0 a F5) e **ordem da regeração (F5.3)** | [04-modelo-fisico.md](../../../shared/docs/modelagem/04-modelo-fisico.md) |

**Escopo deste projeto:** a F5.2 (implementação do simulador, seeds, checks e init) e a F5.3 (execução da
regeração até o histórico de 1 ano e gate do banco 47/47, conforme a [ADR 013](../../../docs/adr/013-snapshot-inicial-aceito-na-regeracao.md)
revisada pelas [ADR 014](../../../docs/adr/014-ingestao-batch-pelo-airbyte-e-debezium-so-no-kappa.md) e
[ADR 025](../../../docs/adr/025-kappa-confluent-cloud-flink-e-debezium-server.md)), acrescida de:
- ajuste de `shm_size` do contêiner `postgres-ubereats` para o gate paralelo;
- 2 cenários de falha dirigidos no simulador ([ADR 021](../../../docs/adr/021-problema-do-kappa-falhas-sistemicas.md)) sem alterar o modelo nem regerar o histórico;
- higienização das fontes locais (slots/conexões antigas no Airbyte, archivelog do Oracle, `rs0` do MongoDB);
- skill de operação do simulador e validação controlada em `-Live`.

**Fora do escopo:** Redpanda, Kafka Connect e conectores Debezium locais (superados pelas ADRs 014 e 025), novas conexões de teste no Airbyte (já validadas nos desenhos das arquiteturas), `shared/pipeline/` e as fases de nuvem (projetos próprios).
