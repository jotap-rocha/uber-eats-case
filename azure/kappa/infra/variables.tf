variable "confluent_cloud_api_key" {
  description = "Cloud API Key da conta trial criada diretamente em confluent.io (nunca Azure Marketplace)."
  type        = string
  sensitive   = true
}

variable "confluent_cloud_api_secret" {
  description = "Cloud API Secret da conta trial Confluent Cloud."
  type        = string
  sensitive   = true
}

variable "environment_name" {
  description = "Nome do Environment na Confluent Cloud."
  type        = string
  default     = "ubereats-kappa-azure-dsv"
}

variable "azure_region" {
  description = "Região Azure com Confluent Cloud for Apache Flink GA (brazilsouth ou eastus)."
  type        = string
  default     = "brazilsouth"

  validation {
    condition     = contains(["brazilsouth", "eastus"], var.azure_region)
    error_message = "Use brazilsouth ou eastus (regiões Azure validadas com Flink GA na ADR 025)."
  }
}

variable "flink_max_cfu" {
  description = "Teto conservador de CFUs do Flink Compute Pool (trava FinOps ADR 025)."
  type        = number
  default     = 5

  validation {
    condition     = var.flink_max_cfu >= 5 && var.flink_max_cfu <= 10
    error_message = "flink_max_cfu deve ficar entre 5 e 10 (trava de custo da ADR 025)."
  }
}

variable "enable_replay_v2_topic" {
  description = "Habilita a criação do tópico curated.kappa_alertas_v2 para a prova de replay A10."
  type        = bool
  default     = true
}
