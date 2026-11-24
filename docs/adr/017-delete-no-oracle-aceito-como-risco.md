# 017 — DELETE no Oracle não é capturado: risco aceito

**Status:** Aceita  
**Data:** 2026-11-23  
**Autores:** time

---

## Contexto

A prova local do Airbyte (task 09 do `azure-warehouse`) mostrou que o conector Oracle usado, `airbyte/source-oracle`
0.5.8 (comunitário), **só lê por cursor** (`UPDATED_AT`): ele vê o estado da linha na hora do sync. Uma linha apagada
simplesmente some, e o cursor não a enxerga. O conector com CDC exige licença (enterprise). Capturar o DELETE exigiria
uma segunda ferramenta de ingestão no Oracle (por exemplo, o Debezium, que o projeto reserva ao Kappa pela
[ADR 014](014-ingestao-batch-pelo-airbyte-e-debezium-so-no-kappa.md)).

Hoje nada apaga linhas das tabelas do Oracle (`users`, `drivers`, `cities`): a task 06 verificou o simulador e o
gerador, e `azure/tests/test_simulator_deletes.py` falha se aparecer `DELETE`.

## Decisão

**Aceitar o risco.** O Warehouse não captura DELETE no Oracle. Mantém-se uma só ferramenta de ingestão no batch (o
Airbyte), pela simplicidade da arquitetura num projeto pessoal.

O que fica valendo:

1. O `cdc_*` do Oracle é derivado de `UPDATED_AT`; a `stg` só tem upsert (`u`), nunca `d`, para o Oracle.
2. Uma pessoa apagada na origem **continua vigente** no `dw` (sem fechar a vigência do SCD2).
3. O teste `test_simulator_deletes.py` continua sendo o alarme: se o simulador ou o gerador passarem a apagar,
   esta decisão deve ser revista.
4. Exclusão manual feita por uma pessoa direto no Oracle também não é detectada (limite já anotado na task 06).

## Alternativas consideradas

- **Debezium no Oracle também no batch** ❌ Rejeitada: duas ferramentas de ingestão para um risco que hoje não ocorre.
- **Conector Oracle enterprise do Airbyte (CDC)** ❌ Rejeitada: exige licença.
- **Full refresh periódico das tabelas pequenas** ⏸ Não adotada agora; é o caminho **dentro do Airbyte** se um dia
  houver exclusão (as tabelas são pequenas). Fica como saída da revisão.

## Consequências

- **Positivas:** uma ferramenta só no batch; nada a operar além do Airbyte.
- **Negativas:** se houver exclusão, o `dw` fica defasado para essas linhas até a decisão ser revista.
- **Revisável:** reabrir se o teste do simulador falhar, ou se o projeto passar a receber exclusões reais.

## Impacto em SI/LGPD

Dado 100% sintético (invariante do projeto). Sem impacto novo. Se um dia houver pedido de exclusão de dado pessoal
real, a não captura do DELETE passa a ser relevante para a LGPD e esta ADR deve ser revista antes.
