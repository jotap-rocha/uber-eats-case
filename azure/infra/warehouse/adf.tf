# Pergunta que responde: "como o ADF liga o pool, carrega, pausa sempre e nunca fica ligado por esquecimento?"
# Pipeline (definição em adf/pipeline_carga.json.tftpl, a MESMA que o teste Python simula), serviço vinculado ao
# Synapse por identidade gerenciada e gatilho diário DECLARADO E DESLIGADO (mostra o desenho de produção; a carga
# roda de 1 a 3 vezes, disparada só pelo usuário).
#
# O pipeline: verifica a landing (sem ligar o pool) -> se há lote: resume -> espera Online -> procedure de carga ->
# pausa em qualquer desfecho (sucesso, falha ou skipped) -> espera Paused. Atividades Fail explícitas fazem o
# pipeline terminar FALHO quando qualquer etapa falha (no ADF só as folhas decidem o resultado). Cancelamento
# manual e timeout do pipeline NÃO disparam a pausa: cobertos por azure/docs/PAUSA_DE_EMERGENCIA.md.
#
# Contrato que as próximas tasks cumprem: a procedure `ctl.sp_run_batch @batch_id` (tasks 10, 11 e 15) e o usuário
# do ADF no pool (azure/sql/provisioning/adf_user.sql.template). Só o usuário dispara a carga.

locals {
  load_procedure = "ctl.sp_run_batch"
}

# Identidade gerenciada: a connection string não leva usuário nem senha.
resource "azurerm_data_factory_linked_service_synapse" "pool" {
  name              = "ls_synapse_pool"
  data_factory_id   = azurerm_data_factory.orchestrator.id
  connection_string = "Integrated Security=False;Encrypt=True;Connection Timeout=30;Data Source=${azurerm_synapse_workspace.warehouse.name}.sql.azuresynapse.net;Initial Catalog=${azurerm_synapse_sql_pool.warehouse.name}"
}

resource "azurerm_data_factory_pipeline" "load" {
  name            = "pl_carga_warehouse"
  data_factory_id = azurerm_data_factory.orchestrator.id
  description     = "Carga do Warehouse: verifica a landing, liga o pool, carrega e pausa sempre."

  # Concorrência 1: a execução seguinte espera (o ctl não impõe unicidade no Synapse).
  concurrency = 1

  parameters = {
    batch_id       = ""
    landing_prefix = ""
  }

  activities_json = templatefile("${path.module}/adf/pipeline_carga.json.tftpl", {
    storage_account = local.storage_name
    subscription_id = var.subscription_id
    resource_group  = local.rg_name
    workspace       = azurerm_synapse_workspace.warehouse.name
    pool            = azurerm_synapse_sql_pool.warehouse.name
    linked_service  = azurerm_data_factory_linked_service_synapse.pool.name
    load_procedure  = local.load_procedure
  })
}

# Gatilho diário (D-1 até 08:00 é objetivo de desenho, NÃO entregue neste projeto): declarado e DESLIGADO.
resource "azurerm_data_factory_trigger_schedule" "daily" {
  name            = "trg_diario_d1"
  data_factory_id = azurerm_data_factory.orchestrator.id
  pipeline_name   = azurerm_data_factory_pipeline.load.name
  description     = "Desenho de produção: carga diária. Desligado: o usuário dispara a carga."

  frequency  = "Day"
  interval   = 1
  start_time = var.daily_trigger_start_time
  time_zone  = "E. South America Standard Time"

  schedule {
    hours   = [6]
    minutes = [0]
  }

  pipeline_parameters = {
    batch_id = "@formatDateTime(trigger().scheduledTime, 'yyyyMMdd')"
    # PLACEHOLDER: o padrão real de caminho do Airbyte na landing é definido na prova local (task 09).
    # Prefixo vazio NUNCA liga o pool (o pipeline o trata como "sem lote").
    landing_prefix = "@formatDateTime(trigger().scheduledTime, 'yyyy_MM_dd')"
  }

  # DESLIGADO por decisão do projeto: nenhuma carga agendada, nenhuma hora de pool por esquecimento.
  activated = false
}

# O ADF lista a landing (verificação de lote novo) pela identidade, só leitura e só no container.
resource "azurerm_role_assignment" "adf_lists_landing" {
  scope                            = local.landing_scope
  role_definition_name             = "Storage Blob Data Reader"
  principal_id                     = azurerm_data_factory.orchestrator.identity[0].principal_id
  skip_service_principal_aad_check = true
}
