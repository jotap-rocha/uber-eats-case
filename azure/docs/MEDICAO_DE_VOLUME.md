# Medição de volume do histórico (azure-warehouse, task 08)

**Gerado em 2026-11-21**, só por leitura, com o **simulador desligado** (bancos locais são tratados como produção).
O relatório traz apenas contagens, tamanhos e médias: nenhum registro cru. Para regerar:
`PYTHONPATH=azure/src python -m warehouse_tools.volume_report --write azure/docs/MEDICAO_DE_VOLUME.md`.

## Por tabela

| Banco | Tabela | Linhas | Tamanho no banco (MB) | JSON médio (bytes) | JSONL estimado (MB, com envelope) |
|---|---|---:|---:|---:|---:|
| Postgres | `payment_components` | 2,547,489 | 452.0 | 190 | 1,069.8 |
| Postgres | `order_status_transitions` | 2,324,296 | 292.5 | 208 | 1,015.2 |
| Postgres | `restaurant_order_status_transitions` | 2,069,587 | 261.7 | 217 | 922.7 |
| Postgres | `stock_movements` | 1,942,388 | 333.2 | 204 | 841.3 |
| Postgres | `order_items` | 1,073,373 | 132.4 | 190 | 450.2 |
| Postgres | `payment_attempts` | 435,622 | 63.9 | 271 | 216.3 |
| Postgres | `restaurant_orders` | 432,571 | 80.2 | 341 | 244.0 |
| Postgres | `checkouts` | 400,955 | 31.7 | 96 | 132.5 |
| Postgres | `payments` | 400,743 | 90.4 | 302 | 211.1 |
| Postgres | `deliveries` | 400,743 | 87.4 | 370 | 236.8 |
| Postgres | `orders` | 400,743 | 78.1 | 250 | 191.2 |
| Postgres | `receipts` | 400,743 | 28.6 | 101 | 134.2 |
| Postgres | `restaurant_payouts` | 397,276 | 43.4 | 222 | 178.7 |
| Postgres | `driver_assignments` | 381,760 | 64.2 | 280 | 193.1 |
| Postgres | `driver_payouts` | 368,609 | 40.6 | 208 | 161.2 |
| Postgres | `refund_components` | 275,863 | 25.2 | 133 | 100.7 |
| Postgres | `driver_ratings` | 182,647 | 19.4 | 175 | 74.0 |
| Postgres | `restaurant_ratings` | 156,742 | 16.6 | 186 | 65.1 |
| Postgres | `shifts` | 116,252 | 16.2 | 265 | 57.1 |
| Postgres | `tips` | 97,336 | 8.5 | 131 | 35.4 |
| Postgres | `refunds` | 56,392 | 9.4 | 237 | 26.2 |
| Postgres | `incident_items` | 37,388 | 4.8 | 118 | 13.1 |
| Postgres | `incidents` | 29,237 | 6.1 | 361 | 17.0 |
| Postgres | `product_recipes` | 5,091 | 0.7 | 142 | 1.9 |
| Postgres | `stock_items` | 3,870 | 1.3 | 205 | 1.7 |
| Postgres | `products` | 2,850 | 0.5 | 296 | 1.5 |
| Postgres | `restaurants` | 250 | 0.1 | 346 | 0.1 |
| Postgres | `cities` | 5 | 0.0 | 142 | 0.0 |
| Oracle | `CUSTOMERS` | 20,000 | 5.0 | 551 | 15.3 |
| Oracle | `DRIVERS` | 1,500 | 0.3 | 480 | 1.0 |
| Oracle | `CITIES` | 5 | 0.1 | 142 | 0.0 |

Tamanho no banco: Postgres = tabela + índices + TOAST (`pg_total_relation_size`); Oracle = só o segmento da tabela (sem índices nem LOB).

**Total estimado do JSONL da carga inicial:** 6,608.4 MB (6.45 GB).

## Horas de DW100c da carga inicial (estimativa)

| Cenário | Horas de pool | Custo (US$) | Cabe no teto de US$ 20? |
|---|---:|---:|---|
| Otimista | 1.07 | 1.29 | sim, sob as premissas |
| Conservador | 2.79 | 3.35 | sim, sob as premissas |

Horas = volume / taxa de carga + 3 cargas x horas fixas (ligar, procedures, pausar). Preço: US$ 1.2/h
(a reconfirmar antes do `apply`; o pool cobra por hora ativa).

**Ponto de equilíbrio:**
- Cenário otimista: o teto de US$ 20 estoura se a taxa real de carga ficar abaixo de **0.41 GB/h** (as premissas acima são chutes; o teste do Synapse mede a taxa real).
- Cenário conservador: o teto de US$ 20 estoura se a taxa real de carga ficar abaixo de **0.43 GB/h** (as premissas acima são chutes; o teste do Synapse mede a taxa real).

## Premissas (a substituir por medidas)

- **Taxa de carga (premissa):** otimista 20 GB/h e conservador 5 GB/h de `COPY INTO`
  no DW100c. Não há medida disponível sem a conta: o **teste do Synapse** (D19, task 18) mede a taxa real e este relatório deve ser recalculado.
- **Horas fixas por carga (premissa):** 0.25 h (otimista) e 0.5 h (conservador).
- **Envelope do Airbyte (premissa):** +250 bytes por registro (metadados e campos CDC). A prova local do
  Airbyte (task 09) mede o tamanho real.
- **JSON médio:** média do tamanho do registro serializado em JSON sobre as primeiras 2000 linhas físicas de cada tabela (`LIMIT` sem `ORDER BY`: tende ao início do histórico, viés conhecido).
- A coleta tem `statement_timeout` de 10 min no Postgres; no Oracle, interromper o `docker exec` não garante parar o `sqlplus` dentro do container.
- Só a carga **inicial** pesa; as cargas seguintes são incrementais (CDC) e entram como horas fixas.
- O tamanho na `stg` pode diferir do JSONL (tipo `NVARCHAR` ocupa 2 bytes por caractere): conferir no teste do Synapse.

<!-- volume:inicio -->
```json
{
  "generated_at": "2026-11-21",
  "postgres": [
    {
      "name": "payment_components",
      "rows": 2547489,
      "db_bytes": 473956352,
      "json_bytes_avg": 190.3515
    },
    {
      "name": "stock_movements",
      "rows": 1942388,
      "db_bytes": 349396992,
      "json_bytes_avg": 204.1395
    },
    {
      "name": "order_status_transitions",
      "rows": 2324296,
      "db_bytes": 306667520,
      "json_bytes_avg": 208.0115
    },
    {
      "name": "restaurant_order_status_transitions",
      "rows": 2069587,
      "db_bytes": 274448384,
      "json_bytes_avg": 217.481
    },
    {
      "name": "order_items",
      "rows": 1073373,
      "db_bytes": 138797056,
      "json_bytes_avg": 189.817
    },
    {
      "name": "payments",
      "rows": 400743,
      "db_bytes": 94765056,
      "json_bytes_avg": 302.4455
    },
    {
      "name": "deliveries",
      "rows": 400743,
      "db_bytes": 91660288,
      "json_bytes_avg": 369.5515
    },
    {
      "name": "restaurant_orders",
      "rows": 432571,
      "db_bytes": 84107264,
      "json_bytes_avg": 341.4715
    },
    {
      "name": "orders",
      "rows": 400743,
      "db_bytes": 81895424,
      "json_bytes_avg": 250.1645
    },
    {
      "name": "driver_assignments",
      "rows": 381760,
      "db_bytes": 67313664,
      "json_bytes_avg": 280.25
    },
    {
      "name": "payment_attempts",
      "rows": 435622,
      "db_bytes": 67043328,
      "json_bytes_avg": 270.539
    },
    {
      "name": "restaurant_payouts",
      "rows": 397276,
      "db_bytes": 45547520,
      "json_bytes_avg": 221.779
    },
    {
      "name": "driver_payouts",
      "rows": 368609,
      "db_bytes": 42606592,
      "json_bytes_avg": 208.4445
    },
    {
      "name": "checkouts",
      "rows": 400955,
      "db_bytes": 33218560,
      "json_bytes_avg": 96.45
    },
    {
      "name": "receipts",
      "rows": 400743,
      "db_bytes": 29966336,
      "json_bytes_avg": 101.2295
    },
    {
      "name": "refund_components",
      "rows": 275863,
      "db_bytes": 26402816,
      "json_bytes_avg": 132.8735
    },
    {
      "name": "driver_ratings",
      "rows": 182647,
      "db_bytes": 20316160,
      "json_bytes_avg": 174.6085
    },
    {
      "name": "restaurant_ratings",
      "rows": 156742,
      "db_bytes": 17424384,
      "json_bytes_avg": 185.838
    },
    {
      "name": "shifts",
      "rows": 116252,
      "db_bytes": 16941056,
      "json_bytes_avg": 265.247
    },
    {
      "name": "refunds",
      "rows": 56392,
      "db_bytes": 9871360,
      "json_bytes_avg": 236.744
    },
    {
      "name": "tips",
      "rows": 97336,
      "db_bytes": 8880128,
      "json_bytes_avg": 131.3635
    },
    {
      "name": "incidents",
      "rows": 29237,
      "db_bytes": 6381568,
      "json_bytes_avg": 360.9535
    },
    {
      "name": "incident_items",
      "rows": 37388,
      "db_bytes": 5005312,
      "json_bytes_avg": 117.717
    },
    {
      "name": "stock_items",
      "rows": 3870,
      "db_bytes": 1368064,
      "json_bytes_avg": 205.4175
    },
    {
      "name": "product_recipes",
      "rows": 5091,
      "db_bytes": 688128,
      "json_bytes_avg": 141.5285
    },
    {
      "name": "products",
      "rows": 2850,
      "db_bytes": 483328,
      "json_bytes_avg": 296.4295
    },
    {
      "name": "restaurants",
      "rows": 250,
      "db_bytes": 106496,
      "json_bytes_avg": 346.428
    },
    {
      "name": "cities",
      "rows": 5,
      "db_bytes": 24576,
      "json_bytes_avg": 142.4
    }
  ],
  "oracle": [
    {
      "name": "CITIES",
      "rows": 5,
      "db_bytes": 65536,
      "json_bytes_avg": 142.0
    },
    {
      "name": "CUSTOMERS",
      "rows": 20000,
      "db_bytes": 5242880,
      "json_bytes_avg": 551.0
    },
    {
      "name": "DRIVERS",
      "rows": 1500,
      "db_bytes": 327680,
      "json_bytes_avg": 480.0
    }
  ],
  "estimate": {
    "total_jsonl_bytes": 6929411410,
    "hourly_price_usd": 1.2,
    "budget_usd": 20,
    "otimista": {
      "hours": 1.07,
      "cost_usd": 1.29,
      "fits_budget": true
    },
    "conservador": {
      "hours": 2.79,
      "cost_usd": 3.35,
      "fits_budget": true
    }
  }
}
```
<!-- volume:fim -->
