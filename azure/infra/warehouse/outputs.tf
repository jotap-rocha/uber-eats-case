# Pergunta que responde: "o que o pipeline, os scripts SQL e a estimativa de custo precisam saber do Warehouse?"
# Só nomes, IDs de recurso e números de custo; nada sensível.

output "workspace_name" {
  description = "Nome do workspace Synapse."
  value       = azurerm_synapse_workspace.warehouse.name
}

output "sql_endpoint" {
  description = "Endpoint SQL do workspace (para o sqlcmd, com autenticação Entra)."
  value       = azurerm_synapse_workspace.warehouse.connectivity_endpoints["sql"]
}

output "pool_name" {
  description = "Nome do pool dedicado."
  value       = azurerm_synapse_sql_pool.warehouse.name
}

output "pool_id" {
  description = "ID do pool (escopo do RBAC do ADF)."
  value       = azurerm_synapse_sql_pool.warehouse.id
}

output "adf_name" {
  description = "Nome do Data Factory."
  value       = azurerm_data_factory.orchestrator.name
}

output "adf_principal_id" {
  description = "Object ID da identidade gerenciada do ADF (usada para criar o usuário no pool, US 20)."
  value       = azurerm_data_factory.orchestrator.identity[0].principal_id
}

output "dw_hourly_price_usd" {
  description = "Preço/hora planejado do DW100c (reconfirmar antes do apply)."
  value       = var.dw_hourly_price_usd
}

output "post_apply_reminder" {
  description = "Lembrete de custo exibido no fim do apply."
  value       = "ATENCAO: o pool dedicado nasce LIGADO e cobra por hora ativa. Pause-o logo apos o apply (decisao do usuario)."
}

output "estimated_daily_cost_usd" {
  description = "Estimativa por dia com o pool ligado 24 h (preço/hora x 24). O pool pausado não cobra computação."
  value       = floor(var.dw_hourly_price_usd * 24 * 100 + 0.5) / 100 # arredonda para 2 casas
}
