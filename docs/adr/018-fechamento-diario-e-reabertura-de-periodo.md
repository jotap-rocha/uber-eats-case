# 018 — Fechamento diário e reabertura de período no `dw`

**Status:** Aceita  
**Data:** 2026-11-23  
**Autores:** time

---

## Contexto

O Warehouse entrega o número financeiro **oficial**: exato em centavos, reproduzível e fechado por período
([objetivos, seção 1](../../shared/docs/OBJETIVOS_DE_NEGOCIO_POR_ARQUITETURA.md)). O dado chega em lotes do Airbyte, com
entrega *at-least-once*, e pode chegar **atrasado** (um evento de um dia que já foi fechado). Sem regra escrita, um lote
tardio muda um número que o cliente já usou, ou o mesmo período dá resultados diferentes em consultas diferentes.

## Decisão

1. **Período = dia de Brasília** (`E. South America Standard Time`), calculado no `dw` a partir do instante UTC da `stg`.
2. **Fechamento:** o dia só fecha com um lote **aplicado** cujo corte de origem é posterior à meia-noite de Brasília do dia
   seguinte. O watermark do período é o corte do último lote aplicado.
3. **Dado tardio não altera o período fechado em silêncio.** Ele o **reabre**: o período ganha uma nova versão
   (`reaberto`), é recalculado por inteiro e a versão anterior fica guardada para auditoria.
4. **Consulta oficial lê a última versão fechada** do período. O mesmo período, consultado duas vezes, devolve o mesmo
   número.
5. **Estados** em `dw.period_close`: `aberto`, `fechado`, `reaberto`; a mudança só ocorre por procedure.

## Alternativas consideradas

- **Atualizar o período fechado direto (sem versão)** ❌ Rejeitada: o número oficial muda sem rastro e viola a
  reprodutibilidade.
- **Descartar o dado tardio** ❌ Rejeitada: perde receita ou estorno real; a conta deixa de fechar.
- **Fechar por data de ingestão em vez de data do negócio** ❌ Rejeitada: o extrato do restaurante deixa de bater com o dia
  em que o pedido aconteceu.
- **Reabrir com versão e recalcular** ✅ Escolhida: custo de recalcular o dia é pequeno neste volume.

## Consequências

- **Positivas:** o número oficial é auditável e reproduzível; o dado tardio é tratado, não escondido.
- **Negativas:** o recálculo de um período reaberto custa tempo de pool (hora de DW100c, ver ADR 015); períodos muito antigos
  reabertos são caros.
- **Revisável:** se o volume crescer, trocar o recálculo integral por recálculo incremental.

## Impacto em SI/LGPD

Dado 100% sintético. Sem dado pessoal novo; a auditoria de versões guarda só valores monetários e datas.
