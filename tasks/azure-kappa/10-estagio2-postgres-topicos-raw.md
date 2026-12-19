# Estágio 2: PostgreSQL → tópicos raw (Fase 3)

**Status:** not started  
**Blocked by:** tasks/azure-kappa/09-estagio1-mongodb-topico-compactado.md

## What to build

Com o MongoDB local desligado, preparar a `PUBLICATION ubereats_kappa_pub` (com confirmação do usuário no Postgres local tratado como produção), subir o Debezium Server (`postgres-stage2`) com offset local persistente (`/debezium/data/pg-offsets.dat`) e serialização Avro, e validar a chegada de eventos nos 8 tópicos `raw.pg.ubereats.*` (`restaurants` e `cities` compactados; 6 transacionais com retenção 7 dias) + `raw.pg.heartbeat`.

## Acceptance criteria

- [ ] `ac1` Eventos chegam sem erros de serialização Avro nos 8 tópicos `raw.pg.ubereats.*` e em `raw.pg.heartbeat`, com distribuição de chaves nas partições.
- [ ] `ac2` Conferência de payload comprova ausência das colunas excluídas (`dropoff_address`, `dropoff_latitude`, `dropoff_longitude`, `customer_id`, `cnpj`, `phone_number`, `address`, `postal_code`).
- [ ] `ac3` Offset persistente gravado em `/debezium/data/pg-offsets.dat` e MongoDB local permanece desligado.

## Notes

Postgres local é tratado como produção (sem operações destrutivas; `CREATE PUBLICATION` exige confirmação explícita do usuário).
