# 019 — Heartbeat do Airbyte no Postgres (escrita num banco tratado como produção)

**Status:** Aceita
**Data:** 2026-11-23
**Autores:** time

---

## Contexto

O Postgres local é tratado como produção (invariante do `CLAUDE.md` e `.claude/rules/seguranca.md`): DDL e escrita só com
aprovação humana explícita e ADR. A prova do Airbyte (task 09) mostrou que, num banco ocioso, o offset CDC salvo pelo Airbyte
fica **atrás** do `confirmed_flush_lsn` do slot a cada sync, e o sync seguinte falha com `Saved offset is before replication
slot's confirmed lsn`. O ajuste manual do estado não serve para produção.

## Decisão

Usar o *heartbeat* do conector (`heartbeat_action_query`): o Airbyte executa um `UPDATE` periódico durante o sync, o que gera um
evento no WAL que passa pela publicação e faz o offset andar com o slot. Para isso, no Postgres
(`shared/sql/postgres/airbyte_heartbeat.sql`, idempotente):

1. schema próprio `ab_heartbeat` (fora de `ubereats`, que a regeração recria) e tabela `heartbeat` de uma linha;
2. `SELECT` e `UPDATE` nessa tabela para o usuário do Airbyte (`airbyte_user`), nada mais;
3. a tabela incluída na publicação `ab_pedido_pub`.

Nenhuma tabela de negócio é tocada. **Aprovação:** o usuário autorizou explicitamente em 2026-11-23, depois de pedir
explicação e de adiar a mudança uma vez.

## Alternativas consideradas

- **Ajustar o estado do Airbyte à mão a cada sync** ❌ Rejeitada: manual, frágil e fora do que se aceita em produção.
- **Publicar uma escrita periódica externa (job/cron)** ❌ Rejeitada: uma peça a mais para operar; o conector já tem o recurso.
- **Heartbeat do conector** ✅ Escolhida.

## Consequências

- **Positivas:** o offset acompanha o slot; syncs consecutivos em banco ocioso passam (jobs 40 e 41, o último sem ajuste).
- **Negativas:** uma escrita periódica no Postgres durante o sync; o schema `ab_heartbeat` some com a regeração e o script
  precisa ser reaplicado.
- **Limite:** validado com dois syncs seguidos em banco ocioso, sem escrita de negócio entre eles.

## Impacto em SI/LGPD

Dado 100% sintético; a tabela guarda só um instante (`beat_at`). Sem dado pessoal e sem acesso novo a dado sensível: o
`airbyte_user` ganha escrita somente nessa tabela.
