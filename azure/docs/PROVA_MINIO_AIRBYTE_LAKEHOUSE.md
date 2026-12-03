# Prova do MinIO e do Airbyte (azure-lakehouse, Gate 1 — Task 03)

**Status:** pendente de execução manual pelo usuário (modelo criado em 2026-12-02).  
**Roteiro:** [ROTEIRO_PROVA_MINIO_AIRBYTE.md](ROTEIRO_PROVA_MINIO_AIRBYTE.md).  
**Regra:** nenhum segredo (access key secreta, senha, token) e nenhum registro cru de pessoa entram neste relatório.

---

## 1. MinIO: bucket novo e chaves restritas (`ac1`)

- **Bucket novo:** _pendente_ (esperado: `lakehouse-landing`)
- **Usuário só escrita (Airbyte):** _pendente_
- **Usuário só leitura (Databricks):** _pendente_
- **Política restrita ao bucket:** _pendente_
- **Bucket `uber-eats`, contêiner `minio-ubereats` e volume `minio_data` intocados:** _pendente_

## 2. Postgres (`cities`, CDC) → JSONL no MinIO (`ac2`, `ac5`)

- **Caminho no bucket:** _pendente_
- **Formato real (compressão, achatamento):** _pendente_
- **Envelope JSONL:** _pendente_ (não assumir o do Warehouse sem conferir)
- **Campos `_ab_cdc_*` observados:** _pendente_
- **Snapshot inicial (comportamento de LSN e tempo em segundos):** _pendente_
- **Comportamento de `DELETE`:** _pendente_

## 3. MongoDB (`restaurant_profiles`) → JSONL no MinIO (`ac3`)

- **Campos de CDC / cursor:** _pendente_
- **Parsing da data BSON (`created_at`, `updated_at`):** _pendente_
- **Atualização de array (`service_windows`):** _pendente_
- **Retenção do oplog:** _pendente_
- **Retomada após interrupção:** _pendente_

## 4. Databricks Free Edition (`DEV`): External Location e `read_files` (`ac4`)

- **Endereço alcançável do MinIO usado:** _pendente_
- **Tipo de credencial / External Location aceito:** _pendente_
- **Resultado de `read_files`:** _pendente_
- **Exposição do MinIO fechada ao fim da sessão:** _pendente_

## 5. Contingência / Reserva (ADR 023) (`ac6`)

- **Reserva acionada (R2 / S3)?** _pendente_ (se tudo passar no MinIO, registrar `"nao_aplicavel"`).

---

## Bloco estruturado conferido por `test_minio_proof_report.py`

Os testes `ac1`, `ac2`, `ac3` e `ac5` permanecem em vermelho até que os campos abaixo sejam preenchidos com as medições reais (`"status": "concluido"`). O teste `ac7` valida a ausência de segredos desde já.

<!-- prova-minio-airbyte:inicio -->
```json
{
  "executado_em": null,
  "minio": {
    "status": "pendente",
    "bucket": "lakehouse-landing",
    "write_only_user": "",
    "read_only_user": "",
    "policy_scoped_to_bucket": false,
    "legacy_bucket_untouched": true,
    "container_and_volume_untouched": true
  },
  "postgres_cities": {
    "status": "pendente",
    "stream": "cities",
    "destination_path": "",
    "envelope_keys": [],
    "ab_cdc_fields": [],
    "snapshot_behavior": "",
    "real_format": ""
  },
  "mongodb_restaurant_profiles": {
    "status": "pendente",
    "stream": "restaurant_profiles",
    "cdc_fields": [],
    "bson_date_parsing": "",
    "array_update": "",
    "oplog_retention": "",
    "resume_after_interruption": ""
  },
  "databricks_dev": {
    "status": "pendente",
    "reachable_endpoint": "",
    "credential_type": "",
    "read_files_ok": false,
    "exposure_closed": false
  },
  "delete_and_snapshot": {
    "status": "pendente",
    "delete_behavior": "",
    "snapshot_duration_seconds": 0
  },
  "fallback_adr_023": {
    "status": "pendente",
    "decision": ""
  }
}
```
<!-- prova-minio-airbyte:fim -->
