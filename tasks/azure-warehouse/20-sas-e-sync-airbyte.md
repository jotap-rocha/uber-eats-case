# SAS e sync do Airbyte para a landing

**Status:** not started  
**Blocked by:** tasks/azure-warehouse/19-apply-base-e-warehouse.md

## What to build

O usuário gera o SAS do Airbyte via `az` (fora do Terraform e do git) e o Airbyte local grava JSONL na landing, com o simulador desligado.

## Acceptance criteria

- [ ] `ac1` O SAS tem escopo restrito ao container `landing` e validade curta (conferido por script que lê só os campos do token). — tested by: azure/tests/test_sas_scope.py::test_scope_and_expiry
- [ ] `ac2` Sync completo para a landing, com uma pasta por stream e envelope `_airbyte_data`: **pendente com a conta**. — tested by: evidência em evidencias/tasks/20/
- [ ] `ac3` Contagens por stream na landing conferidas contra a origem congelada: **pendente com a conta**. — tested by: evidência em evidencias/tasks/20/

## Notes

O SAS nunca é impresso em log. Airbyte só em janela de sync. O slot do Postgres segue as regras da D22.
