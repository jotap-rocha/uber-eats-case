# Task 02 - convenções do módulo `base` (sem credencial: provider simulado).
# Pergunta que responde: "o mesmo código gera nomes por env, budget 50/80/100, landing privada e a role de dados?"

mock_provider "azurerm" {}

variables {
  subscription_id   = "SUBSCRIPTION_ID_PLACEHOLDER"
  alert_emails      = ["alerta@example.com"]
  credit_amount_usd = 200
  budget_start_date = "2026-12-01T00:00:00Z"
}

run "dsv_plan" {
  command = plan

  variables {
    env = "dsv"
  }

  assert {
    condition     = azurerm_resource_group.warehouse.name == "rg-ubereats-wh-dsv"
    error_message = "nome do resource group deve derivar de env por sufixo"
  }

  assert {
    condition     = azurerm_storage_account.landing.name == "stubereatswhdsv"
    error_message = "nome da storage account deve derivar de env por sufixo"
  }
}

run "prd_plan" {
  command = plan

  variables {
    env = "prd"
  }

  assert {
    condition     = azurerm_resource_group.warehouse.name == "rg-ubereats-wh-prd"
    error_message = "prd é só outro tfvars: o nome muda por sufixo, sem tocar no código"
  }

  assert {
    condition     = azurerm_storage_account.landing.name == "stubereatswhprd"
    error_message = "nome da storage account em prd"
  }

  assert {
    condition     = azurerm_resource_group.warehouse.tags["env"] == "prd"
    error_message = "tag env deve acompanhar a variável"
  }
}

run "budget_thresholds" {
  command = plan

  variables {
    env = "dsv"
  }

  assert {
    condition = toset([
      for n in azurerm_consumption_budget_resource_group.warehouse.notification : n.threshold
    ]) == toset([50, 80, 100])
    error_message = "o budget do Warehouse precisa dos alertas em 50, 80 e 100%"
  }

  assert {
    condition = alltrue([
      for n in azurerm_consumption_budget_resource_group.warehouse.notification :
      n.operator == "GreaterThan" && n.threshold_type == "Actual" && n.enabled
    ])
    error_message = "alertas devem ser GreaterThan, Actual e habilitados"
  }

  assert {
    condition = alltrue([
      for n in azurerm_consumption_budget_resource_group.warehouse.notification :
      contains(n.contact_emails, "alerta@example.com")
    ])
    error_message = "os alertas devem chegar aos e-mails informados"
  }

  assert {
    condition     = azurerm_consumption_budget_resource_group.warehouse.amount == 20
    error_message = "teto de planejamento do Warehouse: US$ 20"
  }
}

run "credit_budget_is_off_by_default" {
  command = plan

  variables {
    env = "dsv"
  }

  assert {
    condition     = length(azurerm_consumption_budget_subscription.credit) == 0
    error_message = "o budget do crédito (assinatura compartilhada) fica desligado por padrão"
  }
}

run "credit_budget_when_enabled" {
  command = plan

  variables {
    env                  = "dsv"
    create_credit_budget = true
  }

  assert {
    condition = toset([
      for n in azurerm_consumption_budget_subscription.credit[0].notification : n.threshold
    ]) == toset([50, 80, 100])
    error_message = "o budget do crédito precisa dos alertas em 50, 80 e 100%"
  }

  assert {
    condition     = azurerm_consumption_budget_subscription.credit[0].amount == 200
    error_message = "o budget do crédito usa credit_amount_usd"
  }
}

run "credit_budget_requires_the_amount" {
  command = plan

  variables {
    env                  = "dsv"
    create_credit_budget = true
    credit_amount_usd    = null
  }

  expect_failures = [azurerm_consumption_budget_subscription.credit]
}

run "landing_is_hns_and_private" {
  command = plan

  variables {
    env = "dsv"
  }

  assert {
    condition     = azurerm_storage_account.landing.is_hns_enabled == true
    error_message = "ADLS Gen2 exige namespace hierárquico"
  }

  assert {
    condition     = azurerm_storage_account.landing.shared_access_key_enabled == false
    error_message = "chave compartilhada desligada por padrão (SAS só por delegação de usuário)"
  }

  assert {
    condition     = azurerm_storage_account.landing.allow_nested_items_to_be_public == false
    error_message = "landing não pode ter acesso público"
  }

  assert {
    condition     = azurerm_storage_data_lake_gen2_filesystem.landing.name == "landing"
    error_message = "o container se chama landing"
  }

  assert {
    condition     = azurerm_storage_data_lake_gen2_filesystem.synapse.name == "synapse"
    error_message = "o filesystem padrão do Synapse nasce na base, onde a role de dados do aplicador já existe"
  }
}

run "shared_key_only_when_explicitly_allowed" {
  command = plan

  variables {
    env              = "dsv"
    allow_shared_key = true
  }

  assert {
    condition     = azurerm_storage_account.landing.shared_access_key_enabled == true
    error_message = "allow_shared_key = true deve ligar a chave compartilhada"
  }
}

run "deployer_has_blob_data_role" {
  command = plan

  variables {
    env = "dsv"
  }

  assert {
    condition     = azurerm_role_assignment.deployer_blob_data.role_definition_name == "Storage Blob Data Contributor"
    error_message = "quem aplica precisa de role de dados para criar o filesystem com a chave desligada"
  }
}

run "rejects_invalid_env" {
  command = plan

  variables {
    env = "staging"
  }

  expect_failures = [var.env]
}

run "rejects_budget_start_not_first_of_month" {
  command = plan

  variables {
    env               = "dsv"
    budget_start_date = "2026-12-15T00:00:00Z"
  }

  expect_failures = [var.budget_start_date]
}

run "rejects_empty_alert_emails" {
  command = plan

  variables {
    env          = "dsv"
    alert_emails = []
  }

  expect_failures = [var.alert_emails]
}

run "rejects_invalid_alert_email" {
  command = plan

  variables {
    env          = "dsv"
    alert_emails = ["nao-e-email"]
  }

  expect_failures = [var.alert_emails]
}

run "rejects_zero_budget" {
  command = plan

  variables {
    env                  = "dsv"
    warehouse_budget_usd = 0
  }

  expect_failures = [var.warehouse_budget_usd]
}
