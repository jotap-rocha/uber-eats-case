# Modelagem do `dw` (azure-warehouse, task 14)

Desenho do schema `dw` (Kimball, sem medalhão) a partir do modelo físico (`shared/docs/modelagem/04-modelo-fisico.md`,
F1.3 dinheiro e F1.2 operação), das regras de negócio (RN-01 a RN-34) e da prova do Airbyte
([PROVA_LOCAL_AIRBYTE.md](PROVA_LOCAL_AIRBYTE.md)). Os scripts do `dw` são da task 15; aqui só se decide **o que**
existe e **por quê**. Entrada do `dw`: sempre o contrato canônico da `stg` (`cdc_*`), nunca o formato do Airbyte.

## 1. Dimensões e fatos

### Dimensões (SCD2 onde a RN-32 exige histórico)

| Tabela `dw` | Origem | Tipo | Chave natural | Observação |
|---|---|---|---|---|
| `dim_date` | gerada | estática | `date_key` (AAAAMMDD, dia de Brasília) | o D-1 é calculado aqui, não na `stg` |
| `dim_city` | Postgres `cities` | SCD1 | `city_id` | pequena e sem exclusão (ADR 017 e task 06) |
| `dim_restaurant` | Postgres `restaurants` | **SCD2** | `restaurant_id` | CDC: um evento por alteração; a versão só abre se o hash dos atributos mudou |
| `dim_product` | Postgres `products` | **SCD2** | `product_id` | preço e nome mudam; o pedido guarda o dele (RN-32) |
| `dim_driver` | Oracle `DRIVERS` | **SCD2 por sync** | `driver_id` | ver a granularidade na seção 4 |
| `dim_customer` | Oracle `CUSTOMERS` | **SCD2 por sync** | `customer_id` | idem; o contrato da `stg` ainda não tem `CUSTOMERS` semeado (task 15) |

Implementação (task 15): `azure/sql/010_dw_model.sql` a `013_ctl_run_batch.sql`. Chaves substitutas: `ROW_NUMBER` sobre a
chave natural e o início da vigência (deterministas, não `IDENTITY`); `dw.period_close` guarda as versões do fechamento.

Limites declarados da implementação:

- **Chave substituta instável entre reconstruções.** O `ROW_NUMBER` renumera quando entra uma versão ou um id novo; dimensões e
  fatos saem juntos do mesmo modelo, então dentro dele tudo fecha. Consumidor externo (Power BI, extrato salvo) deve unir pela
  chave natural + vigência e não guardar a `*_key`.
- **A vigência do fato é a do próprio evento.** `fact_order`, `fact_restaurant_order` e `fact_order_item` usam o `placed_at` do
  pedido; repasses e gorjeta usam o `due_at`/`paid_at` deles. Um restaurante alterado entre o pedido e o repasse pode ter
  `restaurant_key` diferente nos dois fatos.
- **Reconstrução atômica.** `dw.sp_build_model` roda numa transação: chave órfã (`THROW 50040`, com a lista fato.chave=n) ou
  data ilegível desfazem o `DELETE` + `INSERT` e o dw fica como estava.
- **O repasse do motorista guarda o `order_id`** (vem de `deliveries`): sem ele não há margem por pedido e cidade (RN-29). Repasse
  sem a entrega vira órfão.
- **Fuso.** A hora ambígua do horário de verão (até 2019) não é tratada; os dados cobrem 1 ano recente.
- **`dim_date`** só é populada por `dw.sp_fill_dim_date`, que ainda não tem chamador (orquestrador, antes da task 21); os fatos
  não dependem dela.
- **Exclusão do hash (`ctl.table_hash_exclusion`) só vale para ledger vazio:** o `attr_hash` é gravado na carga; mudar a
  exclusão depois não recalcula as linhas antigas (reprocessar o ledger).

Colunas de toda SCD2: `<dim>_key` (substituta, `BIGINT`), chave natural, atributos de negócio, `valid_from` e
`valid_to` (UTC), `is_current`, `attr_hash` (hash dos atributos de negócio, sem as colunas de controle). Uma versão
nova só abre se `attr_hash` mudou (um `UPDATED_AT` mexido sem mudança de atributo não abre versão).

### Fatos (um registro por evento de negócio, na granularidade do modelo físico)

| Tabela `dw` | Granularidade | Origem |
|---|---|---|
| `fact_payment` | 1 pagamento (1 por pedido, RN-08) | `payments` |
| `fact_payment_component` | 1 componente do pagamento (`item`, `service_fee`, `delivery_fee`) | `payment_components` |
| `fact_refund` | 1 reembolso | `refunds` |
| `fact_refund_component` | 1 componente do reembolso | `refund_components` |
| `fact_restaurant_payout` | 1 atendimento de restaurante | `restaurant_payouts` |
| `fact_driver_payout` | 1 entrega | `driver_payouts` |
| `fact_tip` | 1 gorjeta (1 por entrega, RN-22) | `tips` |
| `fact_order_item` | 1 linha de item do pedido, com **nome e preço unitário da compra** (RN-32) | `order_items` |

Chaves de dimensão nos fatos apontam para a **versão vigente na data do evento** (não para a corrente), o que mantém o
valor de um pedido antigo imutável. Chave órfã (fato sem dimensão) é erro detectado na carga, nunca ignorado.

## 2. Indicadores da seção 1 dos objetivos → tabela e coluna

A fonte do cálculo é o modelo físico; o teste `test_every_indicator_mapped` confere que cada coluna de origem citada
existe no DDL e que os oito indicadores dos objetivos estão aqui.

<!-- dw-indicadores:inicio -->
```json
{
  "indicadores": [
    {
      "nome": "GMV",
      "tabela_dw": "dw.fact_payment",
      "colunas_dw": ["total_amount"],
      "fonte": ["payments.total_amount"],
      "formula": "SUM(total_amount); já exclui gorjeta (RN-22)"
    },
    {
      "nome": "Receita líquida de estornos",
      "tabela_dw": "dw.fact_payment, dw.fact_refund",
      "colunas_dw": ["fact_payment.total_amount", "fact_refund.total_amount"],
      "fonte": ["payments.total_amount", "refunds.total_amount"],
      "formula": "SUM(fact_payment.total_amount) - SUM(fact_refund.total_amount)"
    },
    {
      "nome": "Margem da plataforma por pedido",
      "tabela_dw": "dw.fact_restaurant_payout, dw.fact_payment_component, dw.fact_driver_payout, dw.fact_payment, dw.fact_refund",
      "colunas_dw": [
        "fact_restaurant_payout.commission_amount",
        "fact_payment_component.gross_amount",
        "fact_driver_payout.payout_amount",
        "fact_payment.payment_fee_amount",
        "fact_refund.total_amount"
      ],
      "fonte": [
        "restaurant_payouts.commission_amount",
        "payment_components.gross_amount",
        "payment_components.component_type",
        "driver_payouts.payout_amount",
        "payments.payment_fee_amount",
        "refunds.total_amount",
        "refunds.origin_type"
      ],
      "formula": "comissão + taxa de serviço (componente service_fee) + (taxa de entrega - repasse do motorista) - payment_fee_amount - estornos assumidos (origin_type incident ou driver_unable)"
    },
    {
      "nome": "Repasse devido ao restaurante",
      "tabela_dw": "dw.fact_restaurant_payout",
      "colunas_dw": ["payout_amount"],
      "fonte": ["restaurant_payouts.payout_amount"],
      "formula": "SUM(payout_amount) = itens retirados - comissão"
    },
    {
      "nome": "Repasse devido ao motorista",
      "tabela_dw": "dw.fact_driver_payout",
      "colunas_dw": ["payout_amount"],
      "fonte": ["driver_payouts.payout_amount"],
      "formula": "SUM(payout_amount) = parcela fixa da taxa de entrega"
    },
    {
      "nome": "Gorjetas",
      "tabela_dw": "dw.fact_tip",
      "colunas_dw": ["amount"],
      "fonte": ["tips.amount"],
      "formula": "SUM(amount) por motorista; fora do pagamento"
    },
    {
      "nome": "Custo de estorno assumido",
      "tabela_dw": "dw.fact_refund",
      "colunas_dw": ["total_amount", "origin_type"],
      "fonte": ["refunds.total_amount", "refunds.origin_type"],
      "formula": "SUM(total_amount) onde origin_type IN ('incident', 'driver_unable')"
    },
    {
      "nome": "Imposto embutido",
      "tabela_dw": "dw.fact_payment_component, dw.fact_refund_component",
      "colunas_dw": ["fact_payment_component.tax_amount", "fact_refund_component.tax_amount"],
      "fonte": ["payment_components.tax_amount", "refund_components.tax_amount"],
      "formula": "SUM(tax_amount) por component_type, menos o imposto dos componentes reembolsados"
    }
  ]
}
```
<!-- dw-indicadores:fim -->

## 3. Contrato numérico monetário (precisão e escala por campo)

Valor monetário é **sempre `DECIMAL`**, nunca `FLOAT` (RN-33; lint `test_no_float_money`). O Airbyte entrega o valor como
número JSON; a `stg` e o `dw` o leem pelo **texto** do JSON direto para `DECIMAL`, sem passar por ponto flutuante.

<!-- dw-precisao:inicio -->
```json
{
  "campos": [
    {"campo": "valor monetário de fato (total_amount, gross_amount, tax_amount, amount, payout_amount, commission_amount, items_amount, delivery_fee_amount, payment_fee_amount)", "tipo": "DECIMAL(12,2)", "origem": "numeric(12,2)"},
    {"campo": "taxas e proporções (tax_rate, service_fee_rate, payment_fee_rate, commission_rate, driver_share_rate)", "tipo": "DECIMAL(5,4)", "origem": "numeric(5,4)"},
    {"campo": "soma de controle e agregados monetários", "tipo": "DECIMAL(38,2)", "origem": "SUM sobre DECIMAL(12,2)"},
    {"campo": "cdc_sequence", "tipo": "DECIMAL(20,0)", "origem": "LSN, ou microssegundos desde 1970 no Oracle"},
    {"campo": "quantidade (quantity)", "tipo": "INT", "origem": "integer"}
  ]
}
```
<!-- dw-precisao:fim -->

## 4. Granularidade do SCD2 do Oracle (US 63)

No Oracle (`DRIVERS`, `CUSTOMERS`) o Airbyte lê por cursor `UPDATED_AT` e vê **o estado da linha na hora do sync**. A
granularidade do SCD2 é, portanto, **por intervalo entre syncs**, **não** por alteração: se a linha muda duas vezes entre
dois syncs, só a última versão chega, e a vigência (`valid_from`) é o `UPDATED_AT` dessa versão, não de cada mudança. Isto
**não é "histórico fiel"**: é o melhor que o cursor entrega. DELETE no Oracle não é capturado (risco aceito, [ADR
017](../../docs/adr/017-delete-no-oracle-aceito-como-risco.md)). No Postgres (CDC) cada alteração é um evento e a SCD2 é por
alteração. Para valor de pedido isto basta, porque o item guarda o próprio nome e preço (RN-32).

## 5. Política de fechamento e reabertura de período

Decisão registrada na [ADR 018](../../docs/adr/018-fechamento-diario-e-reabertura-de-periodo.md).

- **Período = dia de Brasília** (`E. South America Standard Time`), calculado no `dw` a partir do instante UTC da `stg`.
- **Fechamento (D-1):** o dia D-1 só fecha quando existe um lote **aplicado** cujo corte de origem (o instante do sync) é
  posterior à meia-noite de Brasília do dia D. O watermark do período é o **corte do último lote aplicado**.
- **Dado tardio:** evento com data de negócio dentro de um período já fechado **não altera o fechado em silêncio**.
- **Reabertura / restatement:** o período volta a `reaberto`, ganha uma **nova versão** e é recalculado por inteiro; a versão
  anterior fica guardada para auditoria. Consulta oficial lê sempre a **última versão fechada** do período, e o mesmo período
  consultado duas vezes devolve o mesmo número.
- **Estados do período** (`dw.period_close`): `aberto`, `fechado`, `reaberto`. Mudança de estado só por procedure.
- **Reprocesso de lote** não reabre período por si: só reabre se mudar o resultado do período.

## 6. Limites

- A lista completa de tabelas de origem e as colunas finais das dimensões saem do esquema das fontes na task 15; esta task
  define **como** elas se comportam.
- `ctl.table_contract` só tem 5 tabelas semeadas (task 10); as de dinheiro entram quando forem carregadas.
- Fuso: o `UPDATED_AT` do Oracle foi tratado como hora de Brasília (o DDL do Oracle, F2.2, grava `created_at`/`updated_at` em `America/Sao_Paulo`; conferir também o que o gerador escreve, F2.1).
