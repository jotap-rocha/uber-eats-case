# Apply de base e warehouse

**Status:** not started  
**Blocked by:** tasks/azure-warehouse/18-teste-do-synapse.md

## What to build

`apply` de `base` e `warehouse` pela esteira (plano B: `apply` local com `plan`, estimativa e "ok", como exceção), com o budget 50/80/100% criado junto com o primeiro recurso pago.

## Acceptance criteria

- [ ] `ac1` `plan` com estimativa por hora e por dia mostrado e "ok" do usuário antes de cada `apply`: **pendente com a conta**. — tested by: evidência em evidencias/tasks/19/
- [ ] `ac2` Budget criado com o primeiro recurso pago; preço do DW100c reconfirmado: **pendente com a conta**. — tested by: evidência em evidencias/tasks/19/
- [ ] `ac3` Lock do state testado com duas execuções concorrentes e restauração de versão anterior do blob: **pendente com a conta**. — tested by: evidência em evidencias/tasks/19/
- [ ] `ac4` Pool pausado ao fim da sessão, verificado: **pendente com a conta**. — tested by: azure/tests/test_pool_state.py (utilitário da task 05)

## Notes

Só o usuário aprova; o agente nunca aprova nem aplica em PRD. Agente: `iac-engineer`.
