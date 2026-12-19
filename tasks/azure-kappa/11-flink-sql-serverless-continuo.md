# Processamento stateful no Apache Flink SQL Serverless (Fase 4)

**Status:** not started  
**Blocked by:** tasks/azure-kappa/10-estagio2-postgres-topicos-raw.md

## What to build

Aplicar na Confluent Cloud for Apache Flink os scripts `01` a `04` de `azure/kappa/flink/`: configurar watermarks (`INTERVAL '30' SECOND` em `America/Sao_Paulo`), tabelas versionadas de referência (`ref.mongo.restaurant_profiles`, `raw.pg.ubereats.restaurants`, `raw.pg.ubereats.cities`), Temporal Joins (`FOR SYSTEM_TIME AS OF`), os 4 alertas stateful + perda evitável gravando em `curated.kappa_alertas` e a projeção `upsert` gravando em `curated.kappa_painel`. Executar `STOP` em todos os statements ao final da sessão de teste.

## Acceptance criteria

- [ ] `ac1` Statements contínuos executam sem erro no Compute Pool (respeitando `max_cfu`), com Temporal Join enriquecendo nomes de restaurante/cidade e janelas do MongoDB (mesmo com Mongo local desligado).
- [ ] `ac2` Mensagens chegam em `curated.kappa_alertas` e `curated.kappa_painel` validadas pelo Schema Registry Avro (`BACKWARD`, critério C1).
- [ ] `ac3` Todos os statements Flink colocados em `STOP` ao final da sessão (evidência de Compute Pool escalando a zero).

## Notes

Seguir protocolo FinOps (Fase 6): nunca encerrar sessão com statement ativo no Compute Pool.
