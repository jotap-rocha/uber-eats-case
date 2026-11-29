# Infra de teste do Warehouse Azure

**Status:** done (2026-11-20)  
**Blocked by:** none

## What to build

Base de qualidade das próximas tasks: configuração do `ruff` e do `pytest` para `azure/`, o lint `sqlglot` (dialeto T-SQL) que barra construções proibidas no Synapse, o auxiliar do container SQL Server local descartável e o teste permanente das políticas do `agent-policies` criadas na fase do harness.

## Acceptance criteria

- [x] `ac1` `ruff check azure/` passa e a configuração vive no `pyproject.toml`. — tested by: comando no manifesto: `ruff check azure/`
- [x] `ac2` O marker `sqlserver` está registrado, fora do `addopts`, com o motivo escrito; `pytest -q` sem `-m` não coleta testes `sqlserver`. — tested by: azure/tests/test_pytest_config.py::test_sqlserver_marker_excluded_by_default
- [x] `ac3` O lint `sqlglot` barra trigger, UDF escalar e `MERGE` não suportado, e aceita um script válido. — tested by: azure/tests/test_sqlglot_lint.py::test_blocks_forbidden_constructs e ::test_accepts_valid_script
- [x] `ac4` As políticas do `agent-policies` (apply, apply em PRD, pool, ADF, `--profile PRD`, storage) respondem ask/deny/allow como esperado numa matriz de 25 comandos, e `python -m config.agent_policies check` passa. — tested by: azure/tests/test_agent_policies.py::test_policy_matrix
- [x] `ac5` O auxiliar do container SQL Server usa `--rm`, não cria volume nomeado e se recusa a subir com Airbyte ou simulador em execução ou com pouca memória livre (testado com saída simulada do Docker). — tested by: azure/tests/test_sqlserver_fixture.py::test_refuses_when_airbyte_running

## Notes

A bateria de 25 comandos nasceu como script descartável na fase 3; aqui vira teste permanente. Rule: `.claude/rules/azure-warehouse-sql.md`. Nunca colocar o texto dos comandos bloqueados em comando de shell do agente (o hook bloqueia): os casos ficam no arquivo de teste.

### Fechamento (2026-11-20)

- **Gate:** `ruff check azure/` e `mypy azure/src` verdes; `pytest -q azure/tests` com 73 passed; os 110 testes da regeração (no `.venv` de `shared/gen`) seguem verdes com o novo `addopts`. Evidence-gate: 5 critérios, exit 0 (`.claude/projetos/azure-warehouse/evidencias/tasks/01.yaml`).
- **Revisor (`revisor-codigo`):** 1ª rodada **bloqueado** (B1: a trava do simulador não lia os processos do host; mais 8 ressalvas). Corrigido: `read_host_processes()`, `host_processes` obrigatório e falha fechada, senha só por ambiente, detecção pela imagem, `TokenError` tratado, aviso `dynamic-sql`, testes de `lint_numbered_scripts` com `tmp_path`, `conftest` com instrução clara, comentário do `addopts`. 2ª rodada **aprovado com ressalvas**; as 4 ressalvas novas (regex do simulador, senha fora do `repr`, decodificação do `ps`, `EXEC (@var)`) também foram tratadas.
- **Limites conhecidos do lint:** SQL dinâmico dentro de literal ou variável não é analisado (só gera aviso `dynamic-sql`). `MERGE` é aviso até o teste do Synapse (D19). O `test_repo_scripts` passa de forma vazia até existir o primeiro script `NNN_*.sql` (task 04).
- **Convenção:** scripts numerados são `NNN_nome.sql` (3 dígitos); os legados sem número ficam fora do lint.
- **Ambiente:** `sqlglot` instalado no Python global; dependências em `azure/requirements-test.txt` (instrução em `CONTEXT.md`).
- **Sem commit ainda:** aguarda a confirmação do usuário.
