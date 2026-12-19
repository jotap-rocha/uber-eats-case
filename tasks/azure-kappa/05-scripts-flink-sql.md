# Scripts Flink SQL stateful e query de replay v2

**Status:** done (2026-12-19)  
**Blocked by:** tasks/azure-kappa/02-contratos-avro-e-schema-registry.md, tasks/azure-kappa/04-configs-debezium-server.md

## What to build

Escrever e versionar em `azure/kappa/flink/` os scripts `.sql` para Confluent Cloud for Apache Flink Serverless:
1. `01_sources_and_watermarks.sql`: mapeamento das 8 tabelas `raw.pg.ubereats.*` e `ref.mongo.restaurant_profiles`, conversão explícita de `TIMESTAMP WITHOUT TIME ZONE` em `America/Sao_Paulo`, `WATERMARK FOR event_time AS event_time - INTERVAL '30' SECOND`, tabelas de referência com `changelog.mode = 'upsert'` e deduplicação por PK + `(cdc_ts, lsn)`.
2. `02_curated_tables.sql`: DDL de `curated.kappa_alertas` (`delete`, Avro) e `curated.kappa_painel` (`compact`/upsert, Avro).
3. `03_alerts_and_loss.sql`: Temporal Joins (`FOR SYSTEM_TIME AS OF`), os 4 alertas stateful (`RESTAURANT_UNRESPONSIVE`, `CITY_NO_DRIVERS`, `RESTAURANT_PREP_DELAY_SERIES`, `DRIVER_STALE_SHIFT`), tratamento de eventos atrasados (> 30 s) e perda evitável em pedidos (Pergunta 9).
4. `04_panel_projection.sql`: projeção `upsert` em `curated.kappa_painel` cobrindo Perguntas 3–8 e `data_up_to_ts` (A8).
5. `05_replay_v2.sql`: variação parametrizada (`fila >= 3`, `'scan.startup.mode' = 'earliest-offset'`) gravando em `curated.kappa_alertas_v2` para prova A10.

## Acceptance criteria

- [ ] `ac1` Todos os 5 scripts seguem os nomes exatos de colunas dos DDLs `ubereats.*` e dos contratos Avro da task 02.
- [ ] `ac2` Fuso `America/Sao_Paulo` e watermark de `30` segundos estão explícitos; Temporal Joins usam `FOR SYSTEM_TIME AS OF`.
- [ ] `ac3` Testes locais validam sintaxe/regras estáticas (nenhuma leitura de storage batch/ADLS, nenhum valor monetário, `STOP` documentado no cabeçalho operacional).

## Notes

Referência: [02-prd.md](../../.claude/projetos/azure-kappa/02-prd.md), seções 6, 7 e 8. Sem execução na Confluent Cloud nesta task.
