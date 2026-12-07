# Mapeamento Azure e inventário

**Status:** done (2026-12-06)  
**Blocked by:** tasks/azure-lakehouse/03-prova-do-minio-e-airbyte.md

## What to build

Documentar o mapeamento do desenho Azure para a stack executada (tabela da ADR 023, com o endereço e o tipo de credencial que a prova registrou) e o inventário do que é do Lakehouse e do que é produção local que **nunca** se apaga. O portfólio passa a dizer com clareza o que é equivalente e o que não é exercitado.

## Acceptance criteria

- [x] `ac1` O documento cobre todas as linhas da tabela de mapeamento da ADR 023. — tested by: azure/lakehouse/tests/test_mapping_doc.py::test_mapping_covers_adr023_rows
- [x] `ac2` O inventário separa o que é do Lakehouse (bucket de landing, chaves, catálogo e schemas, pipeline, Job) do que é compartilhado ou de produção local (contêiner, volume, bucket `uber-eats`), com a regra "nunca apagar sem confirmação". — tested by: azure/lakehouse/tests/test_mapping_doc.py::test_inventory_separates_owned_from_shared
- [x] `ac3` O documento diz o que **não** é exercitado: identidade gerenciada, Terraform do workspace, cota de vCPU e budget do Azure. — tested by: azure/lakehouse/tests/test_mapping_doc.py::test_documents_what_is_not_exercised

## Notes

Documento em `azure/docs/`. Não alterar arquivos do azure-warehouse.
