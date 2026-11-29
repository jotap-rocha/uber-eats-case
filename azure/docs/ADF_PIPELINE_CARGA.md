# Pipeline de carga do ADF (azure-warehouse, task 07)

Definição única em `azure/infra/warehouse/adf/pipeline_carga.json.tftpl`, renderizada pelo Terraform (`adf.tf`) e
simulada pelo teste `azure/tests/test_adf_pipeline_definition.py`. **Só o usuário dispara a carga** (portal ou CLI).
O gatilho diário é declarado e fica **desligado**.

## Fluxo

1. `VerificarLoteNovo` (antes de ligar o pool): lista a landing pela REST do Blob Storage (identidade gerenciada).
2. `SeHaLoteNovo`: só se há lote **e** o prefixo informado não é vazio:
   `LigarPool` -> `AguardarOnline` -> `ExecutarCarga` (`ctl.sp_run_batch @batch_id`) -> `DesligarPool` -> `AguardarPausado`.
3. A pausa roda em **qualquer desfecho** da carga (sucesso, falha ou pulada) e o estado `Paused` é confirmado.
4. Atividades `Fail*` explícitas fazem o pipeline terminar **FALHO** quando qualquer etapa falha. No ADF só as atividades
   folha decidem o resultado: sem elas, uma carga falha seguida de pausa bem-sucedida sairia "Succeeded".

## O que significa "lote novo" (e o que não significa)

"Lote novo" = **existe ao menos um blob na landing sob o prefixo informado** (`landing_prefix`). A verificação **não sabe**
se esse lote já foi carregado: isso é do `ctl` (idempotente) depois que o pool liga. Repetir o mesmo prefixo liga o pool de
novo e gasta hora cheia. Prefixo **vazio** é tratado como "sem lote" (listaria a landing inteira e ligaria o pool por
qualquer arquivo). O caminho real do Airbyte na landing é definido na prova local (task 09); o prefixo do gatilho diário
é um placeholder até lá. `maxresults=1` é só otimização.

## Custo e limites de tempo

- `Until Online` e `Until Paused`: timeout de 20 min, consulta a cada 30 s. Carga: teto de 2 h (~US$ 2,40 no DW100c).
- **Sem retry** em ligar, verificar e na carga (um retry automático da carga dobraria o custo; o usuário redispara e o
  `ctl` recupera o pendente). **Retry de 3x (60 s) na pausa** (é idempotente e um resume ainda em trânsito pode recusá-la) e
  de 2x nos GET de estado (só leitura).
- **Cancelamento manual e timeout do pipeline NÃO disparam a pausa.** Cobertura: `azure/docs/PAUSA_DE_EMERGENCIA.md`.
- Risco residual: se o resume falhar em um caminho ambíguo (o pool já começou a subir) e a pausa for recusada porque o pool
  está em transição, o pipeline termina FALHO (`FalhaPausa`) com o pool ligado: pause à mão.

## O que o teste estático NÃO prova (fica para a task 21, com a conta)

- Que o ADF aceita `Until` dentro de `IfCondition` (se recusar, o desenho passa a usar pipeline filho com `Execute Pipeline`).
- A resposta XML da listagem em `output.Response` e a autenticação MSI no Storage; o status `Cancelled`.
- O timeout do `Until` (o simulador assume que ele marca o `Until` como falho) e a pausa com o pool em `Resuming`.
- `azurerm_data_factory_linked_service_synapse` sem credencial e `SqlServerStoredProcedure` contra o pool dedicado.
- Que o provider não ativa o gatilho no `apply` (o `activated = false` tem teste e deve ser conferido no primeiro `plan`).

## Contrato para as próximas tasks

- `ctl.sp_run_batch @batch_id` (`azure/sql/013_ctl_run_batch.sql`, task 15): para cada arquivo pendente do lote faz
  `stg.sp_copy_file` + `stg.sp_load_file`, depois `dw.sp_reconcile_batch` (soma monetária x origem congelada),
  `dw.sp_load_ledger` (só lote completo), `dw.sp_build_model` (chave órfã falha) e `ctl.sp_mark_applied`. Lê
  `landing_base_url` de `ctl.config` (gravar no provisionamento). Antes dela, o orquestrador precisa registrar a soma da
  origem congelada (`ctl.sp_register_source_sum`, valor de `warehouse_tools.source_sum`) e os streams do lote
  (`ctl.sp_expect_table`); sem soma registrada para uma tabela monetária, a carga falha.
- Usuário do ADF no pool: `azure/sql/provisioning/adf_user.sql.template` (`GRANT EXECUTE ON SCHEMA::ctl`). Se o `COPY INTO`
  exigir `ADMINISTER DATABASE BULK OPERATIONS` do chamador, a solução provável é `WITH EXECUTE AS OWNER` nas procedures
  (e o teste do script do usuário, que hoje proíbe `CONTROL`/`ALTER`, deve ser revisto junto).
