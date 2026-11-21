# Prova local do Airbyte

**Status:** not started  
**Blocked by:** tasks/azure-warehouse/08-medicao-de-volume.md

## What to build

Rodar o Airbyte local (`abctl`) com destino local, Postgres por CDC e Oracle por `UPDATED_AT`, para descobrir se ele cai por memória (exit 137) e **definir o contrato real da `stg`**. Só estrutura e metadados `_ab_cdc_*` são guardados.

## Acceptance criteria

- [ ] `ac1` Checagem somente leitura do espaço livre do Docker feita antes da prova (US 32). — tested by: azure/tests/test_airbyte_proof.py::test_docker_space_check
- [ ] `ac2` O sync completo do histórico termina sem exit 137 (relatório de execução). — tested by: azure/tests/test_airbyte_proof.py::test_sync_completed
- [ ] `ac3` O relatório descreve o envelope `_airbyte_data`, o mapeamento `_ab_cdc_*` → `cdc_*` (`r` → `c`) e o `cdc_*` derivado de `UPDATED_AT` no Oracle, e declara a granularidade do SCD2 do Oracle (US 63). — tested by: azure/tests/test_airbyte_proof.py::test_contract_documented
- [ ] `ac4` O relatório e os logs não contêm linha crua de `customers`/`drivers` (scan de valores-sentinela). — tested by: azure/tests/test_airbyte_proof.py::test_no_raw_records
- [ ] `ac5` Duas syncs separadas, com alterações entre elas, são capturadas sem remover o slot. — tested by: azure/tests/test_airbyte_proof.py::test_two_syncs_one_slot
- [ ] `ac6` Se o Airbyte cair de novo depois de liberar memória, a decisão de trocar para o **dlt** está registrada. — tested by: no test — decisão; waiver humano

## Notes

Slot e publicação do Postgres: criar e remover só com o "ok" do usuário na hora. O slot permanece até depois da última sync da série (D22). Airbyte só em janela, com o simulador desligado. Nunca `docker compose down -v`.
