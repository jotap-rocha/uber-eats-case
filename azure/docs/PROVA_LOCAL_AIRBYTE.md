# Prova local do Airbyte (azure-warehouse)

**Status:** task 09 executada em amostras (2026-11-21). O sync completo do histórico (ac2) segue **pendente** para a ingestão de produção.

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

Executada em 2026-11-21 com Airbyte OSS (`abctl` 0.30.3, kind dentro do Docker) e **destino local**: MinIO (S3,
JSONL, gzip, sem achatamento). Local JSON/CSV **não funcionam** no `abctl` (kind/Kubernetes: `Cannot create
directory '/local/...'`). Rodada **pequena de amostras**, só para provar mecanismo e contrato; nada disso é a
ingestão de produção. Nomes seguem `shared/docs/airbyte/CONVENCAO_DE_NOMES.md`.

### O que foi lido

| Fonte | Modo | Streams da amostra | Resultado |
|-------|------|--------------------|-----------|
| `src-pg-pedido` (Postgres) | CDC (slot `ab_pedido_slot`, publicação `ab_pedido_pub`, pgoutput) | `cities`, `restaurants`, `products` | sync #1: 3105 registros (restaurants 250, cities 5, products 2850); sync #2: 1 registro (`cities`) |
| `src-ora-pessoas` (Oracle) | cursor `UPDATED_AT` (conector comunitário 0.5.8: não tem CDC) | `CITIES`, `DRIVERS` | 5 + 1500 registros |

Usuário dedicado `airbyte_user` em cada fonte, só leitura. No Oracle o `GRANT SELECT` é **por tabela**: o conector
descobre pelo dicionário `ALL_*` e não enxerga permissão em nível de schema. **Se as tabelas forem recriadas
(regeração, ADR 006), os grants precisam ser refeitos.**

### Memória (a pergunta da prova)

Pico do Airbyte inteiro: 5,37 GiB (sync #1) e 5,53 GiB (sync #2), com a VM do Docker em ~9,7 GiB.
`OOMKilled=false` em todas as execuções. O "exit 137" visto antes era o `docker stop` (SIGKILL), não falta de
memória. A queda em CrashLoopBackOff vinha da partida simultânea dos pods Java; resolvida com a **partida
escalonada** (`scripts/infra/start-airbyte.ps1`). Detalhe: com o histórico inteiro a prova **não** foi feita
(ver ac2 abaixo).

### Envelope no destino (`_airbyte_data`)

Cada linha do JSONL tem as chaves `_airbyte_raw_id`, `_airbyte_extracted_at`, `_airbyte_generation_id`,
`_airbyte_meta` (`changes`, `sync_id`) e `_airbyte_data` (o registro). Não há `_airbyte_ab_id` nem
`_airbyte_emitted_at`. O `destination-s3` só tem `append`/`overwrite`: **sem deduplicação no Airbyte**; ela é do
`dw` (chave `source_system` + tabela + PK + `cdc_sequence`). Caminho: `prova/<stream>/YYYY_MM_DD_<epoch>_<n>.jsonl.gz`.

### Mapeamento para o contrato canônico (`cdc_*`)

| Origem | Campo em `_airbyte_data` | `stg` | Observação |
|--------|--------------------------|-------|------------|
| Postgres | `_ab_cdc_updated_at` (string UTC, `...Z`) | `cdc_commit_ts` | `updated_at` da tabela vem **sem fuso** (hora local); usar sempre o `_ab_cdc_updated_at` |
| Postgres | `_ab_cdc_lsn` (inteiro) | `cdc_sequence` | cresce no tempo; vale como desempate por PK |
| Postgres | `_ab_cdc_deleted_at` (nulo ou data) | `cdc_operation` | só distingue **delete (`d`)** de não-delete |
| Postgres | constante | `cdc_source_system` | `postgres-ubereats` |
| Oracle | `UPDATED_AT` (string, sem fuso) | `cdc_commit_ts` | derivado do cursor; não há LSN/SCN |
| Oracle | derivado do `UPDATED_AT` em UTC (µs desde 1970, task 10) | `cdc_sequence` | decidido na task 10; a deduplicação do `dw` usa a chave fonte + tabela + PK + sequência (task 11) |
| Oracle | sempre upsert | `cdc_operation` | sem campo de operação |

**Decisão (2026-11-23): snapshot vira `u`.** O Airbyte **não emite `r`** (leitura de snapshot). Linhas do snapshot
inicial e INSERTs chegam iguais (`_ab_cdc_deleted_at` nulo), então a regra antiga (`r` vira `c`) não era computável.
A regra passou a ser: `_ab_cdc_deleted_at` preenchido → `d`; senão → `u` (snapshot e insert incluídos). É o que
`map_postgres_record` em `azure/src/cdc_contract/mapping.py` já fazia e o que o modelo físico (F4.6) já dizia para o
Airbyte. O `dw` não precisa distinguir criar de atualizar: deduplica pela chave do evento.

### Granularidade do SCD2 do Oracle (US 63)

Com cursor `UPDATED_AT`, o Airbyte vê **o estado da linha na hora do sync**, não cada alteração. Se a linha muda
duas vezes entre dois syncs, só a última versão chega. Logo, no Oracle (`users`, `drivers`) a granularidade do SCD2
é **por intervalo entre syncs**, não por alteração, e **DELETE não é capturado** (a linha some e o cursor não
vê). No Postgres (CDC) cada alteração é um evento. **Risco aceito pelo usuário em 2026-11-23**
([ADR 017](../../docs/adr/017-delete-no-oracle-aceito-como-risco.md)): uma só ferramenta de ingestão no batch; no Oracle
a `stg` só tem `u`, e pessoa apagada na origem segue vigente no `dw`. O alarme é a decisão da task 06 (nada deleta
hoje; o teste `test_simulator_deletes.py` falha se isso mudar).

### Dois syncs, mesmo slot (ac5)

O slot `ab_pedido_slot` **nunca foi removido**. O sync #2, depois de uma única alteração em `cities`, capturou
exatamente 1 registro (sem refazer o snapshot: `restaurants` e `products` com 0) e o slot avançou de `3/E8CD3BF8`
para `3/E8CD4160`.

### Achado: estado salvo do CDC fica atrás do slot

Num banco ocioso, o Airbyte termina o sync com o offset salvo **antes** do `confirmed_flush_lsn` do slot. O sync
seguinte falha com `Saved offset is before replication slot's confirmed lsn` (aconteceu no job 38). Para a prova,
o campo `lsn` do estado foi avançado à mão até o `confirmed_flush_lsn` (com backup do estado) e o sync #2 passou.
Depois do #2 o estado voltou a ficar atrás (`3/E8CD3E70` contra `3/E8CD4160`): **um terceiro sync repetiria o
erro**. O ajuste manual **não serve para produção**.

**Correção aplicada (2026-11-23): heartbeat.** O Airbyte executa a `heartbeat_action_query` a cada heartbeat; o
`UPDATE` gera um evento no WAL que passa pela publicação e faz o offset salvo andar junto com o slot.
- No Postgres (`shared/sql/postgres/airbyte_heartbeat.sql`, idempotente): schema próprio `ab_heartbeat` (fora de
  `ubereats`, que a regeração recria), tabela `heartbeat` de uma linha, `SELECT`/`UPDATE` para o usuário do Airbyte e a
  tabela incluída na publicação `ab_pedido_pub`. Nenhuma tabela de negócio foi tocada.
- No Airbyte: `heartbeat_action_query = UPDATE ab_heartbeat.heartbeat SET beat_at = now() WHERE id = 1`
  (`airbyte_provision.py`, `PG_HEARTBEAT_QUERY`).
- **Validação, banco ocioso, sem nenhuma alteração de negócio:** o estado antigo ainda foi avançado à mão uma última
  vez (backup guardado). O job 40 terminou com o offset salvo **igual** ao `confirmed_flush_lsn` do slot
  (`3/E8CFFB38`). O job 41, **sem nenhum ajuste meu**, também passou, de novo com offset igual ao slot
  (`3/E8D01EB8`). Antes o offset ficava atrás a cada sync.
- **Limite:** são 2 syncs seguidos em banco ocioso, sem escrita de negócio entre eles. O comportamento com carga
  contínua e com a regeração dos bancos (que apaga o schema `ab_heartbeat`; reaplicar o script) não foi exercitado.

### Pré-requisito: certificado do Avast

O Avast (Web Shield) re-assina o HTTPS. O Windows confia, o nó kind não: o `pull` de imagens de conector falha com
erro x509. Solução adotada: instalar a raiz pública do Avast no nó e reiniciar o containerd. O `start-airbyte.ps1`
faz isso sozinho e só quando falta (procura a CA no Windows pelo SHA-1; sem Avast ou com a CA já no nó, não faz nada).
O caminho "CA ausente" não foi reexecutado depois de escrito o passo; só o caminho "CA já presente".

### Estado dos critérios

Os testes de `test_airbyte_proof.py` conferem o bloco JSON abaixo, que foi preenchido à mão a partir do que a prova
mediu: provam que o relatório é coerente e que não há registro cru nele, não que a prova rodou de novo. A evidência de
que ela rodou são os jobs do Airbyte citados e os logs em `evidencias/logs/09`.

<!-- prova-airbyte:inicio -->
```json
{
  "executado_em": "2026-11-21",
  "docker_space": {
    "checagem_somente_leitura": true,
    "disco_virtual_do_docker_gb": 1007,
    "usado_gb": 77,
    "livre_gb": 879,
    "vhdx_no_host_gb": 129,
    "livre_no_host_c_gb": 104
  },
  "memoria": {
    "pico_gib_sync1": 5.37,
    "pico_gib_sync2": 5.53,
    "vm_docker_gib": 9.7,
    "oom_killed": false
  },
  "ac2": {
    "status": "pendente",
    "motivo": "Só amostras foram sincronizadas. O sync completo do histórico é a ingestão de produção."
  },
  "syncs_postgres": [
    {"job": 36, "registros": 3105, "cities": 5, "restaurants": 250, "products": 2850},
    {"job": 39, "registros": 1, "cities": 1, "restaurants": 0, "products": 0}
  ],
  "slot": {"nome": "ab_pedido_slot", "removido": false, "syncs_com_o_mesmo_slot": 2},
  "estado_cdc_atras_do_slot_apos_sync2": true,
  "heartbeat": {"aplicado": true, "syncs_apos_heartbeat": [40, 41], "estado_igual_ao_slot": true, "ajuste_manual_no_ultimo_sync": false},
  "ac6": {
    "status": "decisao",
    "registro": "Sem queda por memória depois de liberar RAM (OOMKilled=false); troca para o dlt não se aplica. Reabrir só se o Airbyte cair de novo."
  }
}
```
<!-- prova-airbyte:fim -->
