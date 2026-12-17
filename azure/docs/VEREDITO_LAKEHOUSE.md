# Veredito do Lakehouse — Pedidos Perdidos (`azure-lakehouse`)

**Data:** 2026-12-11  
**Ambiente avaliado:** Databricks Free Edition `DEV` (`dbc-029603a1-3b9b`, catálogo `uber_eats`; `PRD` fora de escopo por decisão explícita do usuário)  
**Corte temporal (`cutoff_ts`):** `2026-11-12 23:59:59` (hora local `America/Sao_Paulo`)  
**Referência congelada:** [`azure/docs/REFERENCIA_CONGELADA_LAKEHOUSE.md`](REFERENCIA_CONGELADA_LAKEHOUSE.md) e [`azure/docs/MATRIZ_VEREDITO_LAKEHOUSE.md`](MATRIZ_VEREDITO_LAKEHOUSE.md)  
**Avaliação (`cliente-retencao`, regras da D11):**

> **Veredito: resolve** — todos os **9 critérios de aceite (A1 a A9)**, a conferência de contrato **C1**, os **13 casos de mesa** e as **38 conferências** de `uber_eats.ctl.conferencias` passaram com **0 divergências** em duas execuções consecutivas do Job `lakehouse_run_dsv` (a 2ª com *Full refresh all*).

---

## Resultado por critério (A1 a A9)

| Critério | Pergunta | Esperado (referência congelada) | Obtido no `DEV` (`uber_eats`) | Resultado |
|---|---|---|---|---|
| **A1** | P1 | 432.529 atendimentos encerrados; 0 chaves faltando/duplicadas; 0 diferenças de valor, horário e status | `A1_chaves_valor_horario_status = 0` divergências (`432.529` linhas em `gold.gold_atendimentos_perdidos`) | **PASS** |
| **A2** | P1, P2 | 520 grupos mês × cidade × causa (`IS NOT DISTINCT FROM`); pedida R$ 40.933.887,00; perdida R$ 4.075.390,70; diff R$ 0,00 | `A2_receita_mes_cidade_causa = 0` divergências (diferença R$ 0,00) | **PASS** |
| **A3** | P2 | 41.343 perdidos, 614 cascatas RN-34 e 6.074 entregas falhadas com causa e responsável exatos | `A3_causa_responsavel_cascata = 0` divergências (`perdidos_sem_causa_mapeada = 0`, `cascata_sem_causa_valida = 0`, `entrega_falhada_somente_retirados = 0`) | **PASS** |
| **A4** | P2 | 13 meses; controlável R$ 2.840.105,60 + cliente R$ 1.235.285,10 = total R$ 4.075.390,70; diff R$ 0,00 | `A4_controlavel_vs_cliente_mes = 0` divergências (diferença R$ 0,00) | **PASS** |
| **A5** | P3 | 390.160 `dentro`, 42.369 `fora`, 0 `sem_janela` (250 restaurantes / 400 janelas MongoDB) | `A5_posicao_janela = 0` divergências (`contagem_sem_janela_registrada = 0`) | **PASS** |
| **A6** | P4 | 3.055 linhas restaurante × mês; `p_valor_ano` e `acima_do_acaso_ano` idênticos ao `scipy` independente (Bonferroni `0,001 / 235`) | `A6_marca_binomial_bonferroni = 0` divergências (tol `<= 1e-9`); `A6_contagem_restaurantes_marcados = 0` (resultado válido) | **PASS** |
| **A7** | P5 | 3.987 rupturas `(restaurant_order_id, stock_item_id)` com saldo disponível, necessário e `minutos_ate_reposicao` (nulo = nulo) | `premissa_saldo_reconstruido = 0` divergências; `A7_rupturas_e_reposicao = 0` divergências (`3.987` linhas em `gold.gold_rupturas_estoque`) | **PASS** |
| **A8** | RN-18 | Amostra fixa de 42 entradas (6 categorias obrigatórias) na visão de intervalos `silver.silver_status_intervalos` | `A8_amostra_fixa_42_casos = 0` divergências (42/42 exatos com microssegundos) | **PASS** |
| **A9** | Idempotência | Hashes canônicos idênticos entre Execução 1 e Execução 2 (*Full refresh all*, sem dado novo) | **0 diferenças** bit a bit nas 3 tabelas Gold (hashes abaixo) | **PASS** |

### Hashes canônicos Gold (A9 — Execução 1 vs Execução 2 Full Refresh)

| Tabela Gold | Linhas | Hash Execução 1 | Hash Execução 2 (Full Refresh) |
|---|---:|---|---|
| `uber_eats.gold.gold_atendimentos_perdidos` | 432.529 | `838613292783294690:727782303117608982` | `838613292783294690:727782303117608982` |
| `uber_eats.gold.gold_restaurantes_perda_mensal` | 3.055 | `0f701367fb21c7fe5d36ca9cb951d7a73ea2ec16c719d52895ac0ef9e3dc8ed4` | `0f701367fb21c7fe5d36ca9cb951d7a73ea2ec16c719d52895ac0ef9e3dc8ed4` |
| `uber_eats.gold.gold_rupturas_estoque` | 3.987 | `a7593e15943c17336822be6ece47585d3442bfa8a88a0f1de83d427b34a8d28c` | `a7593e15943c17336822be6ece47585d3442bfa8a88a0f1de83d427b34a8d28c` |

---

## Conferências complementares (C1, Casos de Mesa e Grants)

- **C1 (Contrato ODCS `silver.odcs.yaml` vs `uber_eats.information_schema.columns`):** **0 divergências** de colunas, ordem e tipos físicos nas 11 tabelas Silver (`customer_id`, endereço, coordenadas, CNPJ, telefone e `menu_items` ausentes da Silver).
- **Casos de Mesa (`azure/lakehouse/cases/casos_de_mesa.yaml`):** **13/13** casos (`CM-01` a `CM-13`) conferidos contra `gold.gold_atendimentos_perdidos` e `gold.gold_rupturas_estoque`.
- **Grants (`SHOW GRANTS` em `uber_eats.{bronze,silver,gold}`):** registrados em `DEV` — somente o Service Principal `airbyte` (`a495a321-6f01-44d7-970c-6c878c12261d`) e o proprietário do catálogo possuem acesso no Databricks Free Edition; a limitação de não haver segundo usuário consumidor no Free Edition está registrada conforme Task 17 (`ac6`).
- **Acesso do Databricks ao MinIO:** nunca aberto (ADR 024 usa ingestão direta via Airbyte `destination-databricks:3.3.7` autenticado por OAuth M2M do Service Principal).

---

## Encerramento de sessão e próximos passos

- **Serviços locais em execução no Docker:** `postgres-ubereats`, `mongo-ubereats`, `minio-ubereats`, `airbyte-abctl-control-plane`, `abako-postgres`. (`oracle-ubereats` segue parado para liberar RAM; nenhum volume foi tocado.)
- **Custo em nuvem:** US$ 0,00 (Databricks Free Edition serverless; nenhuma conta Azure aberta nesta entrega).
- **Lembrete obrigatório:** retornar à janela do **`regeracao-f5`** (tasks 17–20 pausadas) e decidir se deseja parar o `airbyte-abctl-control-plane` e religar `oracle-ubereats`.
