# Procedimento de Recuperação — Lakehouse de Pedidos Perdidos (`azure-lakehouse`)

Este documento cobre os **seis cenários obrigatórios de recuperação operacional** previstos no PRD para o Lakehouse no catálogo `uber_eats` (`bronze`, `silver`, `gold`, `ctl`), com ingestão via Airbyte (`destination-databricks` / ADR 024) e processamento em Lakeflow Declarative Pipelines (`lakehouse_run_dsv`).

> **Regra de ouro:** nenhum banco local (`postgres-ubereats`, `mongo-ubereats`, `oracle-ubereats`, `minio-ubereats`) sofre `DROP`/`TRUNCATE`/purge. Quem dispara sincronizações no Airbyte e execuções do Job `lakehouse_run_dsv` é sempre o operador humano.

---

## 1. Reprocessamento de tabela isolada

**Sintoma:** apenas uma tabela (ex.: `bronze.bronze_deliveries` ou `silver.silver_deliveries`) precisa ser reprocessada sem derrubar o catálogo inteiro.

1. Identificar a tabela afetada no grafo do pipeline `lakehouse_perdidos_dsv`.
2. Na UI do Databricks Workflows → Pipelines → `lakehouse_perdidos_dsv`, selecionar a opção **Refresh selection** marcando somente a tabela (e suas dependentes diretas na Silver/Gold).
3. Executar a tarefa `conferencias` do Job `lakehouse_run_dsv` e verificar `passou = true` em `uber_eats.ctl.conferencias`.

---

## 2. Registro JSON / JSONL malformado (`_rescued_data` não vazio)

**Sintoma:** o pipeline falha imediatamente na Bronze devido à expectativa bloqueante `EXPECT (_rescued_data IS NULL) ON VIOLATION FAIL UPDATE`.

1. Consultar `uber_eats.airbyte_internal.landing_raw__stream_<tabela>` filtrando os registros mais recentes (`_airbyte_extracted_at`) para inspecionar o payload malformado sem imprimir dados pessoais.
2. Corrigir o esquema de leitura ou o conector de origem no Airbyte (se houve truncamento/corrupção na geração do payload).
3. Re-sincronizar somente o stream afetado no Airbyte (`Sync now`) e reexecutar o pipeline com **Refresh selection** na tabela Bronze afetada.

---

## 3. MinIO ou Airbyte indisponível durante a janela de carga

**Sintoma:** falha de conexão com o destino ou serviço local parado antes de concluir o sync.

1. Verificar saúde dos contêineres locais (`docker ps`: `postgres-ubereats`, `mongo-ubereats`, `minio-ubereats`, `airbyte-abctl-control-plane`).
2. Subir o serviço parado (sem `-v` e sem limpar volumes) e confirmar conectividade do Airbyte (`Check connection`).
3. Disparar `Sync now` novamente: para Postgres (CDC), o Airbyte retoma do último LSN confirmado no slot de replicação sem perda nem duplicação; para MongoDB (`Full Refresh | Append`), o próximo sync substitui o estado atual na Silver via `AUTO CDC INTO` (SCD1).
4. Só disparar `lakehouse_run_dsv` após ambos os syncs do Airbyte concluírem com status `succeeded`.

---

## 4. Mudança de schema na fonte

**Sintoma:** nova coluna adicionada na fonte, alteração de tipo ou renomeação que dispara `_rescued_data` na Bronze ou falha na conferência `C1` (contrato ODCS `silver.odcs.yaml`).

1. **Não** usar `schemaEvolution` silencioso na Silver. Atualizar primeiro o contrato `azure/lakehouse/contracts/silver.odcs.yaml` e a ADR/modelagem correspondente (se a mudança for de negócio).
2. Atualizar o schema explícito no SQL da Bronze (`pipeline/bronze/bronze_<tabela>.sql`) e, se a coluna subir para a Silver, atualizar `pipeline/silver/silver_<tabela>.sql` e os testes (`test_bronze_schema.py`, `test_silver_sql.py`, `test_silver_contract.py`).
3. Validar localmente (`pytest`, `ruff`, `databricks bundle validate -t dsv`), fazer deploy do bundle e rodar **Full refresh** na tabela afetada + conferência `C1`.

---

## 5. Reexecução após mudança de código (idempotência / A9)

**Sintoma:** regra de transformação na Silver ou Gold foi ajustada (ex.: correção em cascata RN-34 ou janela de funcionamento) e é necessário materializar o novo resultado de ponta a ponta.

1. Validar localmente os testes unitários (`pytest azure/lakehouse/tests`) e o bundle (`databricks bundle validate -t dsv`).
2. Aplicar `databricks bundle deploy -t dsv`.
3. Disparar `lakehouse_run_dsv` com **Full refresh** no pipeline (sem novos dados na landing) e comparar o hash canônico (A9) das tabelas Gold em duas execuções consecutivas: ambas devem produzir o mesmo hash canônico.

---

## 6. Falha nas conferências (`ctl.conferencias` com `passou = false`)

**Sintoma:** o pipeline concluiu, mas uma ou mais verificações A1–A9, C1 ou casos de mesa falharam na tarefa `conferencias`.

1. Consultar `SELECT etapa, check_nome, esperado, obtido, detalhe FROM uber_eats.ctl.conferencias WHERE passou = false ORDER BY executado_em DESC` (apenas contagens/agregados, sem dados crus de pessoas).
2. Classificar a origem:
   - **Divergência de corte (`cutoff_ts`):** confirmar que `var.cutoff_ts` no bundle bate com `manifest.json` da referência congelada (`2026-11-12 23:59:59`).
   - **Divergência de regra (A1–A8):** reproduzir nos casos de mesa (`azure/lakehouse/cases/casos_de_mesa.yaml`), corrigir o SQL/UDF correspondente, validar localmente e reexecutar o cenário 5.
   - **Divergência de contrato (C1):** alinhar schema/comentários/qualidade entre a Silver real e `silver.odcs.yaml`.
3. **Nunca** liberar consumo ou promover alteração enquanto houver qualquer `passou = false` na última execução de `ctl.conferencias`.
