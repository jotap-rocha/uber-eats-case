# Pergunta que responde: "que recursos formam a base do Warehouse e o que protege o crédito?"
# Resource group, ADLS Gen2 com o container `landing` e budgets com alertas em 50/80/100%.
# O budget nasce junto com o primeiro recurso pago (invariante de custo do CLAUDE.md).

locals {
  rg_name             = "rg-${var.project}-wh-${var.env}"
  storage_name        = "st${var.project}wh${var.env}" # 3 a 24 caracteres, minúsculas, sem hífen
  budget_thresholds   = [50, 80, 100]
  credit_budget_scope = "/subscriptions/${var.subscription_id}"
  common_tags = {
    project    = var.project
    arch       = "warehouse"
    env        = var.env
    managed_by = "terraform"
  }
}

# Identidade que roda o Terraform (você no plano B local, ou a identidade OIDC da esteira).
data "azurerm_client_config" "current" {}

resource "azurerm_resource_group" "warehouse" {
  name     = local.rg_name
  location = var.location
  tags     = local.common_tags
}

# ADLS Gen2: namespace hierárquico. O Airbyte local grava JSONL no container `landing`.
resource "azurerm_storage_account" "landing" {
  name                     = local.storage_name
  resource_group_name      = azurerm_resource_group.warehouse.name
  location                 = azurerm_resource_group.warehouse.location
  account_tier             = "Standard"
  account_replication_type = "LRS"
  account_kind             = "StorageV2"
  is_hns_enabled           = true

  min_tls_version                 = "TLS1_2"
  https_traffic_only_enabled      = true
  allow_nested_items_to_be_public = false
  shared_access_key_enabled       = var.allow_shared_key
  default_to_oauth_authentication = true

  # A landing é fonte de reprocessamento: exclusão acidental tem janela de recuperação.
  blob_properties {
    delete_retention_policy {
      days = 7
    }
  }

  tags = local.common_tags
}

# Com a chave compartilhada desligada, criar o filesystem (plano de dados) exige uma role de dados para quem
# aplica; Owner/Contributor de assinatura não têm essas permissões. A role leva alguns minutos para propagar:
# um 403 logo após criá-la é normal e o `apply` seguinte resolve.
resource "azurerm_role_assignment" "deployer_blob_data" {
  scope                = azurerm_storage_account.landing.id
  role_definition_name = "Storage Blob Data Contributor"
  principal_id         = data.azurerm_client_config.current.object_id
}

# Filesystem padrão do workspace Synapse (módulo warehouse). Fica na base porque a role de dados de quem aplica
# já vive aqui: com a chave compartilhada desligada, criar filesystem exige essa role, e a identidade que aplica o
# warehouse (por exemplo, a esteira) poderia receber 403.
resource "azurerm_storage_data_lake_gen2_filesystem" "synapse" {
  name               = "synapse"
  storage_account_id = azurerm_storage_account.landing.id

  depends_on = [azurerm_role_assignment.deployer_blob_data]
}

resource "azurerm_storage_data_lake_gen2_filesystem" "landing" {
  name               = "landing"
  storage_account_id = azurerm_storage_account.landing.id

  depends_on = [azurerm_role_assignment.deployer_blob_data]
}

# Budget do Warehouse (teto de planejamento: US$ 20), medido no resource group.
resource "azurerm_consumption_budget_resource_group" "warehouse" {
  name              = "budget-${var.project}-wh-${var.env}"
  resource_group_id = azurerm_resource_group.warehouse.id

  amount     = var.warehouse_budget_usd
  time_grain = "Monthly"

  time_period {
    start_date = var.budget_start_date
  }

  dynamic "notification" {
    for_each = local.budget_thresholds

    content {
      enabled        = true
      threshold      = notification.value
      operator       = "GreaterThan"
      threshold_type = "Actual"
      contact_emails = var.alert_emails
    }
  }

  lifecycle {
    # mudar start_date depois forçaria recriar o budget
    ignore_changes = [time_period]
  }
}

# Budget do crédito inteiro da free account, em nível de assinatura. Fica desligado por padrão: a assinatura é
# compartilhada com Lakehouse e Kappa, então ligue em UM só lugar (um ambiente, uma unidade) para não duplicar
# alertas. Os alertas têm 8 a 24 horas de atraso: a proteção real é a pausa do ADF e a checagem de fim de sessão.
resource "azurerm_consumption_budget_subscription" "credit" {
  count = var.create_credit_budget ? 1 : 0

  name            = "budget-credit-${var.project}-${var.env}"
  subscription_id = local.credit_budget_scope

  amount     = var.credit_amount_usd
  time_grain = "Monthly"

  time_period {
    start_date = var.budget_start_date
  }

  dynamic "notification" {
    for_each = local.budget_thresholds

    content {
      enabled        = true
      threshold      = notification.value
      operator       = "GreaterThan"
      threshold_type = "Actual"
      contact_emails = var.alert_emails
    }
  }

  lifecycle {
    ignore_changes = [time_period]

    precondition {
      condition     = var.credit_amount_usd != null
      error_message = "create_credit_budget = true exige credit_amount_usd (crédito lido no cadastro)."
    }
  }
}
