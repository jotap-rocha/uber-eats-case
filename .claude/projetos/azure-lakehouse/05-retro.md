# azure-lakehouse — Retrospectiva de Ship

**Ship em:** 2026-12-11  
**Branch:** `chore/lakehouse-harness-define`  
**Ambiente avaliado:** Databricks Free Edition `DEV` (`uber_eats`; `PRD` mantido fora de escopo por decisão do usuário)  
**Veredito (`cliente-retencao`):** **resolve** ([`azure/docs/VEREDITO_LAKEHOUSE.md`](../../../azure/docs/VEREDITO_LAKEHOUSE.md))

---

## Métricas de entrega

| Métrica | Valor |
|---|---|
| Tasks entregues | **18 / 18** (`01` a `18` `done`) |
| Critérios de aceite atendidos (`evidence_gate`) | **100% (87 / 87)** |
| Conferências no Databricks `DEV` (`uber_eats.ctl.conferencias`) | **38 / 38 PASS** (Execução 1 e Execução 2 Full Refresh) |
| Contrato ODCS (`C1`) | **0 divergências** nas 11 tabelas Silver |
| Casos de mesa independentes (`CM-01`..`CM-13`) | **13 / 13** conferidos |
| Idempotência (`A9` — Run 1 vs Run 2 Full Refresh) | **0 diferenças** bit a bit nas 3 tabelas Gold |
| Suíte local (`pytest azure/lakehouse/tests`) | **69 passed** (`ruff` e `gitleaks` limpos) |
| Custo em nuvem | **US$ 0,00** (Databricks Free Edition serverless; nenhuma conta Azure aberta) |

---

## O que funcionou bem

- **Referência congelada em transação única (`REPEATABLE READ, READ ONLY`) + 13 casos de mesa à mão:** permitiram validação determinística linha a linha (`R$ 0,00` em A2 e A4; `0` divergências em A1–A8) sem depender de re-consulta ao banco vivo.
- **TDD + `evidence_gate` por critério antes de cada commit:** manteve commits atômicos e impediu regressões entre Bronze, Silver, Gold e bundle DABs.
- **Gate 1 (ADR 024) e Gate 2 (prova vertical):** desbloquearam cedo as restrições reais do Databricks Free Edition (External Location exige AWS IAM Role ARN → adoção do `airbyte/destination-databricks:3.3.7` com Service Principal OAuth M2M) e validaram o fluxo ponta a ponta antes de escalar para os 11 conjuntos.
- **Otimização sweep-line O(N log N) em G3 (`gold_rupturas_estoque`):** reduziu o cálculo de saldo físico + comprometido sobre ~2M de transições e ~1,94M de movimentos para execução rápida no serverless.
- **Módulo independente `scipy` (`binomial_reference.py`) separado da Gold (`binomial_gold.py` em `math.lgamma`):** validou exatamente o teste binomial com Bonferroni (`tol <= 1e-9`) sem exigir `scipy` no cluster serverless.

---

## O que melhorar

- **Inspeção de formato JSON e sintaxe SDP antes do primeiro deploy:** pequenos ajustes de dialeto Databricks (ex.: `CREATE TEMPORARY VIEW` sem `STREAMING`, `TBLPROPERTIES ('delta.feature.timestampNtz' = 'supported')`, `glob: /**` em vez de `/*.sql`, e `IDENTIFIER(:catalog || ...)` no `sql_task`) exigiram re-deploys rápidos que podem virar checklist pré-deploy em projetos futuros.
- **Upload de CSVs grandes para Volume UC:** comprimir com `gzip` antes do `PUT` (41 MB → 6,6 MB) acelerou muito a carga de referência (`read_files` lê `.csv.gz` nativamente).

---

## Armadilhas encontradas (para o próximo projeto)

- **Databricks Free Edition + `s3://` External Location:** exige AWS IAM Role ARN (não aceita MinIO custom endpoint); usar `airbyte/destination-databricks` com Service Principal OAuth M2M (ADR 024).
- **Avast Web Shield + JVM do conector Airbyte:** interceptação SSL local causou `PKIX path building failed`; resolvido injetando a CA local na imagem e importando via `ctr -n k8s.io images import` no `kind`.
- **MongoDB `source-mongodb-v2` em CDC ocioso:** trava no oplog quando não há escrita ativa; usar `Full Refresh | Append` + `AUTO CDC INTO` (SCD1) na Silver.
- **Pipeline existente não muda de catálogo no Unity Catalog:** `Can not move tables across arclight catalogs` — ao migrar de `uber_eats_tst` para `uber_eats`, é preciso deletar e recriar o pipeline.
- **Mudança de `STREAMING_TABLE` → `MATERIALIZED_VIEW`:** o Lakeflow exige `DROP TABLE` da tabela derivada antes de recriá-la como `MATERIALIZED_VIEW`.
- **Precisão temporal (microssegundos) em A7 e A8:** `UNIX_TIMESTAMP` trunca segundos inteiros (causando diff de 0,01 min); usar `UNIX_MICROS(...) / 60000000.0` e preservar `.US` na amostra fixa A8.
- **Retries de snapshot do Airbyte:** geraram 2.871 linhas duplicadas em `restaurant_order_status_transitions`; deduplicação determinística por PK (`QUALIFY ROW_NUMBER() = 1`) na Silver manteve `rows = pk = bronze_pk` sem relaxar a guarda bloqueante de `DELETE`.
- **Full refresh no Job com override de parâmetros:** a UI do Databricks bloqueia `Trigger a full refresh` quando há parâmetros de override na janela do Job; remover os overrides (usando os defaults da task SQL) ou disparar direto no pipeline libera o Full refresh.

---

## ADRs desta implementação

- [ADR 022](../../../docs/adr/022-lakehouse-pedidos-perdidos-no-azure-databricks.md): escopo de negócio (pedidos perdidos) e desenho Azure Databricks.
- [ADR 023](../../../docs/adr/023-lakehouse-no-free-edition-com-landing-no-minio.md): execução sem custo no Databricks Free Edition serverless.
- [ADR 024](../../../docs/adr/024-ingestao-direta-no-databricks-via-airbyte.md): ingestão direta via `airbyte/destination-databricks:3.3.7` com Service Principal OAuth M2M.

---

## Harness — o que aprendemos

- **Freio mecânico de disparo (`test_job_freio` + política humana):** funcionou perfeitamente — nenhum sync do Airbyte nem Job/pipeline do Databricks foi disparado sem ação do usuário, e nenhum dado real/PII vazou nos logs ou evidências (`test_evidence_has_no_personal_data` verde).
- **Drift de contexto (`check_context_drift.py`):** reportou serviços/variáveis de outros fluxos do repo e 31 commits desde a última edição do `CLAUDE.md`; `CONTEXT.md`, `STATUS.md`, `tasks/README.md` e `04-tasks-index.md` foram sincronizados no ship.
- **Candidato a melhoria do harness:** incluir no `test_bundle.py` checagem estática de `glob: /**` (proibir `/*.sql` simples) e no `test_silver_sql.py` proibir `CREATE TEMPORARY STREAMING VIEW`, capturando esses erros de dialeto SDP ainda no teste local.
