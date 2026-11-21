# Prova local do Airbyte (azure-warehouse)

**Status:** esqueleto. A seção "Decisão sobre o full refresh periódico" vem da task 06; a prova em si (sync completo,
slot, contrato da `stg`) é a task 09 e preenche as demais seções.

## Decisão sobre o full refresh periódico das tabelas pequenas (task 06, US 33)

**Pergunta:** o simulador ou o gerador apagam linhas de `cities`, `customers` ou `drivers`? Se sim, o Airbyte
precisaria de *full refresh* periódico dessas três tabelas, porque o CDC/cursor não garante enxergar a exclusão.

**Verificado em 2026-11-21, só por leitura de código (nada foi executado):**

- `shared/gen/simulator/**/*.py`: nenhum `DELETE`, `TRUNCATE`, `DROP TABLE` nem `.delete(`. O simulador só **lê**
  `customers` e `drivers` (filtrando `status = 'active'`) e só **escreve** em `cities` por inserção que ignora
  duplicata (`INSERT ... ON CONFLICT DO NOTHING` no Postgres, `MERGE ... WHEN NOT MATCHED THEN INSERT` no Oracle);
  não há `UPDATE` nessas três tabelas.
- `shared/gen/unified/uber-eats.json.template` (ShadowTraffic): só inserções; nenhuma operação `delete`.
- Também varridos: `shared/gen/checks`, `shared/gen/reference` e `setup-configs.ps1` (limpos).
- Como nada atualiza nem apaga essas tabelas depois da carga inicial, o cursor `UPDATED_AT` do Oracle não tem
  exclusão nem alteração para perder.

**Decisão:** **não entra** *full refresh* periódico das três tabelas. O teste
`azure/tests/test_simulator_deletes.py` varre o código a cada execução e **falha se aparecer um `DELETE`**, o que
obriga a rever esta decisão. Se um dia houver exclusão, o caminho é *full refresh* periódico dessas tabelas (são
pequenas) ou captura de exclusão no Oracle.

**Limite:** a decisão vale para o que o **simulador e o gerador fazem**. Exclusão manual feita por uma pessoa
(por exemplo, um DBA) direto na origem não é detectada por este teste.

<!-- decisao-delete:inicio -->
```json
{
  "verificado_em": "2026-11-21",
  "tabelas_pequenas": ["cities", "customers", "drivers"],
  "deletes_observados": {},
  "full_refresh_periodico": false,
  "motivo": "O código do simulador e do gerador não deleta nem atualiza cities, customers e drivers (verificado por leitura de código); o teste falha se surgir DELETE, TRUNCATE, DROP ou .delete(."
}
```
<!-- decisao-delete:fim -->

## Prova de sync, slot e contrato da stg (task 09)

_A preencher na task 09._
