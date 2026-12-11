---
# Pergunta que responde: "como o Lakehouse (desenho Azure, executado no Databricks Free Edition com ingestão via Airbyte destination-databricks) deve ser escrito, executado e conferido?"
# Quem lê: `databricks-pipeline-architect`, `databricks-platform-engineer`, `data-contracts-engineer`, qualquer agente que edite o Lakehouse; o `revisor-codigo`.
# Fonte: PRD azure-lakehouse (.claude/projetos/azure-lakehouse/02-prd.md), ADRs 014, 015, 022, 023 e 024, CLAUDE.md (invariantes).
paths:
  - "azure/lakehouse/**"
  - "azure/matrix/lakehouse_*"
  - "azure/docs/MATRIZ_VEREDITO_LAKEHOUSE.md"
---

# Lakehouse (Free Edition + Airbyte destination-databricks)

Valem os invariantes de custo, ambiente e dados do `CLAUDE.md`. Aqui ficam só as regras que o agente esquece ao editar.

## Onde mora o quê

- Código em **`azure/lakehouse/`** (bundle próprio `databricks.yml`, pipeline Lakeflow, conferências, contrato ODCS). O `databricks.yml` da raiz
  **não** é alterado. **`shared/pipeline/` está congelada**: não editar, não importar (modelo antigo).
- O desenho é Azure; a execução é o **Databricks Free Edition** (`DEV`), com ingestão direta pelo **`airbyte/destination-databricks`** (ADR 024, que revisou o MinIO da ADR 023 após o Gate 1). **Não há Terraform nem workspace Azure** para o Lakehouse.

## Landing (Airbyte → Databricks, ADR 024)

- Catálogo de prova/ensaio: **`uber_eats_tst`** (schema próprio do Airbyte + `airbyte_internal`). Catálogo de desenvolvimento do pipeline: **`uber_eats`** (conferir schemas existentes por leitura antes de criar para não colidir com a v1).
- O contêiner `minio-ubereats`, o volume `minio_data` e o bucket `uber-eats` seguem intocados como produção local; nenhuma porta local precisa ser exposta à internet.
- `restaurant_profiles` (MongoDB, estático) usa `Full Refresh | Append` (CDC trava em banco ocioso); os 10 conjuntos do Postgres usam CDC (`pgoutput` + heartbeat).

## Pipeline (Lakeflow, serverless do Free Edition)

- **Bronze fiel à fonte:** leitura da tabela bruta `airbyte_internal` (`_airbyte_data` em `STRING`) via `from_json` com **schema explícito**, sem inferência. Campos monetários (`unit_price`, `total_amount`) lidos como
  **texto** e convertidos para `DECIMAL(12,2)` no primeiro passo, com `expect_or_fail` se um valor não nulo virar nulo.
  Nunca `DOUBLE`.
- **Contrato `cdc_*`** (`cdc_operation`, `cdc_commit_ts`, `cdc_sequence`, `cdc_source_system`) na Bronze. A Silver **nunca** lê `_ab_cdc_*`
  nem o envelope do Airbyte.
- **`cutoff_ts` vale sobre timestamp de negócio** (instante terminal do atendimento), **nunca** sobre `cdc_commit_ts`: no snapshot do Airbyte ele
  é a hora do sync. `cdc_commit_ts` só ordena e deduplica (desempate: `cdc_sequence`, `cdc_commit_ts`, arquivo e posição).
- **`DELETE`:** nenhum `d` é aplicado. Em tabela de histórico (`restaurant_order_status_transitions`, `stock_movements`, `order_items`) um `d`
  derruba a execução; nos demais vai para `ctl.deletes_ignorados`.
- **Fuso:** o serverless usa `Etc/UTC`; fixar `spark.sql.session.timeZone` se o Free Edition permitir, senão converter no código. Os `timestamp`
  da fonte são hora de Brasília sem fuso.
- **Silver:** `AUTO CDC INTO` por chave e `cdc_sequence`; transições e movimentos como eventos append-only. **Sem `COALESCE`** que invente
  valor: nulo fica nulo e vira aviso. Colunas da Silver = a tabela T2 do PRD (e o contrato ODCS). **Endereço e coordenadas de `deliveries` e
  `customer_id` não passam da Bronze.** Do MongoDB sobem só as janelas.
- **Causa e responsável** vêm da tabela `ctl.motivo_causa` (D3), não de `CASE` espalhado. A cascata (`other_restaurant_dropped`) herda do outro
  atendimento do pedido (no máximo 2 por pedido, RN-03).
- **G2:** marca por teste binomial **exato** com **Bonferroni**, só sobre causas do restaurante; em Python na Gold e `scipy` na referência.
- **Qualidade:** o que bloqueia usa `expect_or_fail`; o que só avisa usa `expect` com contagem. **Nenhuma linha é descartada em silêncio.**
  Lista e política na pergunta 9 de `01-grill.md`.
- **Idempotência (A9):** rodar de novo sem dado novo não muda número; a 2ª execução é *refresh* completo. Nada de `current_timestamp()` dentro
  de valor de negócio. O hash compara linhas canônicas ordenadas, sem colunas voláteis.
- Comentários de tabela e coluna no Unity Catalog em toda tabela Gold.

## Execução e custo

- **Custo zero.** Sem budget nem `apply`. Se um passo exigir pagamento (túnel pago, conta, armazenamento), **o agente para e pergunta**.
- **O agente nunca dispara** o sync do Airbyte, o Job nem o pipeline: quem dispara é o usuário. Concorrência máxima 1.
- **Cota do Free Edition:** um pipeline ativo por tipo, 5 tarefas de Job simultâneas, SQL warehouse 2X-Small; se estourar, a computação some pelo
  resto do dia. Executar em fatias e registrar o consumo.
- Catálogo e schemas com prefixo próprio, para não colidir com o que já existe no `DEV` (conferir por **leitura** antes de criar).
- **`PRD` (Databricks) nunca recebe escrita do agente**: só `bundle validate`. Deploy no `PRD` é decisão do usuário, por pipeline.

## Referência e conferências

- A referência é calculada **direto no Postgres e no MongoDB**, numa única transação `REPEATABLE READ, READ ONLY`, na mesma `cutoff_ts`, sem
  atendimentos em andamento. Só agregados e chaves: **nunca `customer_id`** nem registro cru. Guarda `cutoff_ts`, hash das consultas e dos
  arquivos e versão do código. Os bancos locais são produção: só leitura.
- **Casos de mesa** (10 a 20 atendimentos, resultado escrito à mão) são independentes da referência; não derivar o esperado do SQL que está
  sendo testado.
- Quem muda consulta, esperado ou tolerância para fazer um critério passar **invalida** o veredito.

## Acesso (Unity Catalog)

- Bronze só do pipeline e do operador; consumidores só em Silver e Gold. Excluir coluna da Silver **não** é controle de acesso. Testar lendo como
  consumidor (falha na Bronze); sem segundo principal, `SHOW GRANTS` e registrar a limitação.

## Segredos e dados

- Nenhum segredo no git: chaves do MinIO, token do Databricks e do túnel ficam fora do repositório; a chave do Databricks é somente leitura.
- Todo dado é sintético, mas não imprimir registro cru em log, doc ou PR: contagens, agregados e exemplos falsos.
