# Task 03 - módulo `warehouse` (sem credencial: provider simulado).
# Pergunta que responde: "o Synapse/ADF nascem com nomes por env, autenticação só Entra, sem senha SQL,
# pool DW100c e custo estimável?"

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

variables {
  subscription_id   = "SUBSCRIPTION_ID_PLACEHOLDER"
  entra_admin_login = "admin@example.com"
}

run "dsv_plan" {
  command = plan

  variables {
    env = "dsv"
  }

  assert {
    condition     = azurerm_synapse_workspace.warehouse.name == "syn-ubereats-wh-dsv"
    error_message = "nome do workspace deve derivar de env por sufixo"
  }

  assert {
    condition     = azurerm_data_factory.orchestrator.name == "adf-ubereats-wh-dsv"
    error_message = "nome do ADF deve derivar de env por sufixo"
  }

  assert {
    condition     = data.azurerm_resource_group.base.name == "rg-ubereats-wh-dsv"
    error_message = "o resource group lido da base deve seguir a convenção da base"
  }

  assert {
    condition     = data.azurerm_storage_account.landing.name == "stubereatswhdsv"
    error_message = "a storage account lida da base deve seguir a convenção da base"
  }
}

run "prd_plan" {
  command = plan

  variables {
    env = "prd"
  }

  assert {
    condition     = azurerm_synapse_workspace.warehouse.name == "syn-ubereats-wh-prd"
    error_message = "prd é só outro tfvars: o nome muda por sufixo, sem tocar no código"
  }

  assert {
    condition     = data.azurerm_storage_account.landing.name == "stubereatswhprd"
    error_message = "storage account em prd"
  }

  assert {
    condition     = azurerm_synapse_workspace.warehouse.tags["env"] == "prd"
    error_message = "tag env deve acompanhar a variável"
  }
}

run "entra_only_without_sql_password" {
  command = plan

  variables {
    env = "dsv"
  }

  assert {
    condition     = azurerm_synapse_workspace.warehouse.azuread_authentication_only == true
    error_message = "Synapse só com autenticação Entra (US 17)"
  }

  assert {
    condition     = azurerm_synapse_workspace.warehouse.sql_administrator_login_password == null
    error_message = "nenhuma senha SQL: nada de credencial no state (US 19)"
  }

  assert {
    condition     = azurerm_synapse_workspace.warehouse.sql_administrator_login == null
    error_message = "nenhum login SQL: autenticação só Entra"
  }

  assert {
    condition     = azurerm_synapse_workspace_aad_admin.warehouse.login == "admin@example.com"
    error_message = "o admin Entra do workspace vem da variável entra_admin_login"
  }

  assert {
    condition     = azurerm_synapse_workspace_sql_aad_admin.warehouse.login == "admin@example.com"
    error_message = "o admin SQL Entra (única porta administrativa do pool sem senha SQL) vem da mesma variável"
  }

  assert {
    condition     = azurerm_synapse_workspace.warehouse.storage_data_lake_gen2_filesystem_id == "https://stubereatswhdsv.dfs.core.windows.net/synapse"
    error_message = "o filesystem padrão vem da base (ID = URL do DFS), nunca criado aqui"
  }

  assert {
    condition     = azurerm_synapse_workspace.warehouse.identity[0].type == "SystemAssigned"
    error_message = "o workspace usa identidade gerenciada para ler a landing"
  }
}

run "pool_is_dw100c_and_cost_is_estimable" {
  command = plan

  variables {
    env = "dsv"
  }

  assert {
    condition     = azurerm_synapse_sql_pool.warehouse.sku_name == "DW100c"
    error_message = "pool dedicado DW100c (menor tamanho)"
  }

  assert {
    condition     = azurerm_synapse_sql_pool.warehouse.geo_backup_policy_enabled == false
    error_message = "sem backup geográfico: custo de armazenamento contido"
  }

  assert {
    condition     = output.dw_hourly_price_usd == 1.2
    error_message = "preço/hora do DW100c planejado (a reconfirmar antes do apply)"
  }

  assert {
    condition     = output.estimated_daily_cost_usd == 28.8
    error_message = "estimativa por dia = preço/hora x 24 (pool ligado o dia inteiro)"
  }
}

run "rejects_other_pool_sizes" {
  command = plan

  variables {
    env      = "dsv"
    pool_sku = "DW500c"
  }

  expect_failures = [var.pool_sku]
}

run "rejects_invalid_env" {
  command = plan

  variables {
    env = "staging"
  }

  expect_failures = [var.env]
}

run "rejects_empty_admin_login" {
  command = plan

  variables {
    env               = "dsv"
    entra_admin_login = ""
  }

  expect_failures = [var.entra_admin_login]
}

run "azure_services_firewall_rule_is_on_by_default" {
  command = plan

  variables {
    env = "dsv"
  }

  assert {
    condition     = length(azurerm_synapse_firewall_rule.allow_azure_services) == 1
    error_message = "o ADF alcança o Synapse pela regra 'permitir serviços do Azure'"
  }

  assert {
    condition     = length(azurerm_synapse_firewall_rule.client) == 0
    error_message = "nenhum IP de cliente liberado por padrão (a esteira abre uma regra temporária no job)"
  }
}

run "client_ip_rules_come_from_variables" {
  command = plan

  variables {
    env = "dsv"
    client_firewall_rules = {
      casa = { start_ip = "203.0.113.10", end_ip = "203.0.113.10" }
    }
  }

  assert {
    condition     = length(azurerm_synapse_firewall_rule.client) == 1
    error_message = "uma regra por entrada do mapa"
  }
}
