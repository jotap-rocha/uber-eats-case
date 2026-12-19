# Harness, freios e ajuste do cliente-operacao

**Status:** done (2026-12-19)  
**Blocked by:** none

## What to build

Criar a rule path-scoped `azure-kappa` (`.claude/rules/azure-kappa.md` e espelho `.cursor/rules/azure-kappa.mdc`), ajustar as 2 linhas do `cliente-operacao` (incluir Confluent Cloud/Kafka da ADR 025 e atualizar menção ao Lakehouse para pedidos perdidos), adicionar o freio mecânico de comandos pagos da Confluent CLI (`confluent flink statement create/start`, `confluent kafka cluster create/delete` = `ask`) em `agent-policies.yaml` com teste unitário, e configurar a suíte `pytest`/`ruff` em `azure/kappa/tests/`.

## Acceptance criteria

- [ ] `ac1` Rule `.claude/rules/azure-kappa.md` e espelho `.cursor/rules/azure-kappa.mdc` criados cobrindo `azure/kappa/**` e `azure/docs/MATRIZ_VEREDITO_OPERACAO.md` com todas as proibições duras da ADR 025 e checklist `STOP` de fim de sessão.
- [ ] `ac2` `cliente-operacao.md` atualizado nos dois lados (`.claude/` e `.cursor/`) aceitando Confluent Cloud/Kafka e citando pedidos perdidos no Lakehouse.
- [ ] `ac3` Freio mecânico `confluent` adicionado em `agent-policies.yaml` com teste verde provando bloqueio/confirmação (`ask`).
- [ ] `ac4` `python3 scripts/tooling/validate-agent-router.py` e `pytest`/`ruff` de `azure/kappa/` passam sem erros.

## Notes

Referência: [03-harness.md](../../.claude/projetos/azure-kappa/03-harness.md), decisões 1, 2, 4 e 8. Não alterar arquivos do `azure-warehouse`, `azure-lakehouse` nem `regeracao-f5`.
