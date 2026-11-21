# Task 07 - pipeline, serviço vinculado e gatilho do ADF (sem credencial: provider simulado).
# Pergunta que responde: "o pipeline tem concorrência 1, o gatilho está DESLIGADO e nada leva credencial?"
# A semântica das dependências (pausa em todo desfecho, falha não mascarada) é provada em Python
# (azure/tests/test_adf_pipeline_definition.py), que simula o ADF sobre a mesma definição.

mock_provider "azurerm" {
  mock_data "azurerm_client_config" {
    defaults = {
      object_id       = "00000000-0000-0000-0000-000000000001"
      tenant_id       = "00000000-0000-0000-0000-000000000002"
      subscription_id = "SUBSCRIPTION_ID_PLACEHOLDER"
    }
  }

  mock_data "azurerm_resource_group" {
    defaults = {
      id       = "/subscriptions/SUBSCRIPTION_ID_PLACEHOLDER/resourceGroups/rg-ubereats-wh-mock"
      location = "eastus2"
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
  env               = "dsv"
  subscription_id   = "SUBSCRIPTION_ID_PLACEHOLDER"
  entra_admin_login = "admin@example.com"
}

run "pipeline_is_serialized_and_parameterized" {
  command = plan

  assert {
    condition     = azurerm_data_factory_pipeline.load.concurrency == 1
    error_message = "concorrência 1: a execução seguinte espera"
  }

  assert {
    condition     = toset(keys(azurerm_data_factory_pipeline.load.parameters)) == toset(["batch_id", "landing_prefix"])
    error_message = "o pipeline recebe o lote (batch_id) e o prefixo da landing"
  }
}

run "daily_trigger_is_declared_but_off" {
  command = plan

  assert {
    condition     = azurerm_data_factory_trigger_schedule.daily.activated == false
    error_message = "o gatilho diário é declarado e fica DESLIGADO: só o usuário dispara a carga"
  }

  assert {
    condition     = azurerm_data_factory_trigger_schedule.daily.frequency == "Day"
    error_message = "gatilho diário"
  }

  assert {
    condition     = azurerm_data_factory_trigger_schedule.daily.time_zone == "E. South America Standard Time"
    error_message = "fuso de Brasília (nome Windows)"
  }

  assert {
    condition     = azurerm_data_factory_trigger_schedule.daily.pipeline_name == azurerm_data_factory_pipeline.load.name
    error_message = "o gatilho aponta para o pipeline de carga"
  }
}

run "linked_service_uses_the_managed_identity" {
  command = plan

  assert {
    condition     = !can(regex("(?i)password|pwd|user id|uid", azurerm_data_factory_linked_service_synapse.pool.connection_string))
    error_message = "a connection string não leva usuário nem senha: o ADF usa a identidade gerenciada"
  }

  assert {
    condition     = can(regex("Initial Catalog=dw$", azurerm_data_factory_linked_service_synapse.pool.connection_string))
    error_message = "o serviço vinculado aponta para o banco do pool"
  }
}

run "pipeline_definition_is_valid_json_with_the_expected_shape" {
  command = plan

  assert {
    condition     = can(jsondecode(azurerm_data_factory_pipeline.load.activities_json))
    error_message = "activities_json deve ser JSON válido (renderizado do template)"
  }

  assert {
    condition = toset([for a in jsondecode(azurerm_data_factory_pipeline.load.activities_json) : a.name]) == toset([
      "VerificarLoteNovo", "FalhaVerificacao", "SeHaLoteNovo",
    ])
    error_message = "no topo: a verificação (antes de ligar o pool), o tratamento da falha da verificação e o IfCondition"
  }
}

run "adf_can_only_read_the_landing_listing" {
  command = plan

  assert {
    condition     = azurerm_role_assignment.adf_lists_landing.role_definition_name == "Storage Blob Data Reader"
    error_message = "o ADF só lê a landing (verificação de lote novo)"
  }

  assert {
    condition     = endswith(azurerm_role_assignment.adf_lists_landing.scope, "/containers/landing")
    error_message = "a leitura é restrita ao container landing"
  }
}
