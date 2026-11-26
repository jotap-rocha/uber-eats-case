# Matriz do veredito do cliente-financeiro (Warehouse Azure)

**Status:** preenchida e executada no banco local (task 16, 2026-11-24). A execução no Synapse fica **pendente com a
conta** (task 22). Os valores esperados são de um cenário sintético com números conhecidos (`test_matrix_run.py`); o
cliente-financeiro julga sobre eles. As consultas ficam em `azure/matrix/queries.sql`.

Fonte das perguntas e dos critérios: seção 1 de
[`shared/docs/OBJETIVOS_DE_NEGOCIO_POR_ARQUITETURA.md`](../../shared/docs/OBJETIVOS_DE_NEGOCIO_POR_ARQUITETURA.md).
Quem consome: o agente `cliente-financeiro` (somente leitura).

## Como funciona

1. **Quem executa** as consultas é a task de build (`sqlcmd` no Synapse, ou o banco local, como fez a task 16). Ela grava só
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
| P1 | Qual foi a margem da plataforma ontem (D-1, fuso de Brasília), por cidade? E no mês? | [`queries.sql`](../matrix/queries.sql) `P1`: margem do pedido (RN-29) por cidade, dia = D-1 de Brasília e mês | cidade 1: dia -0,20; mês -0,20 (cenário sintético) | 0 centavos | [matriz.json](../../.claude/projetos/azure-warehouse/evidencias/tasks/16/matriz.json) |
| P2 | Quanto foi estornado no período, quanto a plataforma assumiu e por qual motivo? | [`queries.sql`](../matrix/queries.sql) `P2`: estornos do mês por `origin_type`, com o total assumido pela plataforma | incident 1 / 10,00 (assumido 10,00); restaurant_order 1 / 5,00 (assumido 0,00) | 0 centavos | [matriz.json](../../.claude/projetos/azure-warehouse/evidencias/tasks/16/matriz.json) |
| P3 | Qual o extrato do restaurante X no mês (itens vendidos, comissão retida, repasse devido)? | [`queries.sql`](../matrix/queries.sql) `P3`: extrato do restaurante 11 no mês | itens 25,00; comissão 5,00; repasse 20,00 | 0 centavos | [matriz.json](../../.claude/projetos/azure-warehouse/evidencias/tasks/16/matriz.json) |
| P4 | Qual o extrato do motorista Y (repasses de entrega e gorjetas)? | [`queries.sql`](../matrix/queries.sql) `P4`: extrato do motorista 41 no mês | repasse 4,50; gorjeta 3,00; total 7,50 | 0 centavos | [matriz.json](../../.claude/projetos/azure-warehouse/evidencias/tasks/16/matriz.json) |
| P5 | Quais os 10 restaurantes que mais geram margem e os 10 que mais geram estorno? | [`queries.sql`](../matrix/queries.sql) `P5`: top 10 por comissão e top 10 por estorno de atendimento | margem: restaurante 11 = 5,00; estorno: restaurante 11 = 5,00 | 0 centavos | [matriz.json](../../.claude/projetos/azure-warehouse/evidencias/tasks/16/matriz.json) |
| P6 | A conta fecha? Soma dos componentes = valor pago; soma dos reembolsos ≤ valor pago. | [`queries.sql`](../matrix/queries.sql) `P6`: pagamentos com componentes ≠ total ou reembolso > pago | 0 violações | 0 violações | [matriz.json](../../.claude/projetos/azure-warehouse/evidencias/tasks/16/matriz.json) |

## Critérios de aceite (o cliente só aprova se)

| # | Critério | Consulta ou teste | Resultado esperado | Tolerância | Evidência |
|---|---|---|---|---|---|
| C1 | Invariantes da RN-33 verificadas como teste e passam (reembolsos ≤ pago; cancelamento total reembolsa o pago; reembolsado por item ≤ alocado; resultado independe da ordem dos cancelamentos) | [`queries.sql`](../matrix/queries.sql) `C1`: `dw.v_rn33_violations`; a causa de cada regra é provada por `test_rn33_invariants.py` (task 15) | 0 violações | 0 falhas | [matriz.json](../../.claude/projetos/azure-warehouse/evidencias/tasks/16/matriz.json) |
| C2 | Pedido antigo não muda de valor quando produto ou restaurante mudam depois (RN-32, SCD2) | [`queries.sql`](../matrix/queries.sql) `C2`: total dos itens do pedido 8001 antes e depois de mudar o preço do produto | 25,00 antes e depois | 0 centavos | [matriz.json](../../.claude/projetos/azure-warehouse/evidencias/tasks/16/matriz.json) |
| C3 | Extrato de restaurante e de motorista conferem com a soma dos repasses do período | [`queries.sql`](../matrix/queries.sql) `C3`: extrato menos a soma dos repasses (restaurante e motorista com gorjeta) | 0,00 e 0,00 | 0 centavos | [matriz.json](../../.claude/projetos/azure-warehouse/evidencias/tasks/16/matriz.json) |
| C4 | O mesmo período, consultado duas vezes, devolve o mesmo número | [`queries.sql`](../matrix/queries.sql) `C4`: `dw.v_official_period` do dia, lido e fechado duas vezes | idêntico nas duas: GMV 35,00; estornos 15,00; gorjetas 3,00; líquida 20,00 | 0 centavos | [matriz.json](../../.claude/projetos/azure-warehouse/evidencias/tasks/16/matriz.json) |

## Convenções da execução local (task 16)

- **Margem do pedido** (P1): atribuída ao **dia e à cidade do pedido**, não à data do pagamento nem do estorno. Um estorno
  posterior reduz a margem do mês do pedido, e o mês já fechado pode mudar: o fechamento versionado (ADR 018) reabre o período e a
  versão oficial só muda ao fechar de novo. **Decisão do usuário (2026-11-24): manter no mês do pedido.**
- **Motivo do estorno** (P2): é o `origin_type` (`restaurant_order` = cancelamento de atendimento, `incident` = incidente
  procedente, `driver_unable` = motorista impossibilitado). O mapeamento para os motivos da seção 1 precisa da confirmação do dono.
- **P5**: "margem" do ranking = comissão; "estorno" = só estorno de atendimento (com `restaurant_order_id`); sem filtro de período.
- **P2** filtra pelo mês do **próprio estorno**, não pelo mês do pedido (P1). Com estorno posterior ao mês do pedido as duas
  respostas divergem de propósito: P1 mostra a margem do mês do pedido; P2, o que foi estornado no mês.
- **P1** soma uma linha de pagamento por pedido (RN-08: um pagamento principal por pedido); por isso o join por `order_id`
  não duplica comissão.
- **C2 é fraca:** `order_items` já grava preço e total na origem (RN-32), então mudar o preço do produto só prova que não há
  join indevido com `dim_product`. Mudar o restaurante não é testado.
- **C3 confere por construção:** os extratos são `SUM ... GROUP BY` das mesmas tabelas de repasse, então a diferença é 0,00
  sempre. Não prova a origem; a soma independente da origem fica para a task 22.
- **Cenário permissivo:** o pedido está `picked_up` e tem estorno de atendimento com comissão mantida; P6 e C1 só provam 0
  violações em dado consistente (a causa é provada na task 15). Sem teste de fronteira de fuso, de `driver_unable` nem de
  pedido com mais de um pagamento (task 22).
- O cenário é sintético e mínimo (1 cidade, 1 restaurante, 1 motorista, 1 pedido): prova a fórmula e a tolerância, não volume.

## Limites do veredito

- O dado é **sintético**; o veredito vale para ele.
- O D-1 até 08:00 é objetivo de desenho: não é entregue nem medido neste projeto (a carga roda de 1 a 3 vezes, manual).
  O veredito **não** deve ser apresentado como fechamento diário operacional.
- Fora do escopo: liquidação com datas (D+1, D+30), fluxo de caixa e visão fiscal.
