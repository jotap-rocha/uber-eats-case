# Gate de abertura da conta Confluent Cloud

**Status:** parcial, pausada (2026-12-19 — Etapa A 6/6 verde; aguarda regeracao-f5 e decisão do usuário para Etapa B)  
**Blocked by:** tasks/azure-kappa/03-terraform-confluent-cloud.md, tasks/azure-kappa/04-configs-debezium-server.md, tasks/azure-kappa/05-scripts-flink-sql.md, tasks/azure-kappa/06-matriz-veredito-e-referencia-postgres.md

## What to build

Montar o checklist legível por máquina (`azure/kappa/gate/checklist.yaml` e `azure/docs/GATE_CONTA_CONFLUENT.md`) verificando que **toda a Etapa A está verde** antes de iniciar o relógio de 30 dias do trial em `confluent.io` (US$ 400). O gate confirma: (1) tasks 01–06 verdes; (2) pendência dos 2 cenários de falha dirigidos no simulador + `shm_size` concluída no `regeracao-f5`; (3) região Azure escolhida (`brazilsouth` ou `eastus`) e `max_cfu` definidos; (4) plano FinOps (STOP diário + trava do Dia 25) assinado pelo usuário; (5) confirmação de cadastro direto em `confluent.io` (nunca Azure Marketplace).

## Acceptance criteria

- [ ] `ac1` `azure/kappa/gate/checklist.yaml` e teste `test_confluent_gate.py` criados (vermelho até todos os itens estarem marcados).
- [ ] `ac2` Estimativa de consumo dentro do trial de US$ 400 registrada (Cluster Basic + Flink CFU-minuto + storage 3× pós-replicação + US$ 0 de Managed Connectors).
- [ ] `ac3` Decisão explícita do usuário de abrir a conta em `confluent.io` registrada com data (waiver humano obrigatório).

## Notes

A abertura do trial em `confluent.io` é independente da Azure Free Account do `azure-warehouse`. Nenhuma conta é aberta antes desta task.
