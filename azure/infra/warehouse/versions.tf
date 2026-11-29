# Módulo warehouse: Synapse Dedicated SQL Pool, ADF e RBAC mínimo.
# Pergunta que responde: "com quais versões e com que backend esta infra roda?"
# Fonte: PRD azure-warehouse (azurerm 4.x; state remoto com Entra ID); rule azure-warehouse-infra.

terraform {
  required_version = ">= 1.7.0" # mock_provider nos testes

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.81"
    }
  }

  # Configuração parcial: o destino do state vem de `-backend-config=backend.<env>.hcl` (fora do git).
  # Um state por módulo e por ambiente: nunca compartilhe a key com a base.
  backend "azurerm" {
    use_azuread_auth = true
  }
}

provider "azurerm" {
  features {
    resource_group {
      # destroy falha se sobrar recurso criado fora do Terraform
      prevent_deletion_if_contains_resources = true
    }
  }

  subscription_id     = var.subscription_id
  storage_use_azuread = true # data plane do storage por Entra ID (a chave compartilhada fica desligada)
}
