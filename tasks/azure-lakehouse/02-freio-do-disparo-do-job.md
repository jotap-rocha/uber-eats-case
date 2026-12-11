# Freio do disparo do Job

**Status:** done (2026-12-02)  
**Blocked by:** tasks/azure-lakehouse/01-infra-de-teste-lakehouse.md

## What to build

Fazer o freio mecânico impedir que o agente dispare a carga sozinho (ADR 015): os comandos de disparo do Databricks (`bundle run`, `jobs run-now` e `pipelines start-update`) passam a **pedir confirmação**, sem atrapalhar a leitura nem o `bundle validate`. A escrita no `PRD` continua bloqueada.

## Acceptance criteria

- [x] `ac1` Os três comandos de disparo retornam **ask** no motor de políticas. — tested by: azure/lakehouse/tests/test_agent_policies_lakehouse.py::test_dispatch_commands_ask
- [x] `ac2` Comandos de leitura (`bundle validate`, `jobs list`, `pipelines get`) passam livres. — tested by: azure/lakehouse/tests/test_agent_policies_lakehouse.py::test_read_commands_are_free
- [x] `ac3` Regressão: comando com o perfil `PRD` e verbo de escrita continua **deny**. — tested by: azure/lakehouse/tests/test_agent_policies_lakehouse.py::test_prd_write_still_denied
- [x] `ac4` `python -m config.agent_policies check` fica verde e o `settings.json` gerado não perde entradas existentes. — tested by: azure/lakehouse/tests/test_agent_policies_lakehouse.py::test_policies_check_green

## Notes

Os casos de teste ficam num arquivo lido pelo Python, **não** num *heredoc* de shell: o *matcher* faz busca no comando inteiro e já bloqueou comandos de teste (visto no Warehouse e nesta fase). Alterar `agent-policies.yaml` e gerar o `settings.json` é mudança mecânica: mostrar o diff antes de aplicar.
