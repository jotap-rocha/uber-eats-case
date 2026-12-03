# Referência congelada do Lakehouse (azure-lakehouse — Task 05)

**Executado em:** 2026-12-03T00:36:09Z (somente leitura, transação única `REPEATABLE READ, READ ONLY`, simulador e Airbyte desligados).  
**Corte (`cutoff_ts`):** `2026-11-12 23:59:59` (hora local de Brasília, aplicado sobre o instante terminal de negócio).  
**Consultas:** [`azure/matrix/lakehouse_reference.sql`](../matrix/lakehouse_reference.sql) (`sha256: 114d03c4d0aac3f804390b4e8eaac098775a6d907668fcf7802a00f08b1fec4e`).  
**Exportador:** [`azure/lakehouse/src/reference_export.py`](../lakehouse/src/reference_export.py) (`sha256: 23cbb26f76544715b2748c54cb7f95c2747506a1d449c38a5e5118826f711dba`, base commit `6b6a9d6cda4a613b3940827d04db843c4e655574`).  
**Saída local (fora do git):** `.cache/lakehouse_reference_2026-11-12/` (CSVs + `manifest.json`, para envio pelo usuário ao Volume do Databricks `DEV`).

> **Nota de privacidade e governança:** este relatório registra **apenas contagens, agregados e hashes**. Nenhum `customer_id`, `driver_id`, endereço ou registro cru foi exportado ou incluído.

---

## 1. Contagens e totais congelados (`ac5`)

| Indicador | Valor |
|---|---|
| Total de atendimentos na origem (`restaurant_orders`) | 432.571 |
| Encerrados até `cutoff_ts` (entram em G1) | 432.529 |
| Excluídos (em andamento ou após `cutoff_ts`) | 42 |
| Concretizados (`picked_up` + `delivered`) | 391.186 |
| Perdidos (total) | 41.343 |
| Perdidos por cascata (`other_restaurant_dropped`, RN-34) | 614 |
| Perdidos por entrega falhada (`undelivered`) | 6.074 |
| Rejeitados por falta de estoque (`out_of_stock`) | 2.660 |
| Linhas de ruptura reconstruídas em G3 (`(atendimento, stock_item_id)`) | 3.987 |
| Receita pedida total (R$) | 40.933.887,00 |
| Receita perdida total (R$) | 4.075.390,70 |
| Perda controlável — restaurante + plataforma (R$) | 2.840.105,60 |
| Perda do cliente (R$) | 1.235.285,10 |
| Checagem A4 (`perdida_total - (controlavel + cliente)`) | 0,00 |
| Posição na janela (A5, MongoDB `restaurant_profiles` — 250 restaurantes / 400 janelas) | `dentro`: 390.160 · `fora`: 42.369 · `sem_janela`: 0 |

### Arquivos gerados no manifesto local

| Arquivo | Linhas | SHA-256 (prefixo) |
|---|---:|---|
| `g1_atendimentos.csv` | 432.529 | `9523c0cfe72b...` |
| `a5_posicao_janela.csv` | 432.529 | `09c29c83f41f...` |
| `g3_rupturas.csv` | 3.987 | `bb97e33a822e...` |
| `g2_restaurantes_mes.csv` | 3.055 | `3a53eee8cc12...` |
| `a2_receita_mes_cidade_causa.csv` | 520 | `9a5fce5c5040...` |
| `mongo_service_windows.csv` | 400 | `587cd59f4cb4...` |
| `a4_perda_controlavel_mes.csv` | 13 | `a60deccf40ac...` |
| `a8_status_intervalos_resumo.csv` | 1 | `370dba90bce4...` |
| `contagens_resumo.csv` | 1 | `c9d62239f816...` |

---

## 2. Pendência "o simulador executa `DELETE`?" (`ac6`)

**Fonte lida (somente leitura):** [`tasks/azure-warehouse/06-confirmar-delete-simulador.md`](../../tasks/azure-warehouse/06-confirmar-delete-simulador.md) e [`azure/docs/PROVA_LOCAL_AIRBYTE.md`](PROVA_LOCAL_AIRBYTE.md) (verificado em 2026-11-21).

- **Conclusão:** **não.** A varredura de código em `shared/gen/simulator/**/*.py`, `shared/gen/unified/uber-eats.json.template`, `shared/gen/checks`, `shared/gen/reference` e `setup-configs.ps1` encontrou **zero** ocorrências de `DELETE`, `TRUNCATE`, `DROP TABLE` ou `.delete(`. O teste `azure/tests/test_simulator_deletes.py` vigia o código e falha se surgir qualquer operação de exclusão.
- **Limite conhecido:** a garantia vale para o simulador e o gerador; exclusões manuais diretas na origem (ex.: por DBA) não são prevenidas por esse teste.
- **Efeito no Lakehouse:** mantém-se a regra do PRD — nenhum `d` é aplicado na v1; qualquer `d` em tabela de histórico (`restaurant_order_status_transitions`, `stock_movements`, `order_items`) derruba a execução (`expect_or_fail`), e nos demais conjuntos vai para `ctl.deletes_ignorados`.
