# Configurações do Debezium Server (protocolo em 2 estágios)

**Status:** done (2026-12-19)  
**Blocked by:** tasks/azure-kappa/01-harness-freios-e-cliente-operacao.md, tasks/azure-kappa/02-contratos-avro-e-schema-registry.md

## What to build

Versionar em `azure/kappa/debezium/` os templates de configuração do Debezium Server (Quarkus standalone) para os 2 estágios locais: `mongo.properties.template` (Estágio 1: `restaurant_profiles`, `snapshot.mode=initial`, Avro + Schema Registry) e `postgres.properties.template` (Estágio 2: schema `ubereats.*`, 8 tabelas, `pgoutput`, slot `debezium_ubereats_kappa`, publication `ubereats_kappa_pub`, `column.exclude.list`, `raw.pg.heartbeat`, offset local `/debezium/data/pg-offsets.dat`, Avro + Schema Registry), mais o script SQL versionado de preparo da publication (sem executar no banco ainda) e o `docker-compose.debezium-kappa.yml` com perfis separados (`mongo-stage1` e `postgres-stage2`).

## Acceptance criteria

- [ ] `ac1` `postgres.properties.template` aponta exclusivamente para o schema `ubereats` (8 tabelas exatas da seção 4.1 do PRD) e exclui `deliveries.dropoff_{address,latitude,longitude}`, `orders.customer_id` e dados cadastrais sensíveis de `restaurants`.
- [ ] `ac2` `mongo.properties.template` captura apenas `restaurant_profiles` (janelas e identificador) com `snapshot.mode=initial` e destino `ref.mongo.restaurant_profiles`.
- [ ] `ac3` `docker-compose.debezium-kappa.yml` separa Estágio 1 e Estágio 2 em profiles independentes para impedir execução simultânea de MongoDB e PostgreSQL pesados.
- [ ] `ac4` Testes estáticos validam ausência de segredos literais, uso obrigatório de Avro + Schema Registry e persistência local de offsets (`FileOffsetBackingStore`).

## Notes

Referência: [02-prd.md](../../.claude/projetos/azure-kappa/02-prd.md), seções 2, 3 e 4. Não ligar containers nem alterar o Postgres/MongoDB local nesta task.
