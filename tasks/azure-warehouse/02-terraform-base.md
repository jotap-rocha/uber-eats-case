# Terraform base (RG, landing, budget)

**Status:** done, exceto ac5 (pendente com a conta; task 19) (2026-11-21)  
**Blocked by:** tasks/azure-warehouse/01-infra-de-teste.md

## What to build

Módulo `azure/infra/base`: resource group, ADLS Gen2 com o container `landing`, budget com alertas em 50/80/100% e o bootstrap do state remoto (lock, versionamento do blob, RBAC). Tudo parametrizado por `env` (dsv/prd), com nomes derivados por sufixo.

## Acceptance criteria

- [x] `ac1` `terraform fmt -check` e `terraform validate` (com `init -backend=false`) verdes em `azure/infra/base`. — tested by: azure/tests/test_terraform_modules.py::test_fmt_is_clean e ::test_validate_is_green
- [x] `ac2` Os nomes dos recursos derivam de `env` por sufixo; `plan` com `env=prd` roda sem alterar código, só trocando o `.tfvars` (provider simulado, sem credencial). — tested by: azure/infra/base/tests/naming.tftest.hcl::dsv_plan e ::prd_plan (via azure/tests/test_terraform_modules.py::test_terraform_test_suite_passes); exemplos `.tfvars` por env: azure/tests/test_infra_hygiene.py::test_tfvars_examples_cover_the_required_variables
- [x] `ac3` O budget com alertas em 50/80/100% está declarado no mesmo módulo do primeiro recurso pago. — tested by: azure/infra/base/tests/naming.tftest.hcl::budget_thresholds e ::credit_budget_when_enabled
- [x] `ac4` Sem outputs sensíveis, sem segredo e sem ID real de assinatura/tenant em arquivo versionado (placeholders); `fase1-ingestao` permanece inalterada; o script de bootstrap do state é seguro. — tested by: azure/tests/test_infra_hygiene.py, azure/tests/test_state_bootstrap.py
- [ ] `ac5` Lock do state testado com duas execuções concorrentes e restauração de versão anterior do blob: **pendente com a conta**. — tested by: teste com a conta (task 19); anotado no PRD

## Notes

Rule: `.claude/rules/azure-warehouse-infra.md`. Agente de apoio: `iac-engineer`. Nenhum `apply` nesta task. A pasta antiga `azure/infra/fase1-ingestao` é só referência.

### Fechamento (2026-11-21)

- **Gate:** `ruff`, `mypy` e `pytest -q azure/tests` verdes (168 testes), incluindo `terraform fmt -check`, `validate` e `terraform test` (14 execuções, provider simulado) no módulo `base`. Checagem de mutação feita (alterar um limiar do budget derruba o teste). Evidence-gate: ac1 a ac4 com exit 0; **ac5 pendente com a conta** (lock do state e restauração de versão do blob, task 19).
- **Revisor:** aprovado com ressalvas, sem bloqueante. Tratadas: (R1) role `Storage Blob Data Contributor` para quem aplica, senão o `apply` falharia com 403 ao criar o filesystem com a chave desligada; (R2) guarda do helper do Terraform (sem `ARM_*`, `AZURE_*`, `TF_CLI_ARGS*`, `TF_VAR_*`, `AZURE_CONFIG_DIR` vazio, `init` só com `-backend=false` e sem flags que o desfaçam, `test` só com `mock_provider`, versão mais nova numericamente); (R3) bootstrap com `--subscription` em todo `az`, retenção de blob e container, trava `CanNotDelete`, `ValidatePattern` e tipo de principal; (R4) budget do crédito desligado por padrão, validações > 0, `precondition`, `ignore_changes` no período; (R5) regex de segredo mais ampla (`*_password`, `*_access_key`), varredura pelo git e `fase1` comparada com o merge-base da `main`; (R6) 14 execuções cobrindo operador, e-mails, crédito, chave compartilhada, role e rejeições, com contagem mínima.
- **Divergência registrada:** o PRD fixa `azurerm` 4.x e foi mantido (`~> 4.81`). A KB `azure-terraform` do projeto fala em 5.x (a mais recente é a 5.14). Trocar é uma linha em `versions.tf`, mas muda o registro de resource providers (`resource_provider_registrations` passa a `none`). Atualizar a KB ou abrir ADR se a 5.x for adotada.
- **Ambiente:** Terraform 1.17.2 baixado com checksum conferido para `~/tools/terraform/1.17.2/`. Nesta máquina o handshake mTLS local entre o Terraform e **qualquer** plugin falha ("certificate signed by unknown authority"); o helper repete o comando com `TF_DISABLE_PLUGIN_TLS=1` só depois dessa falha, e só para `init -backend=false`, `fmt`, `validate` e `test`. Causa raiz não investigada.
- **Atenção para a conta:** o `.terraform.lock.hcl` de `azure/infra/base` precisa ser commitado. O budget mensal reinicia no mês-calendário, mas o crédito é de 30 dias a partir do cadastro: os percentuais são alerta aproximado. A moeda de cobrança da conta deve ser conferida no cadastro. Os registros de resource provider (`Microsoft.Consumption`, `Microsoft.Storage`) devem ser confirmados no primeiro `plan` real.
