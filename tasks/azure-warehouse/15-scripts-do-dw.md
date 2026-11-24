# Scripts do dw e testes da RN-33

**Status:** done, exceto ac7 (pendente com a conta; task 18) (2026-11-24)  
**Blocked by:** tasks/azure-warehouse/11-contrato-cdc-e-dedup.md, tasks/azure-warehouse/14-modelagem-do-dw.md

## What to build

Scripts numerados e idempotentes do `dw`: dimensões SCD2, fatos (via `MERGE`/CTAS compatíveis com o Dedicated), D-1 em fuso de Brasília e os testes de negócio da etapa B no banco local.

## Acceptance criteria

- [x] `ac1` As invariantes da RN-33 passam como teste. — tested by: azure/tests/sql/test_rn33_invariants.py
- [x] `ac2` Pedido antigo não muda de valor depois de mudança de produto ou restaurante (SCD2, RN-32). — tested by: azure/tests/sql/test_scd2_order_value.py
- [x] `ac3` Chave órfã é detectada: nenhum fato aponta para dimensão ausente. — tested by: azure/tests/sql/test_orphan_keys.py
- [x] `ac4` O mesmo período consultado duas vezes devolve o mesmo número. — tested by: azure/tests/sql/test_reproducible_period.py
- [x] `ac5` Fronteira de fuso: pedido às 01:30 UTC cai no dia anterior em Brasília (`E. South America Standard Time`), e perto da meia-noite de Brasília. — tested by: azure/tests/sql/test_timezone_boundary.py
- [x] `ac6` Extratos de restaurante e de motorista conferem com a soma dos repasses. — tested by: azure/tests/sql/test_statements_match.py
- [ ] `ac7` `MERGE`, CTAS e distribuição no Dedicated; `E. South America Standard Time` em `sys.time_zone_info` do pool: **pendente com a conta**. — tested by: teste do Synapse (task 18)

### Fechamento (2026-11-24)

- **Scripts:** `009_contract_money_seed.sql` (contrato das 11 tabelas de pedido e dinheiro do Postgres + `CUSTOMERS` do Oracle, **gerado do DDL do modelo físico**: só nomes, tipos JSON e PK), `010_dw_model.sql` (dimensões SCD2/SCD1, fatos e `dw.period_close`, tudo em `DECIMAL`, sem `FLOAT`), `011_dw_build.sql` (`dw.sp_build_model`: reconstrói dimensões e fatos do ledger; `dw.v_orphan_keys`; `dw.sp_fill_dim_date`), `012_dw_views.sql` (`dw.v_rn33_violations`, extratos de restaurante e de motorista, `dw.sp_close_period` e `dw.v_official_period`) e `013_ctl_run_batch.sql` (`ctl.sp_run_batch`).
- **`ctl.sp_run_batch @batch_id`** é o caminho único que o ADF chama: copy+load dos arquivos pendentes → conferência monetária → ledger (só lote completo) → modelo (chave órfã falha) → `aplicado`. Fecha a ressalva R1 do revisor: a soma divergente não chega ao ledger nem ao `dw`. A URL da landing vem de `ctl.config` (`landing_base_url`).
- **Decisões de desenho (contestáveis):** a primeira versão de cada SCD2 vale desde 1900-01-01 (o instante do CDC do snapshot não é o da vigência no negócio) e o fato aponta para a versão vigente **no instante do evento**; chave órfã **falha o lote** em vez de só aparecer num relatório; as dimensões **não guardam dado pessoal** (sem nome, e-mail, telefone ou placa); o dia de negócio é o de Brasília (`AT TIME ZONE 'E. South America Standard Time'`) e os `timestamp` sem fuso da origem são tratados como hora de Brasília.
- **Achado dos testes:** um delete com a linha completa (REPLICA IDENTITY FULL) tem o mesmo hash da versão anterior e não fechava a vigência na dimensão; o delete agora é sempre versão nova (`dw.v_event_version`).
- **Gate:** 40 testes `sqlserver` novos (RN-33, SCD2 do valor do pedido, chave órfã, período reproduzível, fronteira de fuso, extratos e `sp_run_batch`), além dos de 10 a 12. Checagem de mutação feita: tirar o `THROW` de chave órfã e mexer no início da vigência derrubaram os testes que deviam.
- **Limites (ficam anotados, não resolvidos):**
  - O contrato das tabelas de dinheiro vem do **DDL**, não do banco real: o que o banco real tiver a mais ou a menos faz a carga falhar de forma controlada; conferir na primeira carga. Falta semear as demais tabelas de origem que ainda não entram no modelo.
  - Premissa de que o `refund_component` aponta para o componente do pagamento de mesmo `component_number` (RN-33, componente reembolsado ≤ alocado): conferir com dado real.
  - O modelo é **reconstruído por inteiro** a cada lote (`DELETE` + `INSERT...SELECT`, equivalente a CTAS): simples e reprodutível, mas o custo cresce com o histórico; no Synapse, medir na task 18/21.
  - `dw.sp_close_period` e `dw.sp_fill_dim_date` existem mas **nenhuma procedure os chama**: o fechamento diário e o preenchimento do calendário são passos do orquestrador, a definir antes da task 21.
  - `LAST_LOGIN` do `DRIVERS`/`CUSTOMERS` ficou **fora do hash** do ledger (decisão do usuário, 2026-11-24): a coluna segue nos bancos e no gerador, mas um login a mais não abre versão nova. Seed em `007` e `009`; teste `test_hash_last_login.py`, com mutação pega.
  - `MERGE`/CTAS, distribuição, `OPENJSON ... WITH` correlacionado, `LEAD` e o nome do fuso em `sys.time_zone_info` no Dedicated: **pendente com a conta** (ac7, task 18). Se `OPENJSON` não rodar no pool, os scripts 005, 007, 008 e 011 precisam de plano B.
  - O `revisor-codigo` ainda não passou nesta task.

## Notes

Atenção: estes testes de negócio também rodam no container local (`-m sqlserver`). Isso amplia o gate pesado, antes descrito só para as cinco peças de lógica (dedup, `ctl`, rejeição, reconciliação, hash do SCD2). A decisão está no `03-harness.md`.

Contrato com o ADF (task 07): `ctl.sp_run_batch @batch_id` fecha a cadeia `stg` -> `dw` -> `ctl`; a procedure é criada por esta série de tasks (10, 11 e 15) e é o que o pipeline chama. Ver `azure/docs/ADF_PIPELINE_CARGA.md`.
