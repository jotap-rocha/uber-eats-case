# Pergunta que responde: "o que muda entre dsv e prd?" Só estas variáveis (um .tfvars por ambiente).

variable "env" {
  description = "Ambiente: dsv (desenvolvimento) ou prd (produção). Os nomes derivam dele por sufixo."
  type        = string

  validation {
    condition     = contains(["dsv", "prd"], var.env)
    error_message = "env deve ser dsv ou prd."
  }
}

variable "project" {
  description = "Prefixo dos nomes dos recursos (minúsculas, sem hífen: entra no nome da storage account)."
  type        = string
  default     = "ubereats"

  validation {
    condition     = can(regex("^[a-z0-9]{3,10}$", var.project))
    error_message = "project: 3 a 10 caracteres, minúsculas e dígitos."
  }
}

variable "location" {
  description = "Região Azure. Plano B: eastus (D2)."
  type        = string
  default     = "eastus2"
}

variable "subscription_id" {
  description = "ID da assinatura. Nunca versionar o valor real: vai no .tfvars local ou em ARM_SUBSCRIPTION_ID."
  type        = string
}

variable "alert_emails" {
  description = "E-mails que recebem os alertas de budget (placeholders no exemplo; valor real só no .tfvars local)."
  type        = list(string)

  validation {
    condition     = length(var.alert_emails) > 0
    error_message = "informe ao menos um e-mail de alerta."
  }

  validation {
    condition     = alltrue([for e in var.alert_emails : can(regex("^[^@[:space:]]+@[^@[:space:]]+\\.[^@[:space:]]+$", e))])
    error_message = "alert_emails: cada item deve ser um e-mail válido."
  }
}

variable "warehouse_budget_usd" {
  description = "Teto de planejamento do Warehouse, na moeda de cobrança da conta (US$ no plano). A reserva de 25% do crédito fica intocada."
  type        = number
  default     = 20

  validation {
    condition     = var.warehouse_budget_usd > 0
    error_message = "warehouse_budget_usd deve ser maior que zero (budget zero dispara alerta na hora)."
  }
}

variable "credit_amount_usd" {
  description = "Crédito da free account, lido no cadastro (confirme a moeda de cobrança). Só é exigido com create_credit_budget = true."
  type        = number
  default     = null

  validation {
    condition     = var.credit_amount_usd == null || var.credit_amount_usd > 0
    error_message = "credit_amount_usd deve ser maior que zero."
  }
}

variable "create_credit_budget" {
  description = "Cria também o budget do crédito inteiro, em nível de assinatura. Padrão false: a assinatura é compartilhada com Lakehouse e Kappa, então ligue em um único lugar para não duplicar alertas."
  type        = bool
  default     = false
}

variable "budget_start_date" {
  description = "Início do budget: primeiro dia do mês, no formato 2026-12-01T00:00:00Z. Atenção: o ciclo é mensal (calendário), e o crédito da free account é de 30 dias a partir do cadastro; trate os percentuais como alerta aproximado."
  type        = string

  validation {
    condition     = can(regex("^[0-9]{4}-[0-9]{2}-01T00:00:00Z$", var.budget_start_date))
    error_message = "budget_start_date deve ser o primeiro dia do mês (AAAA-MM-01T00:00:00Z)."
  }
}

variable "allow_shared_key" {
  description = "Permite chave compartilhada na storage account. Padrão false: o SAS do Airbyte é gerado por delegação de usuário (vale no máximo 7 dias; quem gera precisa de role de dados)."
  type        = bool
  default     = false
}
