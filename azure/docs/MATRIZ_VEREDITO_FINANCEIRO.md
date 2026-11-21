# Matriz do veredito do cliente-financeiro (Warehouse Azure)

**Status:** esqueleto criado na fase do harness (2026-11-13). As colunas "Consulta", "Resultado esperado" e
"Tolerância" são **preenchidas na etapa B**, quando o `dw` estiver modelado (PRD `azure-warehouse`, US 78).

Fonte das perguntas e dos critérios: seção 1 de
[`shared/docs/OBJETIVOS_DE_NEGOCIO_POR_ARQUITETURA.md`](../../shared/docs/OBJETIVOS_DE_NEGOCIO_POR_ARQUITETURA.md).
Quem consome: o agente `cliente-financeiro` (somente leitura).

## Como funciona

1. **Quem executa** as consultas é a task de build (`sqlcmd` no Synapse, ou o banco local na etapa A). Ela grava só
   **agregados** em `evidencias/tasks/<id>/` (nunca linhas de `customers`/`drivers`) e preenche a coluna "Evidência".
2. **Quem julga** é o `cliente-financeiro`: compara obtido x esperado dentro da tolerância, linha a linha.
3. O veredito (resolve / resolve parcialmente / não resolve) é gravado por quem invocou em
   `.claude/projetos/azure-warehouse/veredito-financeiro.md`.

## Regras da matriz

- Tolerância padrão: **0 centavos**. Toda exceção precisa de justificativa escrita na própria linha.
- Valores monetários em `DECIMAL` (precisão e escala do modelo físico); comparação exata, sem `FLOAT`.
- Linha sem evidência = falha ("sem evidência").
- Nenhuma linha pode usar dado cru de pessoas.
- Quem muda consulta, esperado ou tolerância para fazer um resultado passar invalida o veredito.

## Perguntas de negócio (seção 1, "Perguntas que o cliente faz")

| # | Pergunta de negócio | Consulta | Resultado esperado | Tolerância | Evidência |
|---|---|---|---|---|---|
| P1 | Qual foi a margem da plataforma ontem (D-1, fuso de Brasília), por cidade? E no mês? | _etapa B_ | _etapa B_ | _etapa B_ | _task_ |
| P2 | Quanto foi estornado no período, quanto a plataforma assumiu e por qual motivo? | _etapa B_ | _etapa B_ | _etapa B_ | _task_ |
| P3 | Qual o extrato do restaurante X no mês (itens vendidos, comissão retida, repasse devido)? | _etapa B_ | _etapa B_ | _etapa B_ | _task_ |
| P4 | Qual o extrato do motorista Y (repasses de entrega e gorjetas)? | _etapa B_ | _etapa B_ | _etapa B_ | _task_ |
| P5 | Quais os 10 restaurantes que mais geram margem e os 10 que mais geram estorno? | _etapa B_ | _etapa B_ | _etapa B_ | _task_ |
| P6 | A conta fecha? Soma dos componentes = valor pago; soma dos reembolsos ≤ valor pago. | _etapa B_ | _etapa B_ | _etapa B_ | _task_ |

## Critérios de aceite (o cliente só aprova se)

| # | Critério | Consulta ou teste | Resultado esperado | Tolerância | Evidência |
|---|---|---|---|---|---|
| C1 | Invariantes da RN-33 verificadas como teste e passam (reembolsos ≤ pago; cancelamento total reembolsa o pago; reembolsado por item ≤ alocado; resultado independe da ordem dos cancelamentos) | _etapa B_ | todos passam | 0 falhas | _task_ |
| C2 | Pedido antigo não muda de valor quando produto ou restaurante mudam depois (RN-32, SCD2) | _etapa B_ | valor idêntico antes e depois da mudança | 0 centavos | _task_ |
| C3 | Extrato de restaurante e de motorista conferem com a soma dos repasses do período | _etapa B_ | soma do extrato = soma dos repasses | 0 centavos | _task_ |
| C4 | O mesmo período, consultado duas vezes, devolve o mesmo número | _etapa B_ | resultados idênticos | 0 centavos | _task_ |

## Limites do veredito

- O dado é **sintético**; o veredito vale para ele.
- O D-1 até 08:00 é objetivo de desenho: não é entregue nem medido neste projeto (a carga roda de 1 a 3 vezes, manual).
  O veredito **não** deve ser apresentado como fechamento diário operacional.
- Fora do escopo: liquidação com datas (D+1, D+30), fluxo de caixa e visão fiscal.
