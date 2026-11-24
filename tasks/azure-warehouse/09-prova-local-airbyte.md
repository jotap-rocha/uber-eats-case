# Prova local do Airbyte

**Status:** done, exceto ac2 (pendente: ingestão de produção) e ac6 (decisão, waiver) (2026-11-21)  
**Blocked by:** tasks/azure-warehouse/08-medicao-de-volume.md

## What to build

Rodar o Airbyte local (`abctl`) com destino local, Postgres por CDC e Oracle por `UPDATED_AT`, para descobrir se ele cai por memória (exit 137) e **definir o contrato real da `stg`**. Só estrutura e metadados `_ab_cdc_*` são guardados.

## Acceptance criteria

- [x] `ac1` Checagem somente leitura do espaço livre do Docker feita antes da prova (US 32). — tested by: azure/tests/test_airbyte_proof.py::test_docker_space_check
- [ ] `ac2` (**pendente**: só amostras) O sync completo do histórico termina sem exit 137 (relatório de execução). — tested by: azure/tests/test_airbyte_proof.py::test_sync_completed
- [x] `ac3` O relatório descreve o envelope `_airbyte_data`, o mapeamento `_ab_cdc_*` → `cdc_*` (snapshot vira `u`, decisão de 2026-11-23) e o `cdc_*` derivado de `UPDATED_AT` no Oracle, e declara a granularidade do SCD2 do Oracle (US 63). — tested by: azure/tests/test_airbyte_proof.py::test_contract_documented
- [x] `ac4` O relatório e os logs não contêm linha crua de `customers`/`drivers` (scan de valores-sentinela). — tested by: azure/tests/test_airbyte_proof.py::test_no_raw_records
- [x] `ac5` Duas syncs separadas, com alterações entre elas, são capturadas sem remover o slot. — tested by: azure/tests/test_airbyte_proof.py::test_two_syncs_one_slot
- [ ] `ac6` Se o Airbyte cair de novo depois de liberar memória, a decisão de trocar para o **dlt** está registrada. — tested by: no test — decisão; waiver humano

### Fechamento (2026-11-21)

- **Feito:** rodada pequena de amostras com MinIO (S3, JSONL) como destino. Postgres por CDC (job 36: 3105 registros; job 39: 1 registro, mesmo slot) e Oracle por `UPDATED_AT` (5 + 1500). Pico do Airbyte 5,5 GiB, `OOMKilled=false`. Relatório em `azure/docs/PROVA_LOCAL_AIRBYTE.md`.
- **ac2 pendente (decisão do usuário):** o histórico completo é a ingestão de produção; o teste fica com `skip` e motivo escrito, e o critério fora do manifesto de evidências.
- **ac6:** não se aplica por ora (sem queda por memória depois de liberar RAM); registrado no relatório.
- **Achado:** o estado CDC salvo fica atrás do slot a cada sync; sem *heartbeat* um 3º sync falha. Correção (escrita no Postgres de produção) adiada pelo usuário.
- **Decisões:** `r`→`c` não é computável com o Airbyte, então a regra mudou (2026-11-23): linha não apagada vira `u`, apagada vira `d`; *heartbeat* aplicado (2026-11-23). Captura de DELETE no Oracle: **risco aceito** (ADR 017, 2026-11-23). Nenhuma decisão aberta.
- **Heartbeat no Postgres tratado como produção:** aprovado explicitamente pelo usuário em 2026-11-23 ("pode agitar essa parada do Heartbeat", depois de explicado), com escopo de um schema próprio (`ab_heartbeat`), uma tabela de uma linha e a inclusão dela na publicação; registrado na [ADR 019](../../docs/adr/019-heartbeat-do-airbyte-no-postgres.md).
- **Limites:** nada de ingestão em escala; o `revisor-codigo` ainda não passou nesta task; sem commit.

## Notes

Slot e publicação do Postgres: criar e remover só com o "ok" do usuário na hora. O slot permanece até depois da última sync da série (D22). Airbyte só em janela, com o simulador desligado. Nunca `docker compose down -v`.
