# Scripts do dw e testes da RN-33

**Status:** not started  
**Blocked by:** tasks/azure-warehouse/11-contrato-cdc-e-dedup.md, tasks/azure-warehouse/14-modelagem-do-dw.md

## What to build

Scripts numerados e idempotentes do `dw`: dimensões SCD2, fatos (via `MERGE`/CTAS compatíveis com o Dedicated), D-1 em fuso de Brasília e os testes de negócio da etapa B no banco local.

## Acceptance criteria

- [ ] `ac1` As invariantes da RN-33 passam como teste. — tested by: azure/tests/sql/test_rn33_invariants.py
- [ ] `ac2` Pedido antigo não muda de valor depois de mudança de produto ou restaurante (SCD2, RN-32). — tested by: azure/tests/sql/test_scd2_order_value.py
- [ ] `ac3` Chave órfã é detectada: nenhum fato aponta para dimensão ausente. — tested by: azure/tests/sql/test_orphan_keys.py
- [ ] `ac4` O mesmo período consultado duas vezes devolve o mesmo número. — tested by: azure/tests/sql/test_reproducible_period.py
- [ ] `ac5` Fronteira de fuso: pedido às 01:30 UTC cai no dia anterior em Brasília (`E. South America Standard Time`), e perto da meia-noite de Brasília. — tested by: azure/tests/sql/test_timezone_boundary.py
- [ ] `ac6` Extratos de restaurante e de motorista conferem com a soma dos repasses. — tested by: azure/tests/sql/test_statements_match.py
- [ ] `ac7` `MERGE`, CTAS e distribuição no Dedicated; `E. South America Standard Time` em `sys.time_zone_info` do pool: **pendente com a conta**. — tested by: teste do Synapse (task 18)

## Notes

Atenção: estes testes de negócio também rodam no container local (`-m sqlserver`). Isso amplia o gate pesado, antes descrito só para as cinco peças de lógica (dedup, `ctl`, rejeição, reconciliação, hash do SCD2). A decisão está no `03-harness.md`.

Contrato com o ADF (task 07): `ctl.sp_run_batch @batch_id` fecha a cadeia `stg` -> `dw` -> `ctl`; a procedure é criada por esta série de tasks (10, 11 e 15) e é o que o pipeline chama. Ver `azure/docs/ADF_PIPELINE_CARGA.md`.
