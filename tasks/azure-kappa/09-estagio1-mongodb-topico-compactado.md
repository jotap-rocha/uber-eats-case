# Estágio 1: MongoDB → tópico compactado e desligamento local (Fase 2)

**Status:** not started  
**Blocked by:** tasks/azure-kappa/08-provisionamento-confluent-cloud.md

## What to build

Executar o protocolo do Estágio 1: subir apenas o MongoDB local (`rs0`) + Debezium Server (`mongo-stage1`) apontando para o bootstrap SASL_SSL da Confluent Cloud e Schema Registry Avro; aguardar conclusão do `snapshot.mode=initial` de `restaurant_profiles` para `ref.mongo.restaurant_profiles`; conferir contagem de documentos, chave `restaurant_id` e schema registrado; **desligar o MongoDB local e o Debezium Server (perfil Mongo)** antes de iniciar o Estágio 2.

## Acceptance criteria

- [ ] `ac1` `ref.mongo.restaurant_profiles` contém 100% dos restaurantes esperados (235 documentos), com chave `restaurant_id` e schema Avro registrado no Schema Registry.
- [ ] `ac2` Política `cleanup.policy=compact` confirmada no tópico (retenção infinita dos perfis).
- [ ] `ac3` MongoDB local e contêiner `mongo-stage1` desligados ao fim da task, liberando RAM para o Estágio 2.

## Notes

Regra dura de hardware local: nunca rodar Estágio 1 e Estágio 2 simultaneamente.
