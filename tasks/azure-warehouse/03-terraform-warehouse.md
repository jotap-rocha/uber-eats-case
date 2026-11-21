# Terraform warehouse (Synapse, RBAC)

**Status:** done, exceto ac5 (pendente com a conta; task 19) (2026-11-21)  
**Blocked by:** tasks/azure-warehouse/02-terraform-base.md

## What to build

Módulo `azure/infra/warehouse`: Synapse workspace e pool DW100c, RBAC mínimo da identidade do ADF (resume, pause e leitura do estado do pool), leitura do Synapse na landing por identidade e variável com o preço/hora do DW100c para a estimativa. Lê os outputs da `base`. Resolve a dúvida da US 19 (senha SQL do Synapse) com `terraform validate`.

## Acceptance criteria

- [x] `ac1` `terraform fmt -check` e `terraform validate` verdes em `azure/infra/warehouse`; `plan` com `env=prd` (provider simulado) sem alterar código. — tested by: azure/tests/test_terraform_modules.py::test_fmt_is_clean[warehouse], ::test_validate_is_green[warehouse] e azure/infra/warehouse/tests/naming.tftest.hcl::prd_plan (via ::test_terraform_test_suite_passes)
- [x] `ac2` Resultado do `validate` sobre a senha SQL registrado: o schema do `azurerm` 4.81 aceita o workspace sem login nem senha SQL, então o Synapse nasce só com Entra (a confirmação pela API real é do teste do Synapse, D19). — tested by: azure/tests/test_infra_hygiene.py::test_no_sql_password_output e azure/infra/warehouse/tests/naming.tftest.hcl::entra_only_without_sql_password
- [x] `ac3` A identidade do ADF só tem as permissões `resume`, `pause` e leitura do estado do pool; o Synapse lê a landing por identidade, sem chave. — tested by: azure/infra/warehouse/tests/rbac.tftest.hcl (adf_role_has_only_resume_pause_and_read, adf_role_is_scoped_to_the_pool_only, synapse_reads_the_landing_by_identity_with_read_only_role)
- [x] `ac4` O preço/hora do DW100c é uma variável com comentário de reconfirmação antes do `apply` (US 11) e a estimativa por dia sai como output. — tested by: azure/tests/test_infra_hygiene.py::test_price_variable_documented e naming.tftest.hcl::pool_is_dw100c_and_cost_is_estimable
- [ ] `ac5` `plan`/`apply` contra a assinatura real, com estimativa por hora e por dia: **pendente com a conta**. — tested by: teste com a conta (task 19)

## Notes

Rule: `.claude/rules/azure-warehouse-infra.md`. Agentes: `iac-engineer`, `cloud-data-engineer`. Suporte de Synapse Pipelines no Terraform (vs ADF) é a confirmar. Pool nunca é destruído durante o projeto.

### Fechamento (2026-11-21)

- **Gate:** `ruff`, `mypy` e `pytest -q azure/tests` verdes (182 testes), incluindo `terraform fmt -check`, `validate` e `terraform test` do `warehouse` (13 execuções, provider simulado) e da `base` (14). Checagem de mutação (acrescentar `sqlPools/delete` ao papel do ADF derruba o teste de RBAC). Evidence-gate: ac1 a ac4 com exit 0; **ac5 pendente com a conta** (`plan`/`apply` reais com estimativa, task 19). A evidência da task 02 foi recoletada, porque a base ganhou o filesystem `synapse`.
- **Revisor:** aprovado com ressalvas, sem bloqueante. Tratadas: (R3) o filesystem `synapse` foi movido para a **base**, onde a role de dados do aplicador já existe (a identidade que aplica o warehouse poderia receber 403); (R1) além do admin do workspace, o admin **SQL** Entra (`azurerm_synapse_workspace_sql_aad_admin`), único meio administrativo do pool sem senha SQL; (R5) output `post_apply_reminder` avisando que o pool nasce ligado; (R7) teste de paridade de `rg_name` e `storage_name` entre base e warehouse; (R8) testes de escopo do papel do ADF, de `prevent_destroy` e de que o warehouse não cria recurso de plano de dados.
- **US 19 (senha SQL):** o schema do `azurerm` 4.81 marca `sql_administrator_login` e `_password` como opcionais, e há `azuread_authentication_only`. O módulo cria o Synapse sem login nem senha. Se a **API real** recusar a criação sem login, o teste do Synapse (D19) mostra; a alternativa (senha aleatória só de provisionamento, sem output, rotacionada ou desligada logo em seguida) está descrita em `main.tf`.
- **Pré-requisitos de quem aplica o warehouse** (documentados em `main.tf`): Contributor no resource group; User Access Administrator ou Owner para criar o papel customizado e as atribuições (Contributor não basta); a base aplicada antes.
- **Risco aceito:** a regra de firewall 0.0.0.0 ("permitir serviços do Azure") libera o endpoint para qualquer serviço Azure; mitigada por autenticação só Entra e sem senha SQL. Managed VNet ou IR com IP fixo custariam mais e ficam fora do escopo.
- **A validar na conta (task 19):** o `Until Online/Paused` do ADF pode exigir `Microsoft.Synapse/workspaces/read`; o `COPY INTO` com Managed Identity exige `ADMINISTER DATABASE BULK OPERATIONS` e `INSERT` na `stg` para quem executa (tasks de SQL); `azurerm_synapse_workspace_aad_admin` x `sql_aad_admin` sem diff permanente no `plan` real.
- **Cuidado de custo:** o provider não cria o pool pausado. Ele nasce **ligado** e cobra por hora ativa (US$ 1,20/h planejado, a reconfirmar; US$ 28,80/dia ligado); pause logo após o `apply`. `prevent_destroy` no pool impede `terraform test` com `apply` e teardown, por isso os testes só usam `plan`.
