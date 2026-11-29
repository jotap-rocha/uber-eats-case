# Pergunta que responde: "que recursos formam o Warehouse e quem pode fazer o quê com o pool?"
# Synapse (workspace + pool dedicado DW100c), ADF (orquestrador) e RBAC mínimo. Lê a base pelo NOME (mesma
# convenção do módulo base), sem acoplar states. O pipeline do ADF é da task 07.
#
# CUSTO: o pool dedicado cobra por hora ATIVA e nasce LIGADO depois do apply. Pause logo em seguida (decisão do
# usuário; o hook bloqueia o resume e pede "ok" para a pausa). Ligar por minutos paga a hora cheia.
# O pool nunca é apagado durante o projeto, só pausado (prevent_destroy abaixo).
#
# PRÉ-REQUISITOS de quem aplica este módulo (a base é aplicada antes e o filesystem `synapse` vem dela):
#   - Contributor no resource group;
#   - User Access Administrator (ou Owner) no escopo, para criar o papel customizado e as atribuições
#     (Microsoft.Authorization/roleDefinitions/write e roleAssignments/write; Contributor não basta);
#   - a identidade do ADF, ao criar o usuário no pool (US 20), precisa do admin SQL Entra declarado aqui.
# Risco a validar na task 19: o `Until Online/Paused` do ADF pode exigir Microsoft.Synapse/workspaces/read.
# `prevent_destroy` impede também um `terraform test` com `apply` e teardown: os testes deste módulo só usam plan.

locals {
  rg_name          = "rg-${var.project}-wh-${var.env}"
  storage_name     = "st${var.project}wh${var.env}"
  workspace_name   = "syn-${var.project}-wh-${var.env}"
  adf_name         = "adf-${var.project}-wh-${var.env}"
  landing_scope    = "${data.azurerm_storage_account.landing.id}/blobServices/default/containers/landing"
  synapse_fs_scope = "${data.azurerm_storage_account.landing.id}/blobServices/default/containers/synapse"
  entra_admin_oid  = coalesce(var.entra_admin_object_id, data.azurerm_client_config.current.object_id)
  common_tags = {
    project    = var.project
    arch       = "warehouse"
    env        = var.env
    managed_by = "terraform"
  }
}

data "azurerm_client_config" "current" {}

# Lidos da base (mesmos nomes derivados de project e env).
data "azurerm_resource_group" "base" {
  name = local.rg_name
}

data "azurerm_storage_account" "landing" {
  name                = local.storage_name
  resource_group_name = data.azurerm_resource_group.base.name
}

# Autenticação só Entra: sem login nem senha SQL (US 17 e 19). O schema do azurerm 4.81 aceita o workspace sem
# sql_administrator_login(_password). Se a API recusar a criação sem login, o teste do Synapse (D19) mostra:
# a alternativa é uma senha aleatória só de provisionamento (random_password, sem output), logo desligada por
# azuread_authentication_only e rotacionada, considerando as versões antigas do blob do state.
resource "azurerm_synapse_workspace" "warehouse" {
  name                = local.workspace_name
  resource_group_name = data.azurerm_resource_group.base.name
  location            = var.location
  # Filesystem criado na base (ID = URL do DFS). A base precisa ser aplicada antes deste módulo.
  storage_data_lake_gen2_filesystem_id = "https://${local.storage_name}.dfs.core.windows.net/synapse"

  azuread_authentication_only     = true
  public_network_access_enabled   = var.public_network_access_enabled
  managed_virtual_network_enabled = false # rede gerenciada custa mais e não faz parte do escopo

  identity {
    type = "SystemAssigned"
  }

  tags = local.common_tags
}

# Dois administradores Entra distintos: o do workspace (Synapse) e o SQL (quem conecta ao pool com Entra e cria o
# usuário do ADF, US 20). Sem senha SQL, o admin SQL Entra é a única porta de entrada administrativa no pool.
resource "azurerm_synapse_workspace_aad_admin" "warehouse" {
  synapse_workspace_id = azurerm_synapse_workspace.warehouse.id
  login                = var.entra_admin_login
  object_id            = local.entra_admin_oid
  tenant_id            = data.azurerm_client_config.current.tenant_id
}

resource "azurerm_synapse_workspace_sql_aad_admin" "warehouse" {
  synapse_workspace_id = azurerm_synapse_workspace.warehouse.id
  login                = var.entra_admin_login
  object_id            = local.entra_admin_oid
  tenant_id            = data.azurerm_client_config.current.tenant_id
}

# O ADF alcança o Synapse pela regra "permitir serviços do Azure" (0.0.0.0). RISCO ACEITO: a regra libera o
# endpoint para qualquer serviço Azure, de qualquer assinatura. Mitigações: autenticação só Entra, sem senha SQL e
# sem rede privada (Managed VNet ou IR com IP fixo custariam mais e estão fora do escopo; ver a nota da task 03).
resource "azurerm_synapse_firewall_rule" "allow_azure_services" {
  count = var.allow_azure_services ? 1 : 0

  name                 = "AllowAllWindowsAzureIps"
  synapse_workspace_id = azurerm_synapse_workspace.warehouse.id
  start_ip_address     = "0.0.0.0"
  end_ip_address       = "0.0.0.0"
}

resource "azurerm_synapse_firewall_rule" "client" {
  for_each = var.client_firewall_rules

  name                 = each.key
  synapse_workspace_id = azurerm_synapse_workspace.warehouse.id
  start_ip_address     = each.value.start_ip
  end_ip_address       = each.value.end_ip
}

# Pool dedicado: o único recurso de custo contínuo do módulo (cobra por hora ativa).
resource "azurerm_synapse_sql_pool" "warehouse" {
  name                 = "dw"
  synapse_workspace_id = azurerm_synapse_workspace.warehouse.id
  sku_name             = var.pool_sku
  create_mode          = "Default"
  storage_account_type = "LRS"

  geo_backup_policy_enabled = false

  tags = local.common_tags

  lifecycle {
    # O pool nunca é apagado durante o projeto, só pausado. Remover esta trava só no encerramento, com decisão do usuário.
    prevent_destroy = true
  }
}

# ADF: orquestrador (liga o pool, carrega, pausa). Pipeline e gatilho (desligado) são da task 07.
resource "azurerm_data_factory" "orchestrator" {
  name                = local.adf_name
  resource_group_name = data.azurerm_resource_group.base.name
  location            = var.location

  identity {
    type = "SystemAssigned"
  }

  tags = local.common_tags
}

# RBAC mínimo da identidade do ADF: ler o estado do pool, pausar e retomar. Nada de dados, nada fora do pool (US 20).
resource "azurerm_role_definition" "adf_pool_operator" {
  name        = "role-adf-pool-operator-${var.project}-${var.env}"
  scope       = azurerm_synapse_sql_pool.warehouse.id
  description = "Ler o estado, pausar e retomar o pool dedicado do Warehouse (usado pelo ADF)."

  permissions {
    actions = [
      "Microsoft.Synapse/workspaces/sqlPools/read",
      "Microsoft.Synapse/workspaces/sqlPools/pause/action",
      "Microsoft.Synapse/workspaces/sqlPools/resume/action",
    ]
    not_actions      = []
    data_actions     = []
    not_data_actions = []
  }

  assignable_scopes = [azurerm_synapse_sql_pool.warehouse.id]
}

resource "azurerm_role_assignment" "adf_operates_pool" {
  scope              = azurerm_synapse_sql_pool.warehouse.id
  role_definition_id = azurerm_role_definition.adf_pool_operator.role_definition_resource_id
  principal_id       = azurerm_data_factory.orchestrator.identity[0].principal_id

  # a identidade acabou de ser criada: evita falha por atraso de replicação no Entra
  skip_service_principal_aad_check = true
}

# O Synapse lê a landing pela identidade do workspace (COPY INTO com Managed Identity), sem chave, só no container.
resource "azurerm_role_assignment" "synapse_reads_landing" {
  scope                            = local.landing_scope
  role_definition_name             = "Storage Blob Data Reader"
  principal_id                     = azurerm_synapse_workspace.warehouse.identity[0].principal_id
  skip_service_principal_aad_check = true
}

# O workspace grava só no próprio filesystem padrão.
resource "azurerm_role_assignment" "synapse_default_storage" {
  scope                            = local.synapse_fs_scope
  role_definition_name             = "Storage Blob Data Contributor"
  principal_id                     = azurerm_synapse_workspace.warehouse.identity[0].principal_id
  skip_service_principal_aad_check = true
}
