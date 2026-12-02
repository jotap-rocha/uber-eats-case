---
# Pergunta que responde: "como o Lakehouse (desenho Azure, executado no Databricks Free Edition com landing no MinIO) deve ser escrito, executado e conferido?"
# Quem lê: `databricks-pipeline-architect`, `databricks-platform-engineer`, `data-contracts-engineer`, qualquer agente que edite o Lakehouse; o `revisor-codigo`.
# Fonte: PRD azure-lakehouse (.claude/projetos/azure-lakehouse/02-prd.md), ADRs 014, 015, 022 e 023, CLAUDE.md (invariantes).
paths:
  - "azure/lakehouse/**"
  - "azure/matrix/lakehouse_*"
  - "azure/docs/MATRIZ_VEREDITO_LAKEHOUSE.md"
---

# Lakehouse (Free Edition + MinIO)

Valem os invariantes de custo, ambiente e dados do `CLAUDE.md`. Aqui ficam só as regras que o agente esquece ao editar.

## Onde mora o quê

- Código em **`azure/lakehouse/`** (bundle próprio `databricks.yml`, pipeline Lakeflow, conferências, contrato ODCS). O `databricks.yml` da raiz
  **não** é alterado. **`shared/pipeline/` está congelada**: não editar, não importar (modelo antigo).
- O desenho é Azure; a execução é o **Databricks Free Edition** (`DEV`; `PRD` só por decisão do usuário) com landing no **MinIO** (ADR 023).
  **Não há Terraform nem workspace Azure** para o Lakehouse.

## Landing (MinIO)

- Bucket **novo** do Lakehouse. O bucket `uber-eats` da primeira versão, o contêiner `minio-ubereats` e o volume `minio_data` são produção
  local: **nunca** apagar, recriar, mudar o `docker-compose.yml` ou expor sem confirmação.
- Duas chaves: **escrita** (Airbyte local) e **somente leitura** (Databricks), com política restrita ao bucket. Nada de chave no git.
- O caminho pelo qual o Databricks alcança o MinIO (endpoint informado na external location; sem túnel) é superfície exposta: só enquanto o
  Job roda; ao fim da sessão, **listar e perguntar** se fecha.
- O formato real do JSONL do destino S3 do Airbyte vem da **prova do MinIO**; não assumir o envelope do Warehouse.

## Pipeline (Lakeflow, serverless do Free Edition)

- **Bronze fiel à fonte:** schema **explícito** em `read_files`, sem inferência. Campos monetários (`unit_price`, `total_amount`) lidos como
  **texto** e convertidos para `DECIMAL(12,2)` no primeiro passo, com `expect_or_fail` se um valor não nulo virar nulo e `_rescued_data` vazio.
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
