# Task 03 - RBAC mínimo (sem credencial: provider simulado).
# Pergunta que responde: "o ADF só consegue ligar, pausar e ler o estado do pool? o Synapse lê a landing sem chave?"

mock_provider "azurerm" {
  # IDs de mentira bem formados (o provider valida o formato do ID de recurso; nenhum valor é real).
  mock_data "azurerm_resource_group" {
    defaults = {
      id       = "/subscriptions/SUBSCRIPTION_ID_PLACEHOLDER/resourceGroups/rg-ubereats-wh-mock"
      location = "eastus2"
    }
  }

  # UUIDs de mentira (só zeros): o provider exige formato de UUID para object_id e tenant_id.
  mock_data "azurerm_client_config" {
    defaults = {
      object_id       = "00000000-0000-0000-0000-000000000001"
      tenant_id       = "00000000-0000-0000-0000-000000000002"
      subscription_id = "SUBSCRIPTION_ID_PLACEHOLDER"
    }
  }

  mock_data "azurerm_storage_account" {
    defaults = {
      id = "/subscriptions/SUBSCRIPTION_ID_PLACEHOLDER/resourceGroups/rg-ubereats-wh-mock/providers/Microsoft.Storage/storageAccounts/stubereatswhmock"
    }
  }

  mock_resource "azurerm_synapse_workspace" {
    defaults = {
      id = "/subscriptions/SUBSCRIPTION_ID_PLACEHOLDER/resourceGroups/rg-ubereats-wh-mock/providers/Microsoft.Synapse/workspaces/syn-mock"
    }
  }

  mock_resource "azurerm_synapse_sql_pool" {
    defaults = {
      id = "/subscriptions/SUBSCRIPTION_ID_PLACEHOLDER/resourceGroups/rg-ubereats-wh-mock/providers/Microsoft.Synapse/workspaces/syn-mock/sqlPools/dw"
    }
  }
}

# O ID do pool só é conhecido depois do apply; para comparar escopos no plan, damos um ID de mentira bem formado.
override_resource {
  target          = azurerm_synapse_sql_pool.warehouse
  override_during = plan
  values = {
    id = "/subscriptions/SUBSCRIPTION_ID_PLACEHOLDER/resourceGroups/rg-ubereats-wh-mock/providers/Microsoft.Synapse/workspaces/syn-mock/sqlPools/dw"
  }
}

variables {
  env               = "dsv"
  subscription_id   = "SUBSCRIPTION_ID_PLACEHOLDER"
  entra_admin_login = "admin@example.com"
}

run "adf_role_has_only_resume_pause_and_read" {
  command = plan

  assert {
    condition = toset(azurerm_role_definition.adf_pool_operator.permissions[0].actions) == toset([
      "Microsoft.Synapse/workspaces/sqlPools/read",
      "Microsoft.Synapse/workspaces/sqlPools/pause/action",
      "Microsoft.Synapse/workspaces/sqlPools/resume/action",
    ])
    error_message = "a identidade do ADF só pode ler o estado, pausar e retomar o pool (US 20)"
  }

  assert {
    condition     = length(azurerm_role_definition.adf_pool_operator.permissions[0].not_actions) == 0
    error_message = "sem exceções: o escopo mínimo é dado pela lista fechada de ações"
  }

  assert {
    condition     = length(azurerm_role_definition.adf_pool_operator.permissions[0].data_actions) == 0
    error_message = "o papel do ADF não toca em dados"
  }
}

run "adf_role_is_scoped_to_the_pool_only" {
  command = plan

  assert {
    condition     = azurerm_role_assignment.adf_operates_pool.scope == azurerm_synapse_sql_pool.warehouse.id
    error_message = "o papel do ADF vale só no pool, não no resource group nem na assinatura"
  }

  assert {
    condition     = length(azurerm_role_definition.adf_pool_operator.assignable_scopes) == 1
    error_message = "o papel customizado só pode ser atribuído a um escopo"
  }

  assert {
    condition     = tolist(azurerm_role_definition.adf_pool_operator.assignable_scopes)[0] == azurerm_synapse_sql_pool.warehouse.id
    error_message = "o único escopo atribuível do papel do ADF é o pool"
  }

  assert {
    condition     = azurerm_role_definition.adf_pool_operator.scope == azurerm_synapse_sql_pool.warehouse.id
    error_message = "o papel é definido no escopo do pool"
  }
}

run "synapse_reads_the_landing_by_identity_with_read_only_role" {
  command = plan

  assert {
    condition     = azurerm_role_assignment.synapse_reads_landing.role_definition_name == "Storage Blob Data Reader"
    error_message = "o Synapse só lê a landing (permissão mínima, sem chave)"
  }

  assert {
    condition     = endswith(azurerm_role_assignment.synapse_reads_landing.scope, "/containers/landing")
    error_message = "a leitura é restrita ao container landing"
  }
}

run "synapse_default_storage_role_is_scoped_to_its_own_container" {
  command = plan

  assert {
    condition     = azurerm_role_assignment.synapse_default_storage.role_definition_name == "Storage Blob Data Contributor"
    error_message = "o workspace precisa gravar no próprio filesystem padrão"
  }

  assert {
    condition     = endswith(azurerm_role_assignment.synapse_default_storage.scope, "/containers/synapse")
    error_message = "a escrita é restrita ao container synapse, nunca à landing"
  }
}
