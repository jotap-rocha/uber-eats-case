# Veredito e encerramento

**Status:** not started  
**Blocked by:** tasks/azure-warehouse/21-cargas-pelo-adf.md

## What to build

Executar a matriz no Synapse, medir o custo por resource group, obter o veredito do `cliente-financeiro` e fechar o projeto com o checklist de encerramento (US 77).

## Acceptance criteria

- [ ] `ac1` Matriz executada no Synapse; veredito do `cliente-financeiro` "resolve" gravado em `veredito-financeiro.md`: **pendente com a conta**. — tested by: evidência em evidencias/tasks/22/ + parecer do agente
- [ ] `ac2` Relatório de custo por resource group com o método de atribuição, gasto do Warehouse ≤ US$ 20 e reserva de 25% intocada (aviso de atraso de até 24 h): **pendente com a conta**. — tested by: evidência em evidencias/tasks/22/
- [ ] `ac3` Scan de valores-sentinela em logs do Airbyte, saídas de `sqlcmd`/`pytest` e artefatos de CI: nenhum registro cru. — tested by: azure/tests/test_sentinel_scan.py::test_no_raw_records
- [ ] `ac4` Checklist de encerramento cumprido: pool pausado, SAS revogado, slot removido, landing removida, destino do state e das evidências decidido, nenhum recurso pago esquecido. — tested by: skill `azure-warehouse-encerrar-sessao`; waiver humano
- [ ] `ac5` **Levar a ADR 014 à main e avisar o usuário de que ele deve voltar à janela do regeracao-f5** (ver `.claude/projetos/azure-warehouse/PENDENCIA-REGERACAO.md`). — tested by: no test — aviso; waiver humano

## Notes

Última task. Depois, `harness-ship` (retrospectiva `05-retro.md`).
