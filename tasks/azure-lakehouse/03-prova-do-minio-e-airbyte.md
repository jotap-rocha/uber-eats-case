# Prova do MinIO e do Airbyte (gate 1)

**Status:** in progress (ac1-ac6 aguardam execução manual; ac7 ok em 2026-12-03)  
**Blocked by:** tasks/azure-lakehouse/01-infra-de-teste-lakehouse.md

## What to build

Provar, antes de qualquer código, que o Airbyte local grava JSONL num **bucket novo do MinIO** e que o Databricks `DEV` lê esse arquivo por *external location*. Cobre o Postgres (`cities`, com CDC) e o MongoDB (`restaurant_profiles`). Quem liga o Airbyte, abre o acesso ao MinIO e cria a external location é o usuário; o agente escreve o procedimento e o relatório. Se falhar, as reservas são Cloudflare R2 e depois S3 (ADR 023).

## Acceptance criteria

- [ ] `ac1` Bucket novo no MinIO, com chave **só de escrita** (Airbyte) e outra **só de leitura** (Databricks), política restrita ao bucket; o bucket `uber-eats`, o contêiner e o volume ficam intocados. O relatório registra isso **sem segredo**. — tested by: azure/lakehouse/tests/test_minio_proof_report.py::test_report_records_bucket_and_keys_without_secrets
- [ ] `ac2` JSONL de `cities` (CDC) conferido: envelope, campos `_ab_cdc_*`, snapshot e formato real documentados no relatório. — tested by: azure/lakehouse/tests/test_minio_proof_report.py::test_report_documents_jsonl_envelope
- [ ] `ac3` Stream do MongoDB conferido: campos de CDC, parsing da data BSON, atualização de array, retenção do oplog e retomada após interrupção. — tested by: azure/lakehouse/tests/test_minio_proof_report.py::test_report_documents_mongodb_findings
- [ ] `ac4` O Databricks `DEV` lê o arquivo (`read_files`) pela external location; o relatório registra o **endereço** usado e o **tipo de credencial** aceito. — tested by: no test — execução no Free Edition feita pelo usuário + waiver humano (`waiver: { human: true, reason: "execução no Databricks Free Edition; sem teste local" }`)
- [ ] `ac5` O relatório registra o comportamento de `DELETE` no Airbyte e o tempo do snapshot. — tested by: azure/lakehouse/tests/test_minio_proof_report.py::test_report_documents_delete_and_snapshot
- [ ] `ac6` Se algum passo falhar, a reserva (R2, depois S3) é decidida e registrada no relatório e na ADR 023. — tested by: no test — decisão registrada + waiver humano (`waiver: { human: true, reason: "execução no Databricks Free Edition; sem teste local" }`)
- [x] `ac7` Nenhum segredo no git (varredura do relatório e das configurações). — tested by: azure/lakehouse/tests/test_minio_proof_report.py::test_no_secrets_in_report_and_config

## Notes

**Gate 1.** Quem dispara o Airbyte e abre o acesso ao MinIO é o usuário; o agente nunca liga o gerador nem o simulador. Reaproveitar o padrão da [prova do Warehouse](../../azure/docs/PROVA_LOCAL_AIRBYTE.md) e o [roteiro do MongoDB](../../azure/docs/airbyte-mongodb-adls-config.md). O formato do destino S3 pode ser diferente do usado no Warehouse: não assumir o envelope.
