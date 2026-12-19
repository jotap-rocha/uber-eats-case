# Skill de operação do simulador e validação controlada em `-Live`

> **Reescrita em 2026-12-19 (`harness-iterate`):** ajustada de `20-operacao-continua-e-skill.md`. Não deixa ShadowTraffic nem simulador rodando continuamente sem consumidor ativo; incorpora os cenários dirigidos da ADR 021 na skill.

**Status:** not started (aprovada em 2026-12-19)  
**Blocked by:** tasks/regeracao-f5/19-higienizacao-fontes-locais-e-airbyte.md

## What to build

1. Criar a skill de operação do simulador (consequência da ADR 007), cobrindo: consulta de status (`-Status`), retomada limpa em `-Live`, parada segura (Ctrl-C), ativação dos 2 cenários de falha dirigidos da ADR 021 para testes do Kappa e invariantes de segurança dos bancos locais.
2. Executar uma janela curta e controlada do simulador em `-Live` (somente com confirmação explícita do usuário) para validar a retomada a partir do histórico de 1 ano e desligar em seguida.

## Acceptance criteria

- [ ] `ac1` Skill de operação do simulador criada, registrada e validada com `python3 scripts/tooling/validate-agent-router.py`.
- [ ] `ac2` Janela curta em `-Live` executada e parada de forma limpa (sem deixar gerador/simulador rodando ao fim), com gate do banco consistente após a parada.
