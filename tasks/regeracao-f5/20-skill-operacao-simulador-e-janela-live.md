# Skill de operação do simulador e validação controlada em `-Live`

> **Reescrita em 2026-12-19 (`harness-iterate`):** ajustada de `20-operacao-continua-e-skill.md`. Não deixa ShadowTraffic nem simulador rodando continuamente sem consumidor ativo; incorpora os cenários dirigidos da ADR 021 na skill.

**Status:** done (concluída em 2026-12-20)  
**Blocked by:** tasks/regeracao-f5/19-higienizacao-fontes-locais-e-airbyte.md

## What to build

1. Criar a skill de operação do simulador (consequência da ADR 007), cobrindo: consulta de status (`-Status`), retomada limpa em `-Live`, parada segura (Ctrl-C), ativação dos 2 cenários de falha dirigidos da ADR 021 para testes do Kappa e invariantes de segurança dos bancos locais.
2. Executar uma janela curta e controlada do simulador em `-Live` (somente com confirmação explícita do usuário) para validar a retomada a partir do histórico de 1 ano e desligar em seguida.

## Acceptance criteria

- [x] `ac1` Skill `.claude/skills/simulador-operar/SKILL.md` criada, registrada em `.claude/projetos/regeracao-f5/03-harness.md` e validada com `python scripts/tooling/validate-agent-router.py` (`OK (82 agentes, 33 hints)`).
- [x] `ac2` Janela controlada (`python -m simulator run --max-events 200`) executada e encerrada limpa (`+25` pedidos: `orders=400768`, `ultimo_pedido=2026-11-12 09:08:55.497471`, `sim_exit=0`), `python -m simulator.gate` verde (**47/47**), e `oracle-ubereats` desligado ao final (sem gerador/simulador rodando).
