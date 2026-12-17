# azure-lakehouse — PRD

Gerado pelo `harness-design` em 2026-12-02; **revisado em 2026-12-02** (1) depois da revisão adversarial manual (GPT e Gemini,
[triagem](02b-triagem.md)) e (2) depois da decisão do usuário de rodar o Lakehouse no **Databricks Free Edition com landing no MinIO**
([ADR 023](../../../docs/adr/023-lakehouse-no-free-edition-com-landing-no-minio.md)). Fontes: [00-ideia.md](00-ideia.md),
[01-grill.md](01-grill.md) (decisões D0 a D15; **D4, D5, D6 e D13 revistas pela ADR 023**),
[ADR 022](../../../docs/adr/022-lakehouse-pedidos-perdidos-no-azure-databricks.md), ADRs
[014](../../../docs/adr/014-ingestao-batch-pelo-airbyte-e-debezium-so-no-kappa.md) e
[015](../../../docs/adr/015-orquestrador-e-relogio-da-free-account-azure.md), `CLAUDE.md` (invariantes), seção 2 de
[OBJETIVOS_DE_NEGOCIO_POR_ARQUITETURA.md](../../../shared/docs/OBJETIVOS_DE_NEGOCIO_POR_ARQUITETURA.md) e o
[modelo físico](../../../shared/docs/modelagem/04-modelo-fisico.md).

> **Estado:** decisões fechadas: R2 (nuvem) → **MinIO como landing**; R3 (teste binomial exato + Bonferroni); R4 (marca só sobre causas
> do restaurante). Ainda **condicionado à prova do MinIO** (história 2): se o Databricks Free Edition não alcançar o MinIO, as reservas
> são Cloudflare R2 e depois S3. Não publicado como issue: o arquivo é a fonte.

## Problem Statement

A área de Produto/CRM da plataforma de delivery não sabe **quanto da receita pedida não entra**, por qual causa, e sobre quanto disso a
empresa tem alavanca. Na base atual, R$ 3,50 mi de R$ 40,94 mi em itens (8,6%) não chegaram ao cliente (recusa, falta de estoque, atraso
do restaurante, falha na entrega, desistência). O dado existe, mas espalhado em dez tabelas do Postgres de produção local e num perfil
semiestruturado do MongoDB (as janelas de funcionamento), sem o ano inteiro cruzado e sem a causa e o responsável de cada perda. A falta
de estoque, em particular, **não registra o item faltante**: ele só se reconstrói do saldo, dos movimentos, das fichas técnicas e do
comprometido.

Para o dono do projeto (engenheiro solo, portfólio) o problema é duplo: entregar essa visão como um Lakehouse medalhão no Databricks,
**sem pagar nada** (o Azure Databricks não cabe numa free account; ver ADR 023) e tocando as fontes locais só para leitura. O desenho de
referência é Azure; a execução é no Databricks Free Edition, o que o portfólio deve dizer com clareza.

## Solution

Um Lakehouse medalhão (Bronze → Silver → Gold) no **Databricks Free Edition** (workspace `DEV`, serverless), lendo uma **landing no
MinIO** local. O motor é **Lakeflow (DLT)**; a orquestração é um **Job do Databricks**, disparado por você, com duas tarefas: pipeline
Lakeflow e conferências. O código é um bundle (DAB) próprio em `azure/lakehouse/`.

- **Landing:** bucket novo no MinIO, gravado pelo Airbyte local (destino S3 com o endpoint do MinIO, JSONL). Separado do bucket `uber-eats`
  da primeira versão e da landing do Warehouse (ADLS).
- **Bronze:** 11 conjuntos (D14), fiéis à fonte, com o contrato `cdc_*`. Endereço e coordenadas de `deliveries` ficam aqui.
- **Silver:** tipada e deduplicada (`AUTO CDC INTO`), sem `COALESCE` que invente valor; aplica a tabela motivo → causa → responsável,
  resolve a cascata (RN-34) e materializa o status do atendimento no tempo (A8). Do MongoDB, só as janelas.
- **Gold:** **G1** atendimentos, **G2** restaurantes por mês (com a marca "acima do acaso"), **G3** rupturas (item faltante reconstruído).
  Comentários de tabela e coluna no Unity Catalog.
- **Veredito:** as conferências comparam G1 a G3 com (a) uma **referência congelada** calculada no Postgres e no MongoDB e (b) **casos de
  mesa** com resultado escrito à mão. O agente `cliente-retencao` emite o veredito.

O resultado entregue são as três tabelas consultáveis por SQL. Não há camada de consumo (D2).

**Mapeamento do desenho Azure para a execução (ADR 023):** ADLS Gen2 `landing` ↔ MinIO; Azure Databricks serverless ↔ Free Edition;
*external location* com identidade gerenciada ↔ *external location* com a credencial do MinIO; Terraform do workspace e budget do Azure
não se aplicam. Não é exercitado: identidade gerenciada, Terraform, cota de vCPU.

O trabalho se divide por **gates**, todos sem conta e sem custo:

- **Gate 1, prova do MinIO** (história 2): o Databricks Free Edition lê o JSONL que o Airbyte grava no MinIO.
- **Gate 2, prova vertical** (história 3): uma fatia real, de ponta a ponta, no `DEV`.
- **Construção:** Bronze, Silver, Gold e conferências, com validação no `DEV` a cada fatia.
- **Veredito** e encerramento (fechar a exposição do MinIO).

## User Stories

**Dono do projeto (operação, custo, relógio)**

1. Como dono do projeto, quero rodar o Lakehouse no Databricks Free Edition (`DEV`), **sem nenhum recurso pago** e sem depender da conta
   Azure. Se alguma etapa exigir pagamento (conta, túnel, armazenamento), o agente **para e pergunta**.
2. Como dono do projeto, quero uma **prova do MinIO** como primeira task, em quatro passos, antes de qualquer código:
   (a) bucket novo no `minio-ubereats`, com uma chave **só de escrita** para o Airbyte e outra **só de leitura** para o Databricks;
   (b) conexão do Airbyte local com destino S3 apontando para o MinIO, JSONL, um stream pequeno do Postgres com CDC (por exemplo,
   `cities`) e um do MongoDB; (c) conferir o formato real do JSONL (envelope, campos `_ab_cdc_*`, snapshot, `DELETE`, data BSON,
   tempo do snapshot e retomada depois de interrupção); (d) no Free Edition, **alcançar o MinIO e ler o arquivo** (`read_files`), registrando
   **qual endereço** do MinIO (alcançável de fora da minha máquina) e **qual** tipo de credencial/external location foram usados. A
   external location recebe o endpoint S3-compatível do MinIO, como na primeira versão (sem túnel). Se falhar, as reservas são R2 e depois S3 (ADR 023).
3. Como dono do projeto, quero uma **prova vertical** no `DEV`: uma fatia real (landing → Bronze → Silver com CDC → Gold mínima → Job →
   conferência) com um insert, um update, um duplicado, um delete, um decimal, um timestamp e uma chave composta. Se falhar, **paro e
   reavalio** antes de construir o resto.
4. Como dono do projeto, quero que as execuções caibam na **cota do Free Edition** (um pipeline ativo por tipo, 5 tarefas de Job
   simultâneas, SQL warehouse 2X-Small, computação desligada pelo resto do dia se a cota estourar): execuções em **fatias**, e um
   procedimento escrito para quando a cota estourar.
5. Como dono do projeto, quero **nada de `apply` nem de gasto**: não há Terraform de workspace nem budget. O único custo possível é de rede
   ou de túnel, e o agente para antes de qualquer item pago.
6. Como dono do projeto, quero que o agente **nunca dispare** o sync do Airbyte, o Job nem o pipeline: quem dispara sou eu.
7. Como dono do projeto, quero que, ao fim de uma sessão, o agente liste o que ficou **exposto ou ligado** (túnel do MinIO, Job, apps) e
   pergunte se fecha.
8. Como dono do projeto, quero que o `PRD` (Databricks) nunca receba escrita direta do agente, e que só exista por decisão minha.
9. Como dono do projeto, quero um **inventário** do que é do Lakehouse (bucket de landing, chaves, catálogo e schemas, pipeline, Job) e do que
   é **compartilhado ou de produção local** (contêiner `minio-ubereats`, volume `minio_data`, bucket `uber-eats`), que **nunca é apagado**
   sem confirmação.

**Ingestão e Bronze**

10. Como engenheiro, quero a prova do MinIO (história 2) cobrindo também o MongoDB: campos `_ab_cdc_*` reais, parsing da data BSON,
    atualização de array e retenção do oplog com sync manual.
11. Como engenheiro, quero ler da landing os 10 conjuntos do Postgres e o `restaurant_profiles` do MongoDB, e nada mais (D14).
12. Como engenheiro, quero o contrato `cdc_operation`, `cdc_commit_ts`, `cdc_sequence`, `cdc_source_system` na Bronze, para a Silver
    nunca ler o formato do Airbyte.
13. Como engenheiro, quero os campos monetários lidos como **texto** na Bronze e convertidos para `DECIMAL(12,2)` no primeiro passo, com
    falha explícita se um valor não nulo virar nulo, e `_rescued_data` vazio, para um número JSON nunca virar `DOUBLE`.
14. Como engenheiro, quero endereço e coordenadas de `deliveries` na Bronze e **fora** da Silver, e a Bronze **sem acesso** de consumidores
    (história 39).
15. Como engenheiro, quero o Oracle fora do Lakehouse; nenhum dado de pessoa entra.

**Silver**

16. Como analista, quero cada conjunto deduplicado por chave e ordem do log (`cdc_sequence`, com desempate definido), para o at-least-once
    do Airbyte não duplicar atendimento.
17. Como analista, quero a tabela motivo → causa → responsável aplicada na Silver (D3), para toda perda ter causa e responsável correta (A3).
18. Como analista, quero que `other_restaurant_dropped` **herde** a causa do outro atendimento do pedido (RN-34; no máximo 2 restaurantes
    por pedido, RN-03).
19. Como analista, quero que a entrega falhada (`driver_unable`, `customer_absent`) classifique como perdido o atendimento **retirado**
    daquele pedido, com a causa vinda de `deliveries.failure_reason`.
20. Como analista, quero o status de um atendimento num instante qualquer (RN-18) por uma **visão de intervalos** (`valid_from`, `valid_to`)
    sobre as transições, para A8.
21. Como analista, quero as janelas de funcionamento por restaurante (uma ou duas), e só elas do perfil do MongoDB (D9).
22. Como analista, quero a posição de cada atendimento na janela (dentro, fora, minutos até o fim) e a contagem separada de atendimentos
    **sem janela** (perfil ausente, que viola a RN-23), para A5 e P3.
23. Como engenheiro, quero a Silver **sem `COALESCE` que invente valor**: nulo fica nulo e vira contagem de aviso.

**Gold**

24. Como cliente, quero **G1**, uma linha por atendimento encerrado (concretizado ou perdido), com valor, causa, responsável, horário,
    posição na janela e tamanho, para P1, P2 e P3.
25. Como cliente, quero a perda **controlável** (restaurante ou plataforma) separada da do cliente, em reais; a soma dos dois é a perda
    total (A4). "Evitável" não se usa no Lakehouse (é do Kappa).
26. Como cliente, quero **G2**, restaurante por mês, com volume, taxa de perda, valor perdido por causa e, em colunas **anuais**
    (`esperado_ano`, `p_valor_ano`, `acima_do_acaso_ano`), a marca "acima do acaso" (teste binomial exato com Bonferroni, só causas do
    restaurante; ver G2). Mês sem atendimento não gera linha. Nenhum restaurante marcado é resultado válido.
27. Como cliente, quero **G3**, uma linha por falta de estoque **e por item faltante** (todos os insumos insuficientes), com o tempo até a
    próxima reposição (nulo quando não há reposição até o corte), para P5.
28. Como cliente, quero comentários de tabela e coluna no catálogo, com cobertura de 100% das colunas de G1 a G3.
29. Como cliente, quero que a análise diga que recusa, falta de resposta e desistência são sorteadas no simulador e **não têm culpado**.

**Qualidade, conferência e veredito**

30. Como dono do projeto, quero as regras que **bloqueiam** (chave nula ou duplicada; motivo sem causa; valor de item nulo ou negativo;
    atendimento encerrado sem status final; **`DELETE` em tabela de histórico**) como `expect_or_fail`, e as que **só avisam** como `expect`
    com contagem. Nenhuma linha é descartada em silêncio.
31. Como dono do projeto, quero a **referência congelada** exportada do Postgres **e do MongoDB** (somente leitura, numa única transação
    `REPEATABLE READ, READ ONLY`), com `cutoff_ts`, hash das consultas e dos arquivos e versão do código gravados.
32. Como dono do projeto, quero as conferências numa tarefa do Job, gravando veredito e contagens numa tabela, e **casos de mesa** (10 a 20
    atendimentos com resultado escrito à mão a partir dos eventos brutos) conferidos junto.
33. Como dono do projeto, quero rodar o Job de novo, sem dado novo, e não ver nenhum número mudar (A9), com **refresh completo** na segunda
    execução, e não uma execução incremental vazia.
34. Como cliente (`cliente-retencao`), quero a matriz pergunta → consulta → esperado → tolerância → evidência.
35. Como dono do projeto, quero o contrato ODCS da Silver conferido contra a Silver real (C1, fora do veredito), em duas partes: estrutura e
    semântica.
36. Como dono do projeto, quero que nenhum registro cru de pessoa apareça em evidência, log ou doc. A referência congelada leva chaves de
    atendimento e totais, **nunca** `customer_id`, e as evidências são varridas antes de gravar.
37. Como dono do projeto, quero que nenhum segredo vá ao git: as chaves do MinIO (escrita do Airbyte, leitura do Databricks), o token do
    Databricks e o do túnel ficam fora do repositório; a chave do Databricks é **somente leitura**.

**Acesso, documentação do desenho e recuperação**

38. Como dono do projeto, quero um **documento de mapeamento** do desenho Azure para a stack executada (tabela da ADR 023), dizendo o que é
    equivalente e o que não é exercitado (identidade gerenciada, Terraform, cota), para o portfólio ser honesto.
39. Como dono do projeto, quero *grants* no Unity Catalog: Bronze só do pipeline e do operador; consumidores só em Silver e Gold. Se o
    Free Edition permitir um segundo principal, um teste consulta como consumidor e **falha se ler a Bronze**; se não permitir, o teste vira
    `SHOW GRANTS` e a limitação fica registrada.
40. Como dono do projeto, quero um procedimento de recuperação: falha em tabela isolada, reset de checkpoint, mudança de schema da fonte,
    reexecução após mudar o código, falha das conferências depois da Gold atualizada e **MinIO indisponível durante o Job**.

## Implementation Decisions

**Módulos**

1. **Landing no MinIO:** bucket novo (nome na task, por exemplo `lakehouse-landing`) no contêiner `minio-ubereats` **existente**, sem alterar o
   `docker-compose.yml` nem o volume sem confirmação (produção local). Duas chaves: escrita (Airbyte) e **leitura** (Databricks), com política
   restrita a esse bucket. O endereço pelo qual o Databricks alcança o MinIO é registrado pela prova; a exposição só existe enquanto o Job roda.
2. **Conexão Airbyte → MinIO:** destino **S3** com o campo "S3 Endpoint" apontando para o MinIO, formato JSONL, modo *append* (o destino S3 não
   deduplica; a Silver deduplica), caminho por stream (`<bucket>/<namespace>/<stream>/...`). Acionada pelo usuário.
3. **Bundle do Databricks (DAB, `azure/lakehouse/databricks.yml`):** pipeline Lakeflow serverless, Job `lakehouse_run` (tarefa 1 pipeline,
   tarefa 2 conferências), variáveis (`catalog`, `landing_path`, `reference_path`, `cutoff_ts`). Alvos `dsv` (perfil `DEV`) e `prd` (perfil
   `PRD`; o agente só valida, nunca implanta). Agendamento declarado e **desligado**. Catálogo e schemas com prefixo próprio para não colidir
   com o que já existe no `DEV` (conferido por leitura na task). O `databricks.yml` da raiz não é alterado.
4. **Pipeline Lakeflow (SQL, com Python onde o SQL não alcança):** Bronze (`read_files`, schema explícito), Silver, Gold. Reescrito em
   `azure/lakehouse/`; `shared/pipeline/` fica congelada (D8).
5. **Conferências (A1 a A9, C1):** notebook ou SQL no Job; lê a Gold, a referência congelada e os casos de mesa e grava `ctl.conferencias`.
6. **Referência congelada e casos de mesa (local, `azure/matrix/lakehouse_*`):** consultas **somente leitura** no Postgres e no MongoDB, numa
   transação `REPEATABLE READ, READ ONLY`. Saída: CSV pequeno por critério (agregados e chaves, **sem `customer_id`**), em pasta local fora do
   git; vai para o `DEV` (Volume do Unity Catalog) por ação sua. Os **casos de mesa** são independentes da referência: resultado esperado
   escrito à mão a partir dos eventos brutos (cascata, ruptura com comprometido, bordas de janela, entrega falhada, causas, status em
   instantes de borda).
7. **Contrato ODCS da Silver (`azure/lakehouse/contracts/silver.odcs.yaml`):** produtor Silver, consumidor Gold e conferências; esquema (T2),
   qualidade (pergunta 9), SLA (ano fechado, até 4 h), classificação. Escrito junto da Silver e conferido no `DEV` (C1).
8. **Prova do MinIO e do Airbyte:** procedimento e relatório (história 2). Reaproveita a
   [prova do Warehouse](../../../azure/docs/PROVA_LOCAL_AIRBYTE.md) e o [roteiro do MongoDB](../../../azure/docs/airbyte-mongodb-adls-config.md).
9. **Documento de mapeamento Azure ↔ stack executada** (história 38).
10. **Agente-cliente `cliente-retencao`:** reescrito para pedidos perdidos (ver [03-harness.md](03-harness.md)).

**Interfaces e contratos**

- **Landing:** uma pasta por stream do Airbyte, JSONL. O envelope e os nomes `_ab_cdc_*` são **confirmados pela prova** (o destino S3 pode
  gravar um envelope diferente do usado no Warehouse). Mapeamento canônico (F4.6): `cdc_operation` = `d` se o campo de exclusão estiver
  preenchido, senão `u` (o Airbyte não emite `r` nem `c`); `cdc_commit_ts` = hora de atualização do CDC; `cdc_sequence` = LSN (Postgres) ou
  cursor (MongoDB); `cdc_source_system` = `postgres-ubereats` ou `mongodb-ubereats`.
- **Ordem e desempate (`cdc_sequence`):** o LSN vira inteiro sem sinal de 64 bits (`DECIMAL(20,0)`); no snapshot inicial o LSN pode vir nulo ou
  fixo e o cursor do MongoDB pode ser opaco. Regra: ordenar por `cdc_sequence` e, em empate ou nulo, por `cdc_commit_ts` e depois por arquivo e
  posição no arquivo. A prova registra o que o snapshot realmente emite; se a ordem não for determinística para alguma tabela, a task da Silver
  volta ao PRD.
- **`cutoff_ts`:** vale sobre **timestamp de negócio**, nunca sobre `cdc_commit_ts` (no snapshot do Airbyte ele é a hora do sync). G1 só inclui
  atendimento cujo **instante terminal** (transição terminal, ou `deliveries.finished_at` para entrega falhada) é `<= cutoff_ts`; a referência
  usa o mesmo filtro. `cdc_commit_ts` serve só para ordenar e deduplicar. O perfil do MongoDB é estático (janelas iguais todos os dias, RN-41):
  sem corte temporal.
- **`DELETE`:** **nenhum `d` é aplicado na v1.** Tabelas de histórico (`restaurant_order_status_transitions`, `stock_movements`,
  `order_items`): um `d` **derruba** a execução (`expect_or_fail`). Cadastros e estado (`orders`, `restaurant_orders`, `deliveries`,
  `restaurants`, `cities`, `product_recipes`, `stock_items`, `restaurant_profiles`): o `d` vai para uma tabela de **quarentena** contada
  (`ctl.deletes_ignorados`) e a linha na Silver permanece. Confirmar se o simulador executa `DELETE`.
- **Tipos:** `numeric(p,s)` → `DECIMAL(p,s)` (monetário: `DECIMAL(12,2)`, lido como texto e convertido com checagem, história 13); `timestamp` →
  `TIMESTAMP_NTZ`; `date` BSON → `TIMESTAMP_NTZ` em `America/Sao_Paulo`.
- **Fuso:** o serverless usa `Etc/UTC` por padrão; o pipeline fixa `spark.sql.session.timeZone` **se o Free Edition permitir** (senão a
  conversão é explícita no código). Os `timestamp` da fonte **já são hora de Brasília sem fuso** (F0, decisão 3) e entram como `TIMESTAMP_NTZ`
  sem conversão. Cada coluna temporal declara no contrato se é hora local ou instante UTC.
- **Janelas de funcionamento:** início inclusivo, fim exclusivo; duas janelas por dia não se sobrepõem e não atravessam a meia-noite (F3.1).
  Perfil ausente = `sem janela`.
- **Chaves de deduplicação (Silver):** `orders(order_id)`, `restaurant_orders(restaurant_order_id)`,
  `order_items(restaurant_order_id, line_number)`, `restaurant_order_status_transitions(restaurant_order_id, sequence_number)`,
  `deliveries(delivery_id)` (única por pedido, RN-06), `restaurants(restaurant_id)`, `cities(city_id)`,
  `product_recipes(product_id, stock_item_id)`, `stock_items(stock_item_id)`, `stock_movements(stock_movement_id)`,
  `restaurant_profiles(_id)`. Tabelas de histórico entram como **eventos append-only**; as demais como estado atual (SCD1). Sem SCD2 na v1.

### T2 — colunas por conjunto

**Bronze:** todas as colunas do DDL do modelo físico (F1, F3), **mais** `cdc_operation`, `cdc_commit_ts`, `cdc_sequence`, `cdc_source_system` e
`_ingested_at`. Fiel à fonte, sem `COALESCE`. **Silver:** só as colunas abaixo; as omitidas ficam na Bronze. Tipos conforme o DDL.

| Conjunto | Origem | Colunas na Silver | Omitidas e por quê |
|---|---|---|---|
| `orders` | Postgres | `order_id`, `city_id`, `status`, `placed_at` | `customer_id` (chave de pessoa, fora do escopo), `tracking_code`, `checkout_id`, `created_at`, `updated_at` |
| `restaurant_orders` | Postgres | `restaurant_order_id`, `order_id`, `restaurant_id`, `status`, `estimated_prep_min`, `accepted_at`, `driver_arrived_at`, `picked_up_at`, `end_reason` | `created_at`, `updated_at` |
| `order_items` | Postgres | `restaurant_order_id`, `line_number`, `product_id`, `unit_price`, `quantity`, `total_amount` | `product_name` (texto livre, sem uso), `created_at` |
| `restaurant_order_status_transitions` | Postgres | `restaurant_order_id`, `sequence_number`, `from_status`, `to_status`, `actor`, `reason`, `occurred_at` | `created_at` |
| `deliveries` | Postgres | `delivery_id`, `order_id`, `status`, `distance_km`, `promised_at`, `finished_at`, `failure_reason` | **`dropoff_address`, `dropoff_latitude`, `dropoff_longitude`** (D14), `created_at`, `updated_at` |
| `restaurants` | Postgres | `restaurant_id`, `name`, `city_id`, `cuisine_type`, `status` | `cnpj`, `phone_number`, `address`, `postal_code`, `latitude`, `longitude` (sem uso nas perguntas) |
| `cities` | Postgres | `city_id`, `name`, `state_code` | `created_at`, `updated_at` |
| `product_recipes` | Postgres | `product_id`, `stock_item_id`, `quantity` | `created_at`, `updated_at` |
| `stock_items` | Postgres | `stock_item_id`, `restaurant_id`, `name`, `kind`, `unit`, `quantity_on_hand` | `created_at`, `updated_at` |
| `stock_movements` | Postgres | `stock_movement_id`, `stock_item_id`, `movement_type`, `quantity`, `restaurant_order_id`, `occurred_at` | `created_at` |
| `restaurant_profiles` | MongoDB | `restaurant_id` (de `_id`), `window_number`, `start_time`, `end_time` (uma linha por janela) | `menu_items` inteiro (cardápio fica na Bronze, D9), `created_at`, `updated_at` |

`actor`, `reason`, `end_reason` e `failure_reason` são enumerações fechadas por `CHECK` no modelo físico (sem texto livre nem identificador de
pessoa). Contagem: 10 conjuntos do Postgres + 1 do MongoDB (D14). A tabela acima **é** o esquema do contrato ODCS da Silver.

### Regras de negócio na Silver e na Gold (detalhe do PRD, sobre D3 e D10)

- **Atendimento encerrado:** status terminal (`picked_up` com a entrega do pedido em `delivered` ou `undelivered`, `cancelled` ou `rejected`).
  Atendimento em andamento no `cutoff_ts` fica de fora de G1 e da referência.
- **Perdido:** `rejected` ou `cancelled` (motivo em `end_reason`), ou `picked_up` num pedido cuja entrega terminou `undelivered` (motivo em
  `deliveries.failure_reason`). **Valor:** `sum(order_items.total_amount)` do atendimento.
- **Causa e responsável:** tabela fixa da seção 2 dos objetivos, mantida em `ctl.motivo_causa` (não `CASE` espalhado).
- **Cascata (RN-34, RN-03):** um pedido tem no máximo 2 atendimentos. `other_restaurant_dropped` herda a causa **e o responsável** do outro
  atendimento do mesmo pedido. Se o outro foi perdido por entrega falhada, herda `driver_unable`/`customer_absent` conforme `deliveries`. Se
  **os dois** forem perdidos por causa própria, nenhum é cascata. Caso sem causa válida no outro atendimento = erro de dado que **bloqueia**.
- **Horário da perda:** a transição terminal do atendimento (`occurred_at`); para entrega falhada, `deliveries.finished_at`. **Posição na
  janela:** a janela vigente do restaurante no horário da perda (hora local): `dentro`, `fora` (com os minutos até o início da próxima) ou
  `sem janela`.
- **Tamanho:** soma de `quantity` dos itens do atendimento.
- **Status no tempo (A8):** visão `silver.atendimento_status_intervalos (restaurant_order_id, status, valid_from, valid_to)`, construída por
  `LEAD(occurred_at)` sobre as transições; consulta pontual: `valid_from <= t AND (t < valid_to OR valid_to IS NULL)`.

**G2, marca "acima do acaso" (decidido: R3 e R4).**

- **Método:** **teste binomial unilateral exato** por restaurante, com **correção de Bonferroni**: alfa por restaurante = 0,001 / número de
  restaurantes com atendimento no ano, de modo que o nível de 99,9% valha para o **conjunto**. Hipótese nula: cada atendimento do restaurante
  é perdido com probabilidade `p`. Marca = `P(X >= observado) <= alfa por restaurante`. Calculado em Python (UDF) na Gold e por **script local
  independente** (`scipy`) na referência, para A6 não ser a mesma fórmula nos dois lados. G2 guarda `p_valor_ano` e o alfa usado.
- **Base:** `p` e a contagem de perdas do teste usam **só causas do restaurante** (`out_of_stock`, `restaurant_late`, `restaurant_declined`,
  `restaurant_issue`, `analysis_timeout`, mais a cascata que herda causa de restaurante). A perda da plataforma (`driver_unable`) e a do cliente
  continuam em G1 e G2 como valor, **mas não entram no teste**. A perda **controlável** da D3 segue como indicador de valor; só a marca é restrita.
- **Limitação registrada:** `p` é estimada na própria população (taxa global do ano), e não conhecida; o teste supõe atendimentos
  independentes e comparáveis entre restaurantes. A marca é um indicador, não uma prova de culpa.
- Cálculo sobre o **ano inteiro**; a marca é repetida nas linhas mensais em colunas com sufixo `_ano`. Comparação do `p_valor_ano` com
  tolerância e escala explícitas (`DECIMAL`, não `DOUBLE`).

**G3, reconstrução da ruptura (especificação).**

- `stock_movements.quantity > 0` sempre; o sentido vem do `movement_type` (`consumption` baixa, `restock` repõe). Só existem esses dois tipos.
  O estoque inicial entra como `restock` (F5.4).
- `saldo_fisico(t) = soma(restock até t) − soma(consumption até t)`, por `stock_item_id`, usando `occurred_at`. Confirmar na prova com dados que
  `stock_items.quantity_on_hand` final = esse saldo no corte (a medição do grill indicou 3.870 de 3.870).
- `comprometido(t)`: soma de `product_recipes.quantity × order_items.quantity` dos atendimentos **aceitos e ainda não em preparo** no instante
  `t` (RN-39), agregada por (`restaurant_order_id`, `stock_item_id`) antes da comparação, para o mesmo insumo em dois itens do atendimento. O
  atendimento rejeitado **não** conta no próprio comprometido. Fronteira: estado imediatamente **anterior** ao instante da rejeição (`<`); a
  regra e o desempate de instantes iguais são fixados na task e conferidos pelos casos de mesa.
- `saldo_disponivel(t) = saldo_fisico(t) − comprometido(t)`. **Item faltante:** todo `stock_item_id` da ficha cujo `saldo_disponivel` seja menor
  que `ficha × quantidade pedida`. G3 tem **uma linha por (atendimento rejeitado, item faltante)**.
- `product_recipes` não tem histórico no modelo: **premissa registrada**, fichas imutáveis no ano.
- **Tempo até a próxima reposição:** minutos até o primeiro `restock` do item com `occurred_at` > instante da rejeição. Sem reposição até o
  corte: **nulo**, nunca zero.
- **Unidades:** `unit IN ('unit','gram','portion')`; ficha e item compartilham o `stock_item_id`, sem conversão.

### Orquestração, ambiente e custo

- **Job `lakehouse_run`, disparo manual:** tarefa 1 pipeline, tarefa 2 conferências. Concorrência máxima **1**. O ADF não entra.
- **Ambiente:** `dsv` = workspace `DEV` (Free Edition); `prd` = `PRD`, só por decisão sua e por pipeline de deploy. Catálogo, caminho da landing
  e `cutoff_ts` em variáveis do bundle.
- **Compute:** serverless do Free Edition. Sem *fallback* para cluster clássico (não existe no Free Edition).
- **Custo: zero.** Não há budget nem `apply`. Se um passo exigir pagamento (túnel pago, conta, armazenamento), o agente para e pergunta.
- **Cota do Free Edition:** limites de pipeline, Job e SQL warehouse (história 4); se a cota estourar, a computação some pelo resto do dia
  (ou do mês, em casos extremos): planejar a prova vertical e a execução completa em fatias e registrar o consumo percebido.
- **Volume:** ~2,9 GB de JSONL das 11 entradas (estimado pela medição do Warehouse), lidos pelo link doméstico na primeira carga; leituras
  seguintes só dos arquivos novos.
- **Retenção:** a landing do Lakehouse fica até o fim do projeto; Bronze, Silver e Gold são recriáveis a partir dela.

**Recuperação e reprocessamento (história 40)**

- Falha numa tabela isolada: reexecutar o pipeline com *full refresh* só dessa tabela; as demais não mudam.
- Arquivo JSONL incompleto ou malformado: `_rescued_data` não vazio **derruba** a Bronze (não descarta em silêncio).
- MinIO ou túnel indisponível durante o Job: a execução falha sem alterar a Gold; reexecutar com o MinIO de pé.
- Mudança de schema da fonte: volta ao grill; se afetar o modelo, ADR. A Bronze falha com coluna inesperada.
- Reexecução após mudar o código: *full refresh* das camadas afetadas; A9 é medido de novo.
- Falha das conferências depois da Gold atualizada: a Gold é válida; só a tarefa 2 é repetida.

**Ordem e dependências**

- Sem relógio de conta: o Lakehouse **não** compete pelos 30 dias da Azure.
- Ordem: PRD → tasks → **prova do MinIO** → **prova vertical** (ponto de parada) → matriz, referência e casos de mesa → Bronze → Silver → Gold →
  conferências → veredito → fechar a exposição do MinIO.

## Testing Decisions

**O que é um bom teste:** compara comportamento observável (contagens, somas, valores de G1 a G3) com a referência calculada na origem **e**
com casos de mesa independentes, e não a implementação das transformações.

**Validação no `DEV` (a ADR 023 revoga a D4):** o código roda de verdade no Free Edition a cada fatia, com as conferências. O `/validar`
cobre o Python puro (lint do contrato ODCS, exportador da referência, casos de mesa) e o `databricks bundle validate`. Teste de Spark em
máquina local não está planejado.

| Critério | Como é medido | Onde |
|---|---|---|
| A1 G1 = atendimentos encerrados | chaves faltando e duplicadas **e** valor, horário e status de cada linha contra a referência | Job, tarefa 2 |
| A2 receita pedida e perdida por mês, cidade e causa | junção completa com `IS NOT DISTINCT FROM` na causa (concretizado tem causa nula); `abs(diferença) = 0,00` | Job |
| A3 toda perda com causa e responsável corretos; cascata herda | **por atendimento**, 100% dos perdidos e 100% das cascatas contra a referência (causa **e** responsável) | Job |
| A4 controlável + cliente = total | **por atendimento** (classe exclusiva e exaustiva) contra a referência, mais a soma por mês: diferença = R$ 0,00 | Job |
| A5 posição na janela | posição de **cada** atendimento comparada com a referência (que lê o MongoDB); `sem janela` contado à parte; falha se divergir ou se faltar posição havendo perfil | Job |
| A6 G2 e marca "acima do acaso" | G2 × referência (marca e `p_valor_ano` por método independente), 0 divergências na marca, `p_valor_ano` com escala e tolerância explícitas | Job |
| A7 item faltante e reposição | conjunto (`restaurant_order_id`, `stock_item_id`) igual à referência em 100% das rupturas **e** tempo até a próxima reposição igual (nulo = nulo) | Job |
| A8 status em instante qualquer | amostra fixa (tamanho definido na task) com casos obrigatórios: antes da criação, exatamente no instante, entre transições, após o fim, cascata, entrega falhada; consulta na visão de intervalos | Job |
| A9 reprodutibilidade | hash de linhas canônicas (ordenadas, sem colunas voláteis, nulos e timestamps normalizados) por tabela Gold, nas execuções 1 e 2, a segunda com *refresh* completo | Job (2 execuções) |
| C1 contrato (fora do veredito) | estrutura (nome, tipo, escala, nulabilidade, chave) **e** semântica (qualidade, classificação, descrição) | Job |
| Casos de mesa | 10 a 20 atendimentos com esperado escrito à mão, independentes da referência | Job |
| Grants (história 39) | consultar como consumidor e falhar se ler a Bronze, ou `SHOW GRANTS` se não houver segundo principal | Job ou notebook |

- **Referência congelada:** gerada localmente, uma vez por `cutoff_ts`, numa transação `REPEATABLE READ, READ ONLY`, com as consultas versionadas
  em `azure/matrix/`. Guarda `cutoff_ts`, hash das consultas e dos arquivos e versão do código. Só contagens, totais e chaves.
- **Evidência:** cada task fecha com `/validar`, evidence-gate e `revisor-codigo`; as de execução guardam as saídas das conferências em
  `evidencias/tasks/<id>/` (**só agregados**, varridas antes de gravar).
- **Veredito (D11):** *resolve* = A1 a A9; *resolve parcialmente* = A1 a A4 e A9 passam e falha algum de A5 a A8; *não resolve* = falha em A1 a
  A4 ou A9. Quem muda consulta, esperado ou tolerância para passar invalida o veredito.

## Out of Scope

- Retenção, coortes, nota, comentários e cardápio; atraso e espera do motorista (D1, D10).
- Modelo de previsão e classificação de comentários (D12). Primeira evolução: prever itens de estoque que acabam antes da reposição.
- As 18 tabelas do Postgres fora da D14 e **todo o Oracle**.
- Regeração do histórico e mudança no gerador ou no simulador (D0).
- Azure Databricks, Terraform do workspace, budget do Azure e conta Azure para o Lakehouse (ADR 023).
- Camada de consumo: painel, aplicativo, Genie, Power BI (D2).
- Agendamento ligado, ADF no Lakehouse, alertas por e-mail ou Teams.
- Ambiente `prd` e a esteira de CD (projeto `github-cd`).
- AWS e GCP (herdam o problema, não o código).
- Cofre (Key Vault): N/A.
- SCD2 nas tabelas da Silver na v1.
- Alterar o contêiner, o volume ou o bucket `uber-eats` do MinIO da primeira versão.

## Further Notes

**Decisões pendentes:** nenhuma aberta. A **condição** da ADR 023 é a prova do MinIO (história 2); se ela falhar, a troca para R2 (depois S3)
altera só o destino do Airbyte e a credencial.

**Decisões de detalhe do PRD (já no texto) a confirmar:** referência congelada enviada a um Volume do `DEV` para a tarefa 2 comparar dentro do
Databricks; contrato ODCS da Silver como arquivo único; colunas omitidas da Silver (em especial `customer_id`); definição de horário e posição da
perda; manter o id `cliente-retencao`.

**Riscos principais:** o Databricks (nuvem) alcançar o MinIO que está na máquina do usuário e a segurança dessa exposição; a disponibilidade do
pipeline depender da máquina e da rede; cota diária do Free Edition; ordem do CDC no snapshot (empate e nulo); `DELETE` físico (tratado);
retenção limitada do oplog do MongoDB com sync manual; envelope do destino S3 diferente do esperado; teste de grants sem segundo usuário; a
maior fatia da perda (recusa) é sorteada, então P4 pode terminar em "nenhum restaurante acima do acaso" (resultado válido).

**Premissas a reconfirmar:** limites vigentes do Free Edition; domínios de saída permitidos; dados da origem inalterados desde a medição de
2026-11-30; fichas técnicas imutáveis no ano.

**Pendências fora do PRD:** esqueleto da matriz e regra de edição ajustados nesta revisão; freio mecânico do disparo do Job (`agent-policies`,
task própria); o gate de abertura da conta Azure é do Warehouse e não foi alterado (o Lakehouse não depende mais dele); lembrar você de voltar à
janela do `regeracao-f5` ao fechar o projeto.

**Revisão adversarial:** feita manualmente (GPT e Gemini); críticas em [02b-judge-gpt.md](02b-judge-gpt.md) e
[02b-judge-gemini.md](02b-judge-gemini.md); triagem em [02b-triagem.md](02b-triagem.md). Os pontos de custo, cota e elegibilidade da Azure
(R1, A-1, A-2, A-21, A-22, A-26) **perderam o objeto** com a ADR 023.
