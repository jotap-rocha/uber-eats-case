# Encerramento FinOps até o Dia 25 (Fase 6)

**Status:** not started  
**Blocked by:** tasks/azure-kappa/12-provas-kappa-replay-e-veredito.md

## What to build

Executar o protocolo obrigatório de encerramento antes do Dia 25 do trial da Confluent Cloud (nunca deixar passar do dia 30): coletar todas as evidências finais (prints, métricas de custo real, latência, replay e veredito), confirmar `STOP` em todos os statements Flink, desligar Debezium Server e simulador locais, remover o replication slot `debezium_ubereats_kappa` no Postgres (com confirmação explícita do usuário), executar `terraform destroy` em `azure/kappa/infra/` (com confirmação) e escrever a retrospectiva `.claude/projetos/azure-kappa/05-retro.md`.

## Acceptance criteria

- [ ] `ac1` Evidências de custo real (dentro do trial de US$ 400), latência e veredito arquivadas antes da destruição.
- [ ] `ac2` `terraform destroy` executado com confirmação explícita do usuário; zero cluster Kafka, Compute Pool ou Schema Registry remanescente na conta Confluent.
- [ ] `ac3` Debezium Server desligado e slot `debezium_ubereats_kappa` limpo no Postgres (para não reter WAL localmente).
- [ ] `ac4` Retrospectiva `05-retro.md` e `STATUS.md` (CONCLUÍDO) atualizados, e lembrete de retomada do `regeracao-f5` registrado.

## Notes

Trava crítica de billing (ADR 025): após os 30 dias do trial, recursos ativos passam a cobrar no cartão cadastrado. `terraform destroy` nunca é automático — sempre exige confirmação do usuário.
