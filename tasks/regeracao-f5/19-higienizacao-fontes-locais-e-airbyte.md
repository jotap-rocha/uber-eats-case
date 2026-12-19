# Higienização e prontidão das fontes locais (Postgres, Oracle, MongoDB e Airbyte)

> **Reescrita em 2026-12-19 (`harness-iterate`):** substituiu `19-airbyte-mongodb.md`. Conexão de teste MongoDB no Airbyte dispensada (já validada nos desenhos de `azure-lakehouse` / ADR 024; no Kappa o MongoDB entra via Debezium Server, ADR 025).

**Status:** not started (aprovada em 2026-12-19)  
**Blocked by:** tasks/regeracao-f5/18-cenarios-falha-dirigidos-simulador.md

## What to build

Garantir que as fontes locais estejam limpas e prontas para consumo pelas fases de nuvem (`azure-warehouse` e `azure-kappa`), sem retenção desnecessária de WAL ou archivelog:

1. Desativar conexões antigas no Airbyte local (sem criar conexão de teste nova).
2. Conferir `pg_replication_slots` no `postgres-ubereats` para garantir que não há slots órfãos retendo WAL (risco da ADR 014).
3. Conferir tamanho de `$ORACLE_HOME/dbs/arch` no `oracle-ubereats` e saúde do replica set `rs0` no `mongo-ubereats` (pré-requisito do Estágio 1 do Debezium Server na ADR 025).

## Acceptance criteria

- [ ] `ac1` Conexões antigas no Airbyte local desativadas (sem nova conexão de teste criada).
- [ ] `ac2` Zero slots de replicação órfãos no `postgres-ubereats` (`pg_replication_slots` conferido).
- [ ] `ac3` Tamanho de `$ORACLE_HOME/dbs/arch` no Oracle conferido e replica set `rs0` do MongoDB confirmado saudável (`isWritablePrimary: true`).
