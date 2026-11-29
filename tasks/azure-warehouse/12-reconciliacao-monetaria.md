# Reconciliação monetária

**Status:** done, exceto ac4 (pendente com a conta; task 21) (2026-11-24)  
**Blocked by:** tasks/azure-warehouse/10-carga-da-stg.md

## What to build

Conferência de soma monetária por tabela e por lote: reduzir a `stg` à última versão de cada PK (por `cdc_sequence`), descartar deletes, somar e comparar com a origem lida **congelada** (simulador desligado, mesmo corte do sync). Valores em `DECIMAL`, nunca `FLOAT`.

## Acceptance criteria

- [x] `ac1` A soma da `stg` pelo estado final por PK é igual à da origem congelada; qualquer diferença falha a carga sem marcar o `ctl`. — tested by: azure/tests/sql/test_reconciliation.py
- [x] `ac2` O utilitário que lê a origem retorna só agregados, com o simulador desligado. — tested by: azure/tests/test_source_sum.py::test_returns_aggregates_only
- [x] `ac3` Nenhum campo monetário usa `FLOAT` nos scripts (lint). — tested by: azure/tests/test_sqlglot_lint.py::test_no_float_money
- [ ] `ac4` Conferência de soma contra os dados reais carregados no Synapse: **pendente com a conta**. — tested by: teste com a conta (task 21)

### Revisão

**Revisor (2026-11-24):** aprovado com ressalvas, sem bloqueante. Tratado depois do parecer: teste de que arquivo `falhou` não entra na soma; premissas de retenção da `stg` e de origem congelada escritas no script. Fica para a task 15: `dw.sp_apply_batch` só pode rodar depois da conferência (critério da 15) e o orquestrador deve garantir desligar → sync → soma.

### Fechamento (2026-11-24)

- **Script:** `azure/sql/008_dw_reconcile.sql`. `ctl.source_sum` + `ctl.sp_register_source_sum` (soma da origem congelada, por lote e tabela; repetir atualiza) e `dw.sp_reconcile_batch`, que reduz a `stg` à **última versão de cada PK** (todos os arquivos `carregado`/`aplicado` da tabela, porque o sync incremental traz só mudanças e a origem é a tabela inteira), descarta os deletes, soma a coluna monetária do contrato em `DECIMAL(38,2)` e compara. Diferença de 1 centavo já falha: os arquivos da tabela no lote vão para `falhou` (mensagem com as duas somas) e a procedure faz `THROW 50031`. Tabela monetária do lote sem soma da origem registrada falha (`50032`); não se pula por esquecimento.
- **Utilitário:** `azure/src/warehouse_tools/source_sum.py` lê a origem **só em leitura**, com simulador e gerador desligados, e devolve só `Decimal` por tabela (identificadores validados por lista; o erro nunca repete o conteúdo da linha). Uso: `PYTHONPATH=azure/src python -m warehouse_tools.source_sum --sum postgres-ubereats.products:postgres:products:price`. Não foi executado contra os bancos reais nesta task (só com runner falso).
- **Lint:** `test_no_float_money` barra `FLOAT`/`REAL`/`MONEY` em qualquer script numerado.
- **Gate:** 10 testes `sqlserver` verdes + 14 do utilitário + os de lint. Checagem de mutação **achou uma lacuna**: com o delete de preço `null` (REPLICA IDENTITY padrão) incluir ou não o delete na soma dá o mesmo valor; foi acrescentado o teste do delete com a linha completa, que agora derruba a mutação.
- **Limites:** a ordem da cadeia por lote (`sp_load_file` → `dw.sp_reconcile_batch` → `dw.sp_apply_batch`) é montada pela `ctl.sp_run_batch` (task 15); hoje quem chama `dw.sp_apply_batch` sem conferir pula a reconciliação. Uma coluna monetária por tabela (`amount_column`); tabelas com mais de uma entram na task 15. O `revisor-codigo` ainda não passou.

## Notes

Gate pesado (`-m sqlserver`). Origem lida em modo somente leitura.
