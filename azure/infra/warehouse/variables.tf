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
  description = "Prefixo dos nomes dos recursos; deve ser o mesmo da base (a base é lida pelo nome)."
  type        = string
  default     = "ubereats"

  validation {
    condition     = can(regex("^[a-z0-9]{3,10}$", var.project))
    error_message = "project: 3 a 10 caracteres, minúsculas e dígitos."
  }
}

variable "location" {
  description = "Região Azure; deve ser a da base. Plano B: eastus (D2)."
  type        = string
  default     = "eastus2"
}

variable "subscription_id" {
  description = "ID da assinatura. Nunca versionar o valor real: vai no .tfvars local ou em ARM_SUBSCRIPTION_ID."
  type        = string
}

variable "entra_admin_login" {
  description = "Login (UPN) do administrador Entra do workspace Synapse. A autenticação é só Entra: não há senha SQL."
  type        = string

  validation {
    condition     = length(trimspace(var.entra_admin_login)) > 0
    error_message = "informe o login Entra do administrador do Synapse."
  }
}

variable "entra_admin_object_id" {
  description = "Object ID do administrador Entra. Se nulo, usa a identidade que roda o Terraform."
  type        = string
  default     = null
}

variable "pool_sku" {
  description = "Tamanho do pool dedicado. Só DW100c: escalar custa mais e exige decisão e estimativa explícitas."
  type        = string
  default     = "DW100c"

  validation {
    condition     = contains(["DW100c"], var.pool_sku)
    error_message = "pool_sku: apenas DW100c (outro tamanho exige decisão de custo do usuário)."
  }
}

variable "dw_hourly_price_usd" {
  description = "Preço/hora do DW100c usado na estimativa de custo. RECONFIRMAR na página de preços da Azure (região e data) antes de todo apply: o pool cobra por hora ativa, e ligar por minutos paga a hora cheia."
  type        = number
  default     = 1.2

  validation {
    condition     = var.dw_hourly_price_usd > 0
    error_message = "dw_hourly_price_usd deve ser maior que zero."
  }
}

variable "allow_azure_services" {
  description = "Cria a regra de firewall 'permitir serviços do Azure', usada pelo ADF para alcançar o Synapse."
  type        = bool
  default     = true
}

variable "client_firewall_rules" {
  description = "IPs de cliente liberados no firewall do Synapse (nome => faixa). Vazio por padrão: a esteira abre uma regra temporária no job."
  type = map(object({
    start_ip = string
    end_ip   = string
  }))
  default = {}
}

variable "public_network_access_enabled" {
  description = "Acesso público ao workspace (protegido por firewall e Entra). Sem rede privada neste projeto: custo e escopo."
  type        = bool
  default     = true
}

variable "daily_trigger_start_time" {
  description = "Início do gatilho diário (UTC, AAAA-MM-DDThh:mm:ssZ). O gatilho é declarado e fica DESLIGADO: o valor só descreve o desenho de produção."
  type        = string
  default     = "2027-01-04T09:00:00Z"

  validation {
    condition     = can(regex("^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$", var.daily_trigger_start_time))
    error_message = "daily_trigger_start_time deve estar no formato AAAA-MM-DDThh:mm:ssZ."
  }
}
