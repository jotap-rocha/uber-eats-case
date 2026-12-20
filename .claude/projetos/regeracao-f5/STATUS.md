# STATUS — regeracao-f5

**Projeto:** regeração dos dados do uber-eats-case (F5.2 e F5.3 do modelo físico)  
**Tipo:** pipeline-local (fontes locais, CDC e simulador de operação)  
**Fase atual:** 6 — CONCLUÍDO (`harness-ship` em 2026-12-20) — Projeto arquivado  
**Adoção do harness:** 2026-11-10, retroativa. O trabalho anterior (regras, modelagem, F5.2) foi conduzido
pelo HANDOFF e pelos ADRs, antes de o projeto entrar no fluxo.

## SI assessment

Todo dado é sintético (ShadowTraffic e simulador). Sem PII real e sem `[AVISO_LGPD]`. Os bancos
locais são tratados como produção (nunca `DROP`, `TRUNCATE`, `down -v` sem confirmação). Detalhes
nos invariantes do `CLAUDE.md`.

## Checklist de fases

| Fase | Artefato | Estado |
|---|---|---|
| 0 | [00-ideia.md](00-ideia.md) | ok (aponta para CONTEXT e roadmap) |
| 1 | [01-grill.md](01-grill.md) | ok (aponta para o grill de 2026-10-17 e a revisão adversarial) |
| 2 | [02-prd.md](02-prd.md) | ok (os modelos conceitual, lógico e físico fazem o papel de PRD) |
| 3 | [03-harness.md](03-harness.md) | ok (invariantes do `CLAUDE.md` e rules) |
| 4 | [04-tasks-index.md](04-tasks-index.md) | ok; tasks 15–16 feitas, tasks 17–20 reescritas via `harness-iterate` em 2026-12-19 |
| 5 | build | **CONCLUÍDO** em 2026-12-20: 20/20 tasks feitas (branch `feat/regeracao-f5-retomada`) |
| 6 | [05-retro.md](05-retro.md) | **CONCLUÍDO** em 2026-12-20 (`harness-ship`) |

## Resultado final

Fontes locais regeradas e validadas com 1 ano de histórico (`400.768` pedidos, gate 47/47 com paralelismo padrão e `shm_size: 256m` no `postgres-ubereats`), 2 cenários de falha dirigidos no simulador para o Kappa (ADR 021; `pytest` 94/94 e `ruff` verdes), fontes higienizadas (0 slots órfãos no Postgres, 8 conexões antigas/de prova desativadas no Airbyte, `rs0` saudável) e skill operacional `simulador-operar` publicada. Projeto encerrado e pronto para alimentar as fases de nuvem (`azure-warehouse` e `azure-kappa`).

## Tasks

Detalhe em [04-tasks-index.md](04-tasks-index.md). Resumo: 1 a 12 feitas (retroativas, ver nota), 13 e 14 feitas,
15 e 16 feitas em 2026-11-20 (histórico de 1 ano com 400.743 pedidos; gate do banco 47/47), 17 feita em 2026-12-19
(`shm_size: 256m` no `postgres-ubereats` + gate paralelo 47/47), 18 feita em 2026-12-19 (2 cenários de falha dirigidos
no simulador da ADR 021; `pytest` 94/94 e `ruff` verdes), 19 feita em 2026-12-19 (slot `ab_pedido_slot` removido, 8
conexões antigas/de prova desativadas no Airbyte, `dbs/arch` conferido e `rs0` saudável), 20 feita em 2026-12-20
(skill `simulador-operar` criada e validada; janela controlada `--max-events 200` com `orders=400768` e gate 47/47).

## Histórico de mudanças

- **2026-12-19 (`harness-iterate`):** retomada pós-conclusão do desenho das 3 arquiteturas Azure (`azure-warehouse` PR #26, `azure-lakehouse` PR #28, `azure-kappa` PR #29). Fase afetada: `00-ideia` → `02-prd` → `tasks` (17–20) + nota de revisão na ADR 013. Removidos Redpanda, Kafka Connect, conectores Debezium locais e conexão de teste MongoDB no Airbyte (ADRs 014, 024 e 025); incluídos `shm_size` do `postgres-ubereats` (task 17), 2 cenários de falha dirigidos no simulador da ADR 021 (task 18), higienização das fontes locais e desativação de conexões antigas no Airbyte (task 19), e skill de operação + validação controlada em `-Live` (task 20).

## Pausa (2026-11-20) — encerrada em 2026-12-19

A pausa aguardando o desenho das arquiteturas Azure foi encerrada com as ADRs 014, 021 e 025 na `main` (`636b04c`), nota de revisão registrada na [ADR 013](../../../docs/adr/013-snapshot-inicial-aceito-na-regeracao.md) e tasks 17 a 20 reescritas via `harness-iterate`.

## Nota sobre as métricas retroativas

As tasks 1 a 12 foram registradas depois de prontas. Para elas, o gate foi **reexecutado em
2026-11-10** e a evidência é real, mas o número de tentativas até o verde, o veredito do revisor e as
intervenções humanas não foram medidos na época e ficam `null` / `nao_revisado`. O `/scorecard` não
deve tratar esses campos como dado.
