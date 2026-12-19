# Provisionamento na Confluent Cloud (Fase 1)

**Status:** not started  
**Blocked by:** tasks/azure-kappa/07-gate-abertura-conta-confluent.md

## What to build

Com a conta trial criada pelo usuário diretamente em `confluent.io` (US$ 400 / 30 dias), rodar `terraform plan` + estimativa por hora/dia + aguardar "ok" explícito do usuário + `terraform apply` em `azure/kappa/infra/`, provisionando Environment (Stream Governance Essentials), Cluster Basic na Azure (`brazilsouth`/`eastus`), API Keys segregadas, Flink Compute Pool (`max_cfu = 5..10`), os 12 tópicos pré-criados com suas políticas e compatibilidade `BACKWARD` nos subjects `curated.*`.

## Acceptance criteria

- [ ] `ac1` `terraform plan` e estimativa de custo revisados e aprovados pelo usuário antes do `apply`.
- [ ] `ac2` Todos os 12 tópicos existem no cluster com `cleanup.policy` e retenções idênticas à seção 5 do PRD (zero auto-create).
- [ ] `ac3` Schema Registry (Stream Governance Essentials) ativo com compatibilidade `BACKWARD` configurada para `curated.*` e credenciais salvas apenas fora do git.
- [ ] `ac4` Compute Pool Flink provisionado sem nenhum statement ativo ao final da task (custo CFU = 0).

## Notes

Início do relógio de 30 dias do trial Confluent (marcar data de abertura e data da trava do Dia 25 no `STATUS.md`).
