# 024 — Ingestão direta no Databricks Free Edition via Airbyte (`destination-databricks`)

**Status:** Aceita  
**Data:** 2026-12-06  
**Autores:** time  
**Revisa:** as decisões 2 e 3 da [ADR 023](023-lakehouse-no-free-edition-com-landing-no-minio.md) (landing no MinIO lida por *external location* do Unity Catalog)

---

## Contexto

A [ADR 023](023-lakehouse-no-free-edition-com-landing-no-minio.md) escolheu o MinIO local como landing do Lakehouse no Databricks Free Edition, condicionada ao **Gate 1 (Task 03 — prova do MinIO e do Airbyte)**. Ao executar o Gate 1 em 2026-12-06:

1. **MinIO + Airbyte (`destination-s3`) funcionaram localmente:** o bucket `lakehouse-landing` com chaves restritas (`lakehouse-airbyte-writer` e `lakehouse-databricks-reader`) recebeu com sucesso os JSONL.gz de `cities` (Postgres CDC) e `restaurant_profiles` (MongoDB).
2. **A *external location* no Databricks Free Edition (AWS) bloqueou o MinIO:** o Unity Catalog em AWS exige **AWS IAM Role ARN** para caminhos `s3://` (sem opção de Access Key/Secret Key nem endpoint S3 customizado) e **R2 API Token + Account ID** para `r2://`. Na primeira versão do projeto, o Databricks nunca leu o MinIO por *external location*: quem lia o MinIO e o Postgres era o Airbyte local, entregando no workspace pelo conector `airbyte/destination-databricks`.
3. **Avaliação das reservas da ADR 023 (`ac6`):** Cloudflare R2 e Amazon S3 exigiriam abertura de conta externa com cadastro de cartão de crédito, o que o dono do projeto descartou para manter atrito e risco financeiro zero.
4. **Conector já disponível no ambiente:** o Airbyte local (`abctl`) já possui `airbyte/destination-databricks:3.3.7` (Destinations V2) configurado com OAuth Service Principal apontando para o SQL Warehouse 2X-Small do workspace `DEV`. O Destinations V2 grava a tabela bruta em `airbyte_internal` (com `_airbyte_raw_id`, `_airbyte_extracted_at`, `_airbyte_meta` e `_airbyte_data` como JSON texto sem inferência) além da tabela do schema de destino.

## Decisão

1. **A ingestão do Lakehouse passa a usar `airbyte/destination-databricks` direto do Airbyte local para o Databricks Free Edition (`DEV`),** substituindo a landing no MinIO e a *external location* das decisões 2 e 3 da ADR 023.
2. **Catálogos e isolamento:**
   - **Prova / ensaio (Gate 1 e Gate 2 inicial):** catálogo **`uber_eats_tst`**, com schema próprio do Airbyte (`airbyte_raw` + `airbyte_internal`).
   - **Desenvolvimento do pipeline no `DEV`:** catálogo **`uber_eats`**, usando schemas próprios da nova arquitetura medalhão (conferidos por leitura antes de criar para não colidir com objetos legados da v1).
3. **Bronze fiel à fonte sem inferência:** a camada Bronze do Lakeflow lê a tabela bruta de `airbyte_internal` (`_airbyte_data` em `STRING`) via `from_json` com **schema explícito**, convertendo campos monetários (`unit_price`, `total_amount`) de `STRING` para `DECIMAL(12,2)` com `expect_or_fail` e materializando o contrato canônico `cdc_*` (`cdc_operation`, `cdc_commit_ts`, `cdc_sequence`, `cdc_source_system`). Nenhum campo monetário passa por `DOUBLE`.
4. **Modo de sync do MongoDB (`restaurant_profiles`):** como a coleção é estática (RN-41) e o conector `source-mongodb-v2` em modo `incremental` (CDC) aguarda eventos no change stream indefinidamente em banco ocioso (comprovado no Job 43 do Gate 1), `restaurant_profiles` usa **`Full Refresh | Append`** (ou `Full Refresh | Overwrite`), alinhado ao Warehouse. Os 10 conjuntos do Postgres usam **CDC incremental** (`pgoutput` com `heartbeat_action_query`).
5. **Certificado TLS local (Avast Web Shield):** como o Web Shield re-assina conexões HTTPS de saída, a imagem local `airbyte/destination-databricks:3.3.7` no cluster `kind` importa a raiz pública do Avast no `cacerts` da JVM (complementando o `start-airbyte.ps1`).
6. **Mapeamento atualizado entre o desenho Azure e a execução:**

   | Desenho (Azure) | Executado |
   |---|---|
   | ADLS Gen2 (`landing`) + *External location* (Managed Identity) + `read_files` | Tabelas brutas `airbyte_internal` no Unity Catalog gravadas por `airbyte/destination-databricks` (OAuth Service Principal) + `STREAM(...)` com `from_json` explícito |
   | Azure Databricks serverless | Databricks Free Edition (serverless, AWS) |
   | Terraform do workspace e do access connector | não executado (Free Edition não tem suporte) |
   | Budget do Azure | não se aplica (custo zero, sem cartão cadastrado) |

   Permanecem inalterados: Lakeflow, Unity Catalog, Job de duas tarefas, DAB (`azure/lakehouse/databricks.yml`), contrato `cdc_*`, contrato ODCS da Silver, G1–G3, conferências A1–A9, casos de mesa e cota do Free Edition.

## Consequências

### Positivas

- **Elimina a exposição da máquina/rede doméstica à internet:** o Airbyte abre conexão HTTPS de saída (`:443`) para o Databricks; nenhuma porta local precisa ser aberta.
- **Zero conta externa e zero cartão de crédito:** aproveita 100% o workspace `DEV` já existente.
- **Preserva o contrato da Bronze e a precisão decimal:** `_airbyte_data` em `airbyte_internal` entrega o JSON cru em texto, permitindo parsing explícito idêntico ao que `read_files` faria sobre JSONL.
- **Fornece segundo principal real no Unity Catalog:** o Service Principal OAuth do Airbyte existe ao lado do usuário humano, auxiliando nos testes de *grants* (história 39).

### Negativas / Tradeoffs

- **Não exercita *External Location* nem Auto Loader (`read_files` sobre object storage):** essa diferença passa a constar explicitamente no documento de mapeamento do portfólio (Task 04).
- **Consumo do SQL Warehouse 2X-Small durante o sync do Airbyte:** o `destination-databricks` usa o SQL Warehouse para carregar os lotes, entrando na cota diária do Free Edition (exige sync em fatias controladas pelo usuário).
