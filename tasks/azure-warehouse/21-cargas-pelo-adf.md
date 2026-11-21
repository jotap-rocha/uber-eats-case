# Cargas pelo ADF (1 a 3)

**Status:** not started  
**Blocked by:** tasks/azure-warehouse/20-sas-e-sync-airbyte.md

## What to build

1 a 3 cargas disparadas **pelo usuário**: liga o pool, carrega a `stg`, aplica ao `dw`, marca o `ctl` e termina com o pool pausado. Inclui a matriz de falha do ADF.

## Acceptance criteria

- [ ] `ac1` Carga feliz: pool ligado, `stg` carregada, `ctl` marcado, pool pausado ao fim: **pendente com a conta**. — tested by: evidência em evidencias/tasks/21/
- [ ] `ac2` Erro forçado: o pool termina pausado; sem lote novo: nenhuma chamada de resume: **pendente com a conta**. — tested by: evidência em evidencias/tasks/21/
- [ ] `ac3` Matriz de falha: falha do resume, timeout do `Until`, erro de procedure, falha da pausa, estado `Paused` confirmado: **pendente com a conta**. — tested by: evidência em evidencias/tasks/21/
- [ ] `ac4` Landing = `stg` + rejeitadas e soma monetária contra a origem congelada, com dados reais: **pendente com a conta**. — tested by: evidência em evidencias/tasks/21/

## Notes

O agente nunca dispara a carga nem pausa o pool; só o ADF pausa no fim. No máximo 3 cargas no projeto inteiro.
