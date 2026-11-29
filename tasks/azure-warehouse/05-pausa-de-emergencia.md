# Pausa de emergência e estado do pool

**Status:** done, exceto ac5 (pendente com a conta; task 18) (2026-11-21)  
**Blocked by:** tasks/azure-warehouse/01-infra-de-teste.md

## What to build

Comando `az` de pausa de emergência documentado (executado só pelo usuário) e utilitário Python de leitura do estado do pool, usado na checagem de fim de sessão. Cobre a US 71.

## Acceptance criteria

- [x] `ac1` O utilitário interpreta Online, Paused, Pausing, Resuming e saída inesperada a partir de saída simulada do `az`. — tested by: azure/tests/test_pool_state.py::test_parses_states
- [x] `ac2` O utilitário só lê: nunca chama resume, pause nem delete. — tested by: azure/tests/test_pool_state.py::test_never_mutates
- [x] `ac3` O estado registrado em evidência não contém segredo nem ID real. — tested by: azure/tests/test_pool_state.py::test_evidence_has_no_ids
- [x] `ac4` O comando de pausa de emergência está documentado em `azure/docs/` e na skill `azure-warehouse-encerrar-sessao`. — tested by: azure/tests/test_pool_state.py::test_emergency_doc_has_the_pause_command_with_placeholders_only e ::test_skill_points_to_the_emergency_doc
- [ ] `ac5` Leitura do estado de um pool real: **pendente com a conta**. — tested by: teste com a conta (task 18)

## Notes

A pausa continua sendo ação do usuário (política `ask`); o utilitário nunca a executa.

### Fechamento (2026-11-21)

- **Gate:** `ruff`, `mypy` e `pytest -q azure/tests` verdes; evidence-gate com ac1 a ac4 (exit 0). **ac5 segue pendente com a conta** (leitura de um pool real, task 18).
- **Revisor:** aprovado com ressalvas (sem bloqueante). Tratadas: erro do `az` (ausente, sem login, timeout) vira `Unknown` sem imprimir nomes de recurso; `PYTHONPATH` documentado; casos de `needs_attention` fixados em teste (RESUMING, PAUSING e UNKNOWN sempre pedem atenção); ac4 passou a ter teste em vez de waiver.
- O utilitário só executa `show`; a pausa continua sendo ação do usuário (política `ask`).
