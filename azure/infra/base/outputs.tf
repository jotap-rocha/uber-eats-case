# Pergunta que responde: "o que o módulo warehouse precisa saber da base?" Só nomes e IDs de recurso, nada sensível.

output "resource_group_name" {
  description = "Nome do resource group do Warehouse."
  value       = azurerm_resource_group.warehouse.name
}

output "resource_group_id" {
  description = "ID do resource group (escopo de RBAC e budget)."
  value       = azurerm_resource_group.warehouse.id
}

output "storage_account_name" {
  description = "Nome da storage account ADLS Gen2."
  value       = azurerm_storage_account.landing.name
}

output "storage_account_id" {
  description = "ID da storage account (escopo de RBAC)."
  value       = azurerm_storage_account.landing.id
}

output "landing_filesystem_name" {
  description = "Nome do container landing."
  value       = azurerm_storage_data_lake_gen2_filesystem.landing.name
}

output "synapse_filesystem_name" {
  description = "Nome do filesystem padrão do workspace Synapse."
  value       = azurerm_storage_data_lake_gen2_filesystem.synapse.name
}

output "landing_filesystem_id" {
  description = "ID do filesystem landing."
  value       = azurerm_storage_data_lake_gen2_filesystem.landing.id
}
