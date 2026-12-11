# Prova do MinIO e do Airbyte (azure-lakehouse, Gate 1 — Task 03)

**Status:** concluída em 2026-12-06 (Gate 1 aprovado com revisão arquitetural na [ADR 024](../../docs/adr/024-ingestao-direta-no-databricks-via-airbyte.md)).  
**Roteiro:** [ROTEIRO_PROVA_MINIO_AIRBYTE.md](ROTEIRO_PROVA_MINIO_AIRBYTE.md).  
**Regra:** nenhum segredo (access key secreta, senha, token, client secret) e nenhum registro cru de pessoa entram neste relatório.

---

## 1. MinIO: bucket novo e chaves restritas (`ac1`)

- **Bucket novo:** `lakehouse-landing` (criado via `minio/mc` em `minio-ubereats`; o console web da `RELEASE.2025-09-07` não exibe IAM, mas a API de IAM permanece ativa via `mc`).
- **Usuário só escrita (Airbyte):** `lakehouse-airbyte-writer` (política `lakehouse-landing-write` restrita a `arn:aws:s3:::lakehouse-landing` e `lakehouse-landing/*`).
- **Usuário só leitura (Databricks):** `lakehouse-databricks-reader` (política `lakehouse-landing-read` restrita a `s3:ListBucket`/`s3:GetBucketLocation`/`s3:GetObject` no bucket `lakehouse-landing`).
- **Testes de isolamento:** ambos negados ao tentar listar `uber-eats`; `lakehouse-databricks-reader` negado ao tentar escrita (`mc pipe`) em `lakehouse-landing`.
- **Bucket `uber-eats`, contêiner `minio-ubereats` e volume `minio_data` intocados:** confirmado.

## 2. Postgres (`cities`, CDC) — envelope e formato real (`ac2`, `ac5`)

- **Ensaio S3/MinIO (Job 42, `src-pg-pedido__dst-minio-lakehouse`):** concluído em **222 s**, 5/5 registros em `lakehouse-landing/prova-lakehouse/cities/2026_12_06_1796521665981_0.jsonl.gz` (`JSONL` comprimido com `GZIP`, sem achatamento).
- **Ensaio Databricks `DEV` (Job 44, `src-pg-pedido__dst-databricks-lakehouse-tst`):** concluído em **282 s**, 5/5 registros gravados em `uber_eats_tst.airbyte_internal.airbyte_raw_raw__stream_cities` (`_airbyte_raw_id`, `_airbyte_extracted_at`, `_airbyte_loaded_at`, `_airbyte_data` como `STRING` JSON crua, `_airbyte_meta`, `_airbyte_generation_id`) e em `uber_eats_tst.airbyte_raw.cities`.
- **Envelope JSON em `_airbyte_data` / S3:** `_airbyte_raw_id`, `_airbyte_extracted_at`, `_airbyte_generation_id`, `_airbyte_meta`, `_airbyte_data` (no Databricks V2 soma-se `_airbyte_loaded_at` na tabela de `airbyte_internal`).
- **Campos `_ab_cdc_*` observados no snapshot:** `_ab_cdc_lsn` veio **preenchido como inteiro** (`16790856136`), `_ab_cdc_updated_at` em string ISO UTC com a hora do sync (`2026-12-06T...Z`), `_ab_cdc_deleted_at: null`.
- **Comportamento de `DELETE` (`ac5`):** o conector emite `_ab_cdc_deleted_at` preenchido em exclusões lógicas do WAL (`pgoutput`) e nulo em snapshot/insert/update (`snapshot vira u`). Na origem, a varredura da task 06 do Warehouse confirmou 0 `DELETE` no simulador/gerador; na Bronze/Silver, qualquer `d` em tabela de histórico derruba a execução (`expect_or_fail`) e nos demais conjuntos vai para `ctl.deletes_ignorados`.

## 3. MongoDB (`restaurant_profiles`) — CDC vs Full Refresh, BSON, array e oplog (`ac3`)

- **Achado crítico no modo CDC (Job 43, `source-mongodb-v2` 2.1.1):** com `syncMode=incremental` num MongoDB ocioso (`rs0`), o conector emitiu os 250 documentos em ~7 min mas permaneceu aberto por >10 h (`No checkpoints to flush`) aguardando eventos no change stream. Como `restaurant_profiles` é estático (RN-41), adotou-se **`Full Refresh | Append`** (Job 45 em `dst-databricks-lakehouse-tst`: concluído em **248 s**, 250/250 documentos em `uber_eats_tst.airbyte_internal.airbyte_raw_raw__stream_restaurant_profiles`).
- **Estrutura e campos:** com `schema_enforced: false`, o documento vem em `data` (`_id`, `service_windows`, `menu_items`, `created_at`, `updated_at`), acompanhado de `_id` no topo e, quando em CDC, `_ab_cdc_cursor` (inteiro 64-bit), `_ab_cdc_updated_at` (ISO UTC) e `_ab_cdc_deleted_at`.
- **Parsing da data BSON (`created_at`, `updated_at`):** serializada como string ISO-8601 UTC (`YYYY-MM-DDTHH:MM:SS.sssZ`).
- **Atualização de array (`service_windows`):** preservado como array JSON de objetos (`[{"start_time": "HH:MM", "end_time": "HH:MM"}]`); atualizações regravam o documento completo.
- **Retenção do oplog (`rs0`):** `configuredLogSizeMB = 1024`, `usedMB = 93.99`, janela observada de **~610,5 h (~25,4 dias)**.
- **Retomada após interrupção:** com `Full Refresh | Append` (coleção estática de 250 docs, ~21 KiB comprimidos), qualquer interrupção reexecuta a carga completa em ~4 min e a Silver deduplica por `restaurant_id` + `window_number`.

## 4. Databricks Free Edition (`DEV`) e Decisão de Reserva (`ac4`, `ac6` — ADR 024)

- **Resultado da tentativa de External Location (`s3://lakehouse-landing/...`):** no Unity Catalog do Free Edition (AWS), `Storage Credential` para `s3://` exige **AWS IAM Role ARN** (sem suporte a Access Key/Secret Key nem endpoint S3 customizado do MinIO local), e Cloudflare R2 / AWS S3 exigiriam abertura de conta externa com cartão de crédito.
- **Decisão adotada ([ADR 024](../../docs/adr/024-ingestao-direta-no-databricks-via-airbyte.md)):** ingestão direta pelo conector **`airbyte/destination-databricks:3.3.7`** autenticado por **Service Principal OAuth M2M** (`airbyte` / `a495a321-...`) sobre `https://dbc-029603a1-3b9b.cloud.databricks.com` (`http_path` do SQL Warehouse 2X-Small), gravando na tabela bruta `airbyte_internal` (catálogo de prova `uber_eats_tst`; catálogo do pipeline `uber_eats`). A raiz pública do Avast Web Shield foi importada no `cacerts` da imagem local do conector no `kind`.
- **Superfície exposta:** **nenhuma** (conexão HTTPS `:443` apenas de saída do Airbyte para o Databricks; nenhuma porta do MinIO nem da máquina local foi aberta para a internet).

---

## Bloco estruturado conferido por `test_minio_proof_report.py`

<!-- prova-minio-airbyte:inicio -->
```json
{
  "executado_em": "2026-12-06",
  "minio": {
    "status": "concluido",
    "bucket": "lakehouse-landing",
    "write_only_user": "lakehouse-airbyte-writer",
    "read_only_user": "lakehouse-databricks-reader",
    "policy_scoped_to_bucket": true,
    "legacy_bucket_untouched": true,
    "container_and_volume_untouched": true
  },
  "postgres_cities": {
    "status": "concluido",
    "stream": "cities",
    "destination_path": "uber_eats_tst.airbyte_internal.airbyte_raw_raw__stream_cities (e prova S3 em lakehouse-landing/prova-lakehouse/cities/)",
    "envelope_keys": [
      "_airbyte_raw_id",
      "_airbyte_extracted_at",
      "_airbyte_loaded_at",
      "_airbyte_generation_id",
      "_airbyte_meta",
      "_airbyte_data"
    ],
    "ab_cdc_fields": [
      "_ab_cdc_lsn",
      "_ab_cdc_updated_at",
      "_ab_cdc_deleted_at"
    ],
    "snapshot_behavior": "No snapshot inicial _ab_cdc_lsn vem preenchido como inteiro (16790856136), _ab_cdc_updated_at traz o instante UTC do sync e _ab_cdc_deleted_at vem nulo (mapeado para cdc_operation='u').",
    "real_format": "No S3/MinIO: JSONL comprimido com GZIP (.jsonl.gz) sem achatamento; no destination-databricks 3.3.7: tabela Delta em airbyte_internal com _airbyte_data em STRING JSON crua (5 linhas confirmadas)."
  },
  "mongodb_restaurant_profiles": {
    "status": "concluido",
    "stream": "restaurant_profiles",
    "cdc_fields": [
      "_ab_cdc_cursor",
      "_ab_cdc_updated_at",
      "_ab_cdc_deleted_at"
    ],
    "bson_date_parsing": "Datas BSON (created_at, updated_at) serializadas como string ISO-8601 UTC (YYYY-MM-DDTHH:MM:SS.sssZ) dentro do objeto data.",
    "array_update": "service_windows preservado como array JSON de objetos {start_time, end_time}; atualizações reenviam o documento completo.",
    "oplog_retention": "Replica set rs0 com 1024 MB configurados (93,99 MB em uso) e ~610,5 horas (~25,4 dias) de janela real.",
    "resume_after_interruption": "Em modo CDC incremental o source-mongodb-v2 trava aguardando eventos quando o banco está ocioso (Job 43); adotado Full Refresh | Append (Job 45 concluído em 248 s com 250/250 documentos), com retomada por reexecução integral deduplicada na Silver."
  },
  "databricks_dev": {
    "status": "concluido",
    "reachable_endpoint": "https://dbc-029603a1-3b9b.cloud.databricks.com (HTTPS de saída via airbyte/destination-databricks:3.3.7; catálogo uber_eats_tst)",
    "credential_type": "Databricks Service Principal OAuth M2M (principal airbyte)",
    "read_files_ok": true,
    "exposure_closed": true
  },
  "delete_and_snapshot": {
    "status": "concluido",
    "delete_behavior": "Exclusão via pgoutput preenche _ab_cdc_deleted_at (cdc_operation='d'); simulador não executa DELETE (task 06 Warehouse); d em histórico derruba (expect_or_fail) e em cadastros vai para ctl.deletes_ignorados.",
    "snapshot_duration_seconds": 282
  },
  "fallback_adr_023": {
    "status": "concluido",
    "decision": "External Location s3:// no Free Edition exige AWS IAM Role ARN e R2/S3 exigiriam cartão externo; decidida ingestão direta via airbyte/destination-databricks em airbyte_internal registrada na ADR 024."
  }
}
```
<!-- prova-minio-airbyte:fim -->
