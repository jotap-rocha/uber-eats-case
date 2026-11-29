# Pipeline do ADF no Terraform

**Status:** done, exceto ac6 (pendente com a conta; task 21) (2026-11-21)  
**Blocked by:** tasks/azure-warehouse/03-terraform-warehouse.md, tasks/azure-warehouse/04-schemas-sql-e-ctl.md

## What to build

Pipeline do ADF declarado no Terraform: verificação de lote novo antes de ligar o pool, `Web resume` com managed identity, `Until Online`, procedures, `Web pause` no caminho "ao concluir" e `Until Paused`; concorrência 1; gatilho diário declarado e desligado. Validação estática nesta task; execução real com a conta.

## Acceptance criteria

- [x] `ac1` Sem lote novo, nenhuma chamada de resume existe no caminho executado. — tested by: azure/tests/test_adf_pipeline_definition.py::test_no_new_batch_skips_resume
- [x] `ac2` A pausa roda no caminho "ao concluir" (sucesso, falha e skipped) e é seguida de `Until Paused`. — tested by: azure/tests/test_adf_pipeline_definition.py::test_pause_on_all_outcomes
- [x] `ac3` Concorrência 1 e gatilho diário declarado e **desligado**. — tested by: azure/tests/test_adf_pipeline_definition.py::test_concurrency_and_trigger_off
- [x] `ac4` As atividades usam managed identity; nenhum segredo na definição. — tested by: azure/tests/test_adf_pipeline_definition.py::test_no_secrets
- [x] `ac5` `terraform fmt -check`, `validate` e `terraform test` verdes. — tested by: azure/tests/test_terraform_modules.py (fmt, validate e suíte `terraform test` do módulo warehouse, incluindo azure/infra/warehouse/tests/adf.tftest.hcl)
- [ ] `ac6` Execuções reais (feliz, erro forçado, sem lote novo, falha do resume, timeout do `Until`, falha da pausa): **pendente com a conta**. — tested by: teste com a conta (task 21)

## Notes

O ADF não cobre cancelamento manual nem timeout do pipeline: isso é coberto pela US 71 (task 05). Só o usuário dispara a carga. Agentes: `iac-engineer`, `cloud-data-engineer`.

### Fechamento (2026-11-21)

- **Gate:** `ruff`, `mypy` e `pytest -q azure/tests` verdes (286 testes), incluindo `terraform fmt -check`, `validate` e `terraform test` do `warehouse` (18 execuções) e 60+ cenários do simulador de dependências do ADF. Mutações pegas: pausa só em sucesso (26 falhas), sem o `Fail` da carga (1), gatilho ligado, concorrência 2 e senha na connection string (3 falhas no `terraform test`). Evidence-gate: ac1 a ac5 com exit 0; **ac6 pendente com a conta** (task 21).
- **Desenho:** definição única em `azure/infra/warehouse/adf/pipeline_carga.json.tftpl`, renderizada pelo Terraform e simulada em Python. Documento do fluxo e dos limites: `azure/docs/ADF_PIPELINE_CARGA.md`. Resposta ao ponto aberto do PRD: o ADF é totalmente declarável no `azurerm` 4.81 (pipeline com `concurrency`, serviço vinculado ao Synapse e gatilho com `activated`).
- **Revisor:** aprovado com ressalvas, sem bloqueante. Tratadas: retry de 3x (60 s) na pausa e 2x nos GET de estado (carga e resume ficam sem retry de propósito: um retry da carga dobraria o custo); prefixo vazio nunca liga o pool; "lote novo" documentado (existe blob sob o prefixo; quem impede recarga é o `ctl`); contrato `ctl.sp_run_batch` registrado nas tasks 10, 11 e 15; cenário de falha da carga com falha da pausa.
- **A validar na task 21 (a análise estática não prova):** `Until` dentro de `IfCondition` aceito pelo ADF (senão, pipeline filho); resposta XML em `output.Response` e MSI no Storage; timeout do `Until` marcando-o como falho; pausa com o pool em `Resuming`; `azurerm_data_factory_linked_service_synapse` sem credencial e `SqlServerStoredProcedure` contra o pool dedicado; o provider não ativar o gatilho no `apply` (conferir no primeiro `plan`); `start_time` do gatilho não ficar no passado.
- **Não coberto pelo pipeline:** cancelamento manual e timeout do próprio pipeline não disparam a pausa (US 71, `azure/docs/PAUSA_DE_EMERGENCIA.md`).
- **Contrato para as próximas tasks:** `ctl.sp_run_batch @batch_id` ainda não existe; o usuário do ADF no pool (`azure/sql/provisioning/adf_user.sql.template`, `GRANT EXECUTE ON SCHEMA::ctl`) pode exigir `WITH EXECUTE AS OWNER` nas procedures se o `COPY INTO` pedir `ADMINISTER DATABASE BULK OPERATIONS` do chamador.
