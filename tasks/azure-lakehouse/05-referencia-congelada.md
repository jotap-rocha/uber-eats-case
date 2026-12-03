# Referência congelada

**Status:** done (2026-12-03)  
**Blocked by:** tasks/azure-lakehouse/01-infra-de-teste-lakehouse.md

## What to build

Exportar, **somente leitura**, a referência que o Job usa para conferir G1 a G3: consultas no Postgres e leitura do MongoDB numa **única transação `REPEATABLE READ, READ ONLY`**, na mesma `cutoff_ts`, sem atendimentos em andamento. Saída: arquivos pequenos de agregados e chaves de atendimento, **sem `customer_id`**, com manifesto (cutoff, hash das consultas e dos arquivos, versão do código) e um relatório de contagens.

## Acceptance criteria

- [x] `ac1` Toda a geração usa uma única transação `REPEATABLE READ, READ ONLY` (Postgres e leitura do MongoDB). — tested by: azure/lakehouse/tests/test_reference_export.py::test_single_readonly_repeatable_read_transaction
- [x] `ac2` A saída não contém `customer_id` nem registro cru; só agregados e chaves. — tested by: azure/lakehouse/tests/test_reference_export.py::test_output_has_no_customer_id_or_raw_rows
- [x] `ac3` O corte vale sobre o **instante terminal do atendimento** (e `deliveries.finished_at` para entrega falhada) e exclui atendimentos em andamento, em fixture sintética num Postgres descartável (`--rm`, sem volume; **nunca** o `postgres-ubereats`). — tested by: azure/lakehouse/tests/test_reference_queries.py::test_cutoff_on_business_timestamp_excludes_in_progress
- [x] `ac4` O manifesto guarda `cutoff_ts`, hash das consultas, hash dos arquivos e versão do código. — tested by: azure/lakehouse/tests/test_reference_export.py::test_manifest_has_cutoff_hashes_and_version
- [x] `ac5` Relatório real de contagens por `cutoff_ts` gerado no Postgres local, **somente leitura e com o simulador desligado**. — tested by: no test — execução real sobre banco de produção local, só agregados + waiver humano (`waiver: { human: true, reason: "execução no Databricks Free Edition; sem teste local" }`)
- [x] `ac6` A pendência "o simulador executa `DELETE`?" é resolvida a partir do resultado já registrado na task 06 do azure-warehouse (leitura) e anotada no relatório. — tested by: no test — leitura de documento existente + waiver humano (`waiver: { human: true, reason: "execução no Databricks Free Edition; sem teste local" }`)

## Notes

Bancos locais são produção: só `SELECT`, transação somente leitura, sem religar gerador nem simulador. Não imprimir registro cru de pessoas. As consultas ficam em `azure/matrix/lakehouse_reference.sql`; o exportador em Python puro. O script independente do G2 (`scipy`) é da task 16.
