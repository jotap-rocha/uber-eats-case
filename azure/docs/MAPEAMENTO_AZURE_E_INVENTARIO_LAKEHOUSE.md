# Mapeamento Azure ↔ Stack Executada e Inventário do Lakehouse (Task 04)

**Status:** concluído em 2026-12-06 após o fechamento do Gate 1 ([Task 03](PROVA_MINIO_AIRBYTE_LAKEHOUSE.md)).  
**Fontes:** [ADR 022](../../docs/adr/022-lakehouse-pedidos-perdidos-no-azure-databricks.md), [ADR 023](../../docs/adr/023-lakehouse-no-free-edition-com-landing-no-minio.md) e [ADR 024](../../docs/adr/024-ingestao-direta-no-databricks-via-airbyte.md).

---

## 1. Mapeamento do desenho de referência Azure para a stack executada (`ac1`)

O problema de negócio (pedidos perdidos: G1, G2 e G3), a arquitetura medalhão (Bronze → Silver → Gold), o motor (Lakeflow/DLT), a governança (Unity Catalog), o empacotamento (Databricks Asset Bundles em `azure/lakehouse/databricks.yml`) e as conferências A1 a A9 são idênticos ao desenho Azure. A execução usa o **Databricks Free Edition** (`DEV`, serverless, sem custo e sem cartão) e a ingestão direta pelo **`airbyte/destination-databricks`** ([ADR 024](../../docs/adr/024-ingestao-direta-no-databricks-via-airbyte.md), que revisou as decisões 2 e 3 da [ADR 023](../../docs/adr/023-lakehouse-no-free-edition-com-landing-no-minio.md)):

| Camada / Componente | Desenho de referência (Azure) | Stack executada no portfólio (ADR 023 + ADR 024) | Equivalência |
|---|---|---|---|
| **Landing / pouso bruto** | **ADLS Gen2**, container `landing` (JSONL do Airbyte) | Tabelas brutas em **`airbyte_internal`** no Unity Catalog (`_airbyte_data` como `STRING` JSON crua), gravadas por `airbyte/destination-databricks:3.3.7` *(bucket `lakehouse-landing` no MinIO validado apenas na prova local da Task 03)* | Equivalente no contrato de entrada da Bronze: JSON bruto sem inferência de tipos |
| **Compute e motor** | **Azure Databricks serverless** (Lakeflow / DLT + SQL Warehouse serverless) | **Databricks Free Edition** (`DEV`, serverless na AWS: Lakeflow + SQL Warehouse 2X-Small) | Mesmo motor (Spark Declarative Pipelines / Lakeflow e Databricks SQL) |
| **Acesso da Bronze à landing** | **External location** no Unity Catalog autenticada por **identidade gerenciada** (*Access Connector for Azure Databricks*) + `read_files` | Escrita autenticada por **Service Principal OAuth M2M** (`airbyte` / `a495a321-...`) sobre HTTPS `:443` (`https://dbc-029603a1-3b9b.cloud.databricks.com`) + leitura `STREAM(...)` com `from_json` e schema explícito | Substitui *External location* (que no Free Edition exige AWS IAM Role ARN ou conta R2 com cartão) sem expor portas locais |
| **Provisionamento (IaC)** | **Terraform** do workspace Azure Databricks, do *Access Connector* e do storage; DAB para pipeline e Job | **Terraform** não executado para o Lakehouse (Free Edition não tem suporte); **DAB** (`azure/lakehouse/databricks.yml`) mantido integralmente | Código de dados e orquestração (DAB) 100% exercitado; IaC de nuvem não aplicável |
| **Controle financeiro** | **Budget do Azure** (*Cost Management*) + teto operacional | **Budget do Azure** não se aplica: execução com **custo zero** (sem assinatura Azure nem cartão de crédito); controle operacional sobre a cota diária do Free Edition | Risco financeiro eliminado |

---

## 2. O que **não é exercitado** nesta execução (`ac3`)

Para total transparência técnica do portfólio, os seguintes elementos do desenho corporativo Azure **não são exercitados** na execução em Free Edition:

1. **Identidade gerenciada (*Managed Identity* / *Access Connector* da Azure):** no Free Edition não existe *Access Connector* nem *Storage Credential* apontando para ADLS Gen2; a autenticação de serviço exercitada é o **Service Principal OAuth M2M** do próprio Databricks.
2. **Terraform do workspace e de rede/storage do Lakehouse:** o Databricks Free Edition é pré-provisionado pela Databricks e não suporta criação de workspace por Terraform (o Terraform da Azure segue exercitado normalmente nas trilhas de Warehouse e Kappa).
3. **Cota de vCPU da assinatura Azure:** substituída pela gestão da **cota diária de compute serverless do Free Edition** (1 pipeline ativo por tipo, até 5 tarefas simultâneas de Job, SQL Warehouse 2X-Small).
4. **Budget do Azure (*Azure Cost Management*):** como toda a stack do Lakehouse roda a custo zero sem conta paga, não há alerta de faturamento associado a este módulo.
5. **External Location + Auto Loader (`read_files`) sobre object storage em nuvem:** como o Unity Catalog do Free Edition exige IAM Role da AWS para `s3://` (e R2 exigiria cadastro de cartão), a Bronze consome o stream bruto da tabela Delta em `airbyte_internal` aplicando schema explícito via `from_json`.

---

## 3. Inventário de ativos: próprio do Lakehouse vs compartilhado / produção local (`ac2`)

> **Regra de ouro:** todo ativo da tabela de **produção local / compartilhado** obedece à invariante **"nunca apagar sem confirmação"** (nada de `DROP`, `TRUNCATE`, `docker compose down -v`, `docker volume rm` ou remoção de bucket/contêiner).

### 3.1 Ativos próprios do Lakehouse (escopo deste projeto)

| Ativo | Onde vive | Finalidade | Pode recriar / limpar? |
|---|---|---|---|
| Catálogo **`uber_eats_tst`** (`airbyte_raw`, `airbyte_internal`) | Databricks `DEV` | Catálogo isolado da prova (Gate 1 / Task 03) e ensaios | Sim, sob confirmação |
| Schemas medalhão do novo Lakehouse no catálogo **`uber_eats`** | Databricks `DEV` | Bronze, Silver, Gold (`g1`, `g2`, `g3`) e `ctl` do pipeline de pedidos perdidos | Sim, recriáveis a partir da landing |
| Bundle DAB (`azure/lakehouse/databricks.yml`), pipeline Lakeflow e Job **`lakehouse_run`** | Repositório + Databricks `DEV` | Orquestração de 2 tarefas (pipeline + conferências), disparo exclusivamente manual | Sim (`bundle deploy` no `dsv`) |
| Destinos Airbyte **`dst-databricks-lakehouse-tst`** / **`dst-databricks-lakehouse`** e fonte **`src-mongo-perfil`** | Airbyte local (`abctl`) | Ingestão Postgres CDC + MongoDB Full Refresh para o Databricks `DEV` | Sim, idempotentes via API |
| Bucket **`lakehouse-landing`** + usuários `lakehouse-airbyte-writer` e `lakehouse-databricks-reader` | `minio-ubereats` (local) + `.cache/minio_lakehouse_keys.env` | Artefato da prova local de JSONL do Gate 1 (Task 03) | Sim, isolado do legado |
| Referência congelada local (`.cache/lakehouse_reference_2026-11-12/`) | Disco local (fora do git) | CSVs de agregados/chaves e `manifest.json` da Task 05 | Sim, reexportável em somente leitura |

### 3.2 Ativos compartilhados e de produção local (**nunca apagar sem confirmação**)

| Ativo | Onde vive | Papel | Regra de proteção |
|---|---|---|---|
| Contêiner **`postgres-ubereats`** (`ubereats_db`) | Docker local | Fonte relacional de produção local (pedidos, itens, transições, entregas, estoque) + slot `ab_pedido_slot` | Somente leitura (`REPEATABLE READ, READ ONLY`); **nunca apagar sem confirmação** |
| Contêiner **`mongo-ubereats`** (`ubereats.restaurant_profiles`) | Docker local | Fonte documental de produção local (250 perfis / 400 janelas, replica set `rs0`) | Somente leitura; **nunca apagar sem confirmação** |
| Contêiner **`oracle-ubereats`** | Docker local | Fonte de pessoas (fora do escopo do Lakehouse; usada pelo Warehouse/Kappa) | Intocado pelo Lakehouse; **nunca apagar sem confirmação** |
| Contêiner **`minio-ubereats`**, volume **`minio_data`** e bucket **`uber-eats`** | Docker local | Storage de produção local e dados históricos da v1 | Intocados (`docker-compose.yml` inalterado); **nunca apagar sem confirmação** |
| Fonte Airbyte **`src-pg-pedido`** (`ab_pedido_slot`, `ab_pedido_pub`) e objetos do Warehouse | Airbyte local | Compartilhada com o projeto `azure-warehouse` | Não remover o slot nem alterar conexões do Warehouse; **nunca apagar sem confirmação** |
| Pasta **`shared/pipeline/`** e `databricks.yml` da raiz | Repositório git | Pipeline legado da primeira versão (congelado) | Não editar e não importar |
| Service Principal **`airbyte`** (`a495a321-...`) e objetos da v1 em `uber_eats` | Databricks `DEV` | Identidade de serviço no workspace `DEV` | Não revogar nem sobrescrever tabelas legadas sem confirmação |
