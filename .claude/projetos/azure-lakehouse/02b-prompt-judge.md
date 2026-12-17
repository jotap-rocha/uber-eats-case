# Prompt para revisão adversarial do PRD (colar no Gemini e no GPT)

> Uso: copie tudo abaixo da linha `=== COLAR A PARTIR DAQUI ===` (o PRD já está incluído no fim). Salve cada resposta em
> `02b-judge-gemini.md` e `02b-judge-gpt.md`. Consultivo, não bloqueante.

=== COLAR A PARTIR DAQUI ===

Você é um revisor adversarial (segundo modelo, opinião independente) de um PRD de projeto de engenharia de dados.
Seu único trabalho é achar problema, não validar. Leia o PRD abaixo e devolva uma crítica estruturada e específica,
sem elogios nem resumo:

1. Suposições não verificadas ou provavelmente erradas
2. Lacunas: o que o PRD não cobre mas deveria
3. Alternativas mais simples ou mais robustas que não foram consideradas
4. Riscos concretos (técnicos, de segurança, de custo, de escopo) que o PRD ignora
5. Critérios de aceite (A1 a A9, C1) que não são realmente testáveis, ou user stories sem critério correspondente

Seja direto e específico: cite a seção ou o número da user story que você contesta. Se um ponto estiver sólido, diga em
uma linha e siga adiante. Cite a fonte (URL da documentação oficial) quando afirmar algo sobre um serviço (Azure
Databricks, Lakeflow/DLT, Unity Catalog, Airbyte). Termine com uma lista priorizada: os 5 problemas que mais
mudariam o PRD, do mais grave ao menos grave.

Contexto que você deve considerar (não repita o que já foi tratado):
- O problema de negócio já foi decidido depois de medir a base: "pedidos perdidos, a receita que não entrou". A
  retenção foi descartada porque o simulador sorteia o cliente ao acaso (efeito nulo). Não reabra isso.
- Restrições fixas do dono do projeto (não sugerir trocá-las): Azure Databricks serverless criado por Terraform dentro
  da free account de 30 dias; motor Lakeflow (DLT); Airbyte local gravando JSONL no ADLS; histórico de dados NÃO será
  regerado; nenhum código é validado antes da conta (só planejamento); teto de US$ 25; uma pessoa só; todo dado é sintético.
- A maior fatia da perda (recusa do restaurante) é sorteada no simulador: "nenhum restaurante acima do acaso" é
  resultado válido, não falha.
- Testes que dependem da conta estão deliberadamente adiados (seção "Testing Decisions").

Pontos em que quero atenção especial:
- A) A referência congelada (calculada no Postgres local e enviada ao ADLS) é um juiz independente e honesto? Há
  vazamento de lógica entre referência e pipeline que faça A1 a A9 passarem por construção?
- B) Os critérios de "zero divergência" (R$ 0,00, 0 linhas) são realistas com JSONL do Airbyte (números JSON,
  at-least-once, CDC sem 'r'/'c', DELETE físico) e com a data de corte `cutoff_ts`?
- C) A fórmula do "acima do acaso" (aproximação normal, z = 3,0902, taxa global controlável) é estatisticamente
  defensável? Há viés (múltiplas comparações com 235 restaurantes, restaurantes pequenos)?
- D) A reconstrução do item faltante (G3: saldo disponível, comprometido, movimentos, reposição) e a regra da
  cascata (RN-34) estão especificadas o bastante para serem implementadas sem ambiguidade?
- E) Risco de escrever Bronze/Silver/Gold sem nenhum ensaio, em 30 dias, com serverless sem garantia documentada e
  teto de US$ 25: o plano e a ordem de falha são realistas? O consumo em DBU não estimado é aceitável?
- F) Segurança e privacidade: `customer_id` e endereço realmente ficam fora da Silver? Algum caminho de vazamento?
- G) Falta alguma user story ou critério de aceite para algum requisito?

=== PRD ===

# azure-lakehouse — PRD

Gerado pelo `harness-design` em 2026-12-02. Fontes: [00-ideia.md](00-ideia.md), [01-grill.md](01-grill.md) (decisões D0 a
D15; onde a D13 substitui o compute da D6, vale a D13), [ADR 022](../../../docs/adr/022-lakehouse-pedidos-perdidos-no-azure-databricks.md),
ADRs [014](../../../docs/adr/014-ingestao-batch-pelo-airbyte-e-debezium-so-no-kappa.md) e
[015](../../../docs/adr/015-orquestrador-e-relogio-da-free-account-azure.md), `CLAUDE.md` (invariantes), seção 2 de
[OBJETIVOS_DE_NEGOCIO_POR_ARQUITETURA.md](../../../shared/docs/OBJETIVOS_DE_NEGOCIO_POR_ARQUITETURA.md) e o
[modelo físico](../../../shared/docs/modelagem/04-modelo-fisico.md).

> Este PRD **não reabre** D0 a D15. O que ele acrescenta (colunas por conjunto, contrato ODCS, referência congelada,
> fórmulas de detalhe) está marcado como **proposta do PRD** e listado em "Further Notes" para o seu ok.
> Não publicado como issue (decisão do fluxo: o arquivo é a fonte).

## Problem Statement

A área de Produto/CRM da plataforma de delivery não sabe **quanto da receita pedida não entra**, por qual causa, e sobre
quanto disso a empresa tem alavanca. Na base atual, R$ 3,50 mi de R$ 40,94 mi em itens (8,6%) não chegaram ao cliente
(recusa, falta de estoque, atraso do restaurante, falha na entrega, desistência). O dado existe, mas espalhado em dez
tabelas do Postgres de produção local e num perfil semiestruturado do MongoDB (as janelas de funcionamento), sem o ano
inteiro cruzado e sem a causa e o responsável de cada perda. A falta de estoque, em particular, **não registra o item
faltante**: ele só se reconstrói do saldo, dos movimentos, das fichas técnicas e do comprometido.

Para o dono do projeto (engenheiro solo, portfólio) o problema é duplo: entregar essa visão como um Lakehouse medalhão no
Azure Databricks **sem estourar o crédito de uma free account de 30 dias** (compartilhada com Warehouse e Kappa; teto do
Lakehouse US$ 25) e **sem validar o código antes da conta** (D4), tocando as fontes locais só para leitura.

## Solution

Um Lakehouse medalhão (Bronze → Silver → Gold) no **Azure Databricks serverless**, criado por Terraform dentro da free
account, lendo a landing do ADLS (a mesma do Warehouse) por *external location* com identidade gerenciada. O motor é
**Lakeflow (DLT)** serverless; a orquestração é um **Job do Databricks**, disparado por você, com duas tarefas: pipeline
Lakeflow e conferências A1 a A9.

- **Bronze:** 11 conjuntos (D14), fiéis à fonte, com o contrato `cdc_*`. Endereço e coordenadas de `deliveries` ficam aqui.
- **Silver:** tipada e deduplicada (`APPLY CHANGES`), sem `COALESCE` que invente valor; aplica a tabela motivo → causa →
  responsável, resolve a cascata (RN-34) e reconstrói o status do atendimento no tempo (A8). Do MongoDB, só as janelas.
- **Gold:** **G1** atendimentos, **G2** restaurantes por mês (com o esperado pelo acaso), **G3** rupturas (item faltante
  reconstruído). Comentários de tabela e coluna no Unity Catalog, para o autoatendimento.
- **Veredito:** as conferências comparam G1 a G3 com uma **referência congelada**, calculada direto no Postgres e na mesma
  data de corte, e gravam o resultado em uma tabela. O agente `cliente-retencao` (reescrito nesta fase) emite o veredito.

O resultado entregue são as três tabelas consultáveis por SQL. Não há camada de consumo (D2).

O trabalho se divide em duas etapas:

- **Antes da conta (só planejamento, D4):** PRD, tasks, matriz do veredito, contrato ODCS da Silver (especificação), agente
  `cliente-retencao`, regra de edição, e a **prova local do Airbyte com o MongoDB** (única exceção que roda código).
- **Com a conta (30 dias):** prova do serverless (meio dia) → `apply` do workspace → sync Airbyte → ADLS → escrita do código
  Bronze, Silver e Gold → execuções → conferências → veredito → *teardown* do que gasta.

## User Stories

**Dono do projeto (operação, custo, relógio)**

1. Como dono do projeto, quero que nada toque a Azure até as três arquiteturas da Azure estarem prontas sem conta (ADR 015),
   para os 30 dias de crédito servirem a `apply`, carga e conferência.
2. Como dono do projeto, quero que a **primeira task na conta** prove o serverless (Lakeflow, notebook, job e SQL warehouse
   2X-Small) em meio dia, para descobrir cedo se a free account suporta.
3. Como dono do projeto, quero uma ordem de falha escrita para o serverless (Lakeflow em cluster clássico de uma máquina; se a
   cota bloquear, o agente para) e que a migração para pagamento conforme o uso **nunca** seja pré-aprovada, para eu decidir.
4. Como dono do projeto, quero que todo `apply` mostre `plan` e estimativa de custo e espere o meu "ok", para controlar o gasto.
5. Como dono do projeto, quero um *budget alert* de US$ 25 (50/80/100%) criado no Terraform junto com o workspace, para o teto
   do Lakehouse ser mecânico e não só combinado.
6. Como dono do projeto, quero que o agente **nunca dispare** o sync do Airbyte, o Job nem o pipeline (ADR 015), para a carga
   ser sempre uma ação minha.
7. Como dono do projeto, quero que o agente liste, ao fim de uma sessão com recurso ligado (workspace, SQL warehouse,
   pipeline), o que está rodando e pergunte se pausa ou destrói, para nada passar em silêncio.
8. Como dono do projeto, quero que o PRD nunca receba escrita direta do agente, e que `prd` só exista por decisão minha.
9. Como dono do projeto, quero o *teardown* do workspace descrito como último passo do build, para o crédito restante servir
   às outras arquiteturas.

**Ingestão e Bronze**

10. Como engenheiro, quero a prova local do Airbyte com o MongoDB (change stream, perfil de restaurante) antes da conta, para
    não descobrir na conta que o conector não grava o que a Bronze espera. Roda local, não toca a Azure.
11. Como engenheiro, quero ler da landing os 10 conjuntos do Postgres e o `restaurant_profiles` do MongoDB, e nada mais (D14),
    para a Bronze conter só o que P1 a P5 e A8 usam.
12. Como engenheiro, quero o contrato `cdc_operation`, `cdc_commit_ts`, `cdc_sequence`, `cdc_source_system` na Bronze, para a
    Silver nunca ler o formato do Airbyte.
13. Como engenheiro, quero que a Bronze leia os campos monetários com **schema explícito `DECIMAL`**, sem inferência, para um
    número JSON não virar `DOUBLE` e quebrar a tolerância de R$ 0,00.
14. Como engenheiro, quero que a Bronze guarde endereço e coordenadas de `deliveries` e que a Silver **não os leve**, para
    nenhum dado de localização chegar às tabelas de consumo.
15. Como engenheiro, quero que o Oracle (clientes e motoristas) fique fora do Lakehouse, para nenhum dado de pessoa entrar.

**Silver**

16. Como analista, quero cada conjunto deduplicado por chave e posição do log (`APPLY CHANGES`, `cdc_sequence`), para o
    at-least-once do Airbyte não duplicar atendimento.
17. Como analista, quero a tabela motivo → causa → responsável aplicada na Silver (D3), para toda perda ter causa e
    responsável (A3).
18. Como analista, quero que o atendimento `other_restaurant_dropped` **herde** a causa do outro atendimento do pedido (RN-34),
    para a cascata não aparecer como causa própria.
19. Como analista, quero que a entrega falhada (`driver_unable`, `customer_absent`) classifique como perdido o atendimento
    **retirado** daquele pedido, com a causa vinda de `deliveries.failure_reason`.
20. Como analista, quero reconstruir o status de um atendimento num instante qualquer a partir das transições (RN-18), para A8.
21. Como analista, quero as janelas de funcionamento por restaurante (uma ou duas, horário de Brasília) na Silver, e **só elas**
    do perfil do MongoDB; o cardápio fica parado na Bronze (D9).
22. Como analista, quero a posição de cada atendimento na janela (dentro, fora, a quantos minutos do fim), e "sem janela"
    visível quando o restaurante não tem perfil, para A5 e P3.
23. Como engenheiro, quero a Silver **sem `COALESCE` que invente valor**: nulo é nulo, e os casos viram contagem de aviso.

**Gold**

24. Como cliente, quero **G1**, uma linha por atendimento encerrado (concretizado ou perdido), com valor, causa, responsável,
    horário, posição na janela e tamanho, para P1, P2 e P3.
25. Como cliente, quero a perda **controlável** (restaurante ou plataforma) separada da do cliente, em reais, e a soma dos dois
    igual à perda total (A4). "Evitável" não se usa no Lakehouse (é do Kappa).
26. Como cliente, quero **G2**, restaurante por mês, com volume, taxa de perda, valor perdido por causa, o esperado pelo acaso e
    a marca "acima do acaso" (limite de 99,9% sobre o **ano inteiro**), para P4. Nenhum restaurante marcado é resultado válido.
27. Como cliente, quero **G3**, uma linha por falta de estoque e item faltante, reconstruído do saldo, dos movimentos, das
    fichas e do comprometido (RN-38, RN-39), com o tempo até a próxima reposição, para P5.
28. Como cliente, quero comentários de tabela e coluna no catálogo, para entender G1 a G3 sem perguntar.
29. Como cliente, quero que a análise diga com todas as letras que recusa, falta de resposta e desistência são sorteadas no
    simulador e **não têm culpado** (premissa do dado sintético).

**Qualidade, conferência e veredito**

30. Como dono do projeto, quero as regras que **bloqueiam** (chave nula ou duplicada; motivo sem causa; valor de item nulo ou
    negativo; atendimento encerrado sem status final) como `expect_or_fail`, e as que **só avisam** como `expect` com contagem.
    Nenhuma linha é descartada em silêncio.
31. Como dono do projeto, quero a **referência congelada** exportada do Postgres (somente leitura, agregados e chaves), na mesma
    data de corte e sem atendimentos em andamento, para conferir sem o pipeline como juiz de si mesmo.
32. Como dono do projeto, quero as conferências A1 a A9 numa tarefa do Job, gravando veredito e contagens numa tabela, para o
    resultado ser reproduzível e auditável.
33. Como dono do projeto, quero rodar o Job de novo, sem dado novo, e não ver nenhum número mudar (A9).
34. Como cliente (`cliente-retencao`), quero a matriz pergunta → consulta → esperado → tolerância → evidência, para dar o
    veredito linha a linha, sem aceitar linha sem evidência.
35. Como dono do projeto, quero o contrato ODCS da Silver versionado e conferido contra a Silver real (conferência C1, fora do
    veredito), para uma mudança de coluna não passar sem ninguém ver.

**Segurança**

36. Como dono do projeto, quero que nenhum registro cru de pessoa apareça em evidência, log ou doc: só contagens, agregados e
    exemplos falsos. A referência congelada leva chaves de atendimento e totais, **nunca** `customer_id`.
37. Como dono do projeto, quero que nenhum segredo vá ao git: a única credencial é o SAS do Airbyte local, gerado por mim via
    `az`, fora do Terraform.

## Implementation Decisions

**Módulos**

1. **Infra do Lakehouse (Terraform, `azure/infra/lakehouse/`):** resource group próprio ou o da base (a decidir na task, ver
   Further Notes), workspace Azure Databricks (Premium), Unity Catalog (metastore, *storage credential* por identidade gerenciada
   do *access connector*, *external location* na landing), catálogo e schemas, SQL warehouse serverless 2X-Small, *budget*
   de US$ 25. Lê os outputs da `base` (ADLS, container `landing`). `azurerm` 4.x e provider `databricks`. Parametrizado por
   `env`; hoje só `dsv`. **Escrito durante a conta (D4).**
2. **Bundle do Databricks (DAB, `azure/lakehouse/`):** pipeline Lakeflow serverless, Job `lakehouse_run` (tarefa 1 pipeline,
   tarefa 2 conferências), variáveis (`catalog`, `landing_path`, `reference_path`, `cutoff_ts`). Agendamento declarado e
   **desligado**. Perfil do workspace Azure separado dos perfis `DEV`/`PRD` (que são Free Edition na AWS).
3. **Pipeline Lakeflow (SQL, com Python só onde o SQL não alcança):** Bronze (`read_files`, schema explícito), Silver
   (`APPLY CHANGES INTO`), Gold (G1, G2, G3). Reescrito em `azure/lakehouse/`; `shared/pipeline/` fica congelada (D8).
4. **Conferências (A1 a A9 e C1):** notebook ou SQL no Job, que lê a Gold e a referência congelada e grava `ctl.conferencias`
   (critério, esperado, obtido, resultado, `cutoff_ts`, execução).
5. **Referência congelada (local, `azure/matrix/lakehouse_reference.sql` + exportador):** consultas **somente leitura** no
   Postgres (transação `default_transaction_read_only=on`), cada uma sobre a mesma `cutoff_ts`. Saída: CSV pequeno por
   critério (agregados e chaves de atendimento, **sem `customer_id`**), em pasta local fora do git; vai para `reference/` no
   ADLS por ação sua.
6. **Contrato ODCS da Silver (`azure/lakehouse/contracts/silver.odcs.yaml`):** produtor Silver, consumidor Gold e conferências;
   esquema (tabelas abaixo), qualidade (as regras da pergunta 9), SLA (ano fechado, execução em até 4 h), classificação (sintético,
   sem pessoa, endereço excluído). **Especificação escrita antes da conta; conferida contra a Silver real na conta (C1).**
7. **Prova local do Airbyte com o MongoDB:** procedimento e relatório; não é módulo de produção. Reaproveita o padrão da
   [prova do Warehouse](../../../azure/docs/PROVA_LOCAL_AIRBYTE.md) e o
   [roteiro do MongoDB](../../../azure/docs/airbyte-mongodb-adls-config.md). Roda local; não liga o gerador nem o simulador.
8. **Agente-cliente `cliente-retencao`:** reescrito para pedidos perdidos (este harness, ver [03-harness.md](03-harness.md)).

**Interfaces e contratos**

- **Landing:** uma pasta por stream do Airbyte, JSONL com envelope `_airbyte_data` e `_ab_cdc_*`. Mapeamento canônico (F4.6 do
  modelo físico): `cdc_operation` = `d` se `_ab_cdc_deleted_at` preenchido, senão `u` (o Airbyte não emite `r` nem `c`);
  `cdc_commit_ts` = `_ab_cdc_updated_at`; `cdc_sequence` = `_ab_cdc_lsn` (Postgres) ou `_ab_cdc_cursor` (MongoDB);
  `cdc_source_system` = `postgres-ubereats` ou `mongodb-ubereats`. O nome exato dos metadados do MongoDB é confirmado pela
  prova local.
- **Tipos:** `numeric(p,s)` → `DECIMAL(p,s)`; `timestamp` → `TIMESTAMP_NTZ` (hora de Brasília, sem conversão); `date` BSON →
  `TIMESTAMP_NTZ` em `America/Sao_Paulo`.
- **Chaves de deduplicação (Silver):** `orders(order_id)`, `restaurant_orders(restaurant_order_id)`,
  `order_items(restaurant_order_id, line_number)`, `restaurant_order_status_transitions(restaurant_order_id, sequence_number)`,
  `deliveries(delivery_id)`, `restaurants(restaurant_id)`, `cities(city_id)`, `product_recipes(product_id, stock_item_id)`,
  `stock_items(stock_item_id)`, `stock_movements(stock_movement_id)`, `restaurant_profiles(_id)`. Ordem por `cdc_sequence`.
- **Data de corte (`cutoff_ts`):** parâmetro único do Job e da referência; o pipeline só considera linhas com
  `cdc_commit_ts <= cutoff_ts`, e G1 só inclui atendimentos **encerrados** até essa data.

### T2 — colunas por conjunto (resolve a pendência do grill)

**Bronze:** todas as colunas do DDL do modelo físico (F1, F3), **mais** `cdc_operation`, `cdc_commit_ts`, `cdc_sequence`,
`cdc_source_system` e `_ingested_at`. Fiel à fonte, sem `COALESCE`. **Silver:** só as colunas abaixo (proposta do PRD; as
omitidas ficam na Bronze). Tipos conforme o DDL.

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

Contagem: 10 conjuntos do Postgres + 1 do MongoDB (D14). A tabela acima **é** o esquema do contrato ODCS da Silver.

### Regras de negócio na Silver e na Gold (detalhe do PRD, sobre D3 e D10)

- **Atendimento encerrado:** status terminal (`picked_up` com a entrega do pedido finalizada, `cancelled` ou `rejected`).
  Atendimento em andamento na `cutoff_ts` fica de fora de G1 e da referência.
- **Perdido:** `rejected` ou `cancelled` (motivo em `end_reason`), ou `picked_up` num pedido cuja entrega terminou
  `undelivered` (motivo em `deliveries.failure_reason`). **Valor:** `sum(order_items.total_amount)` do atendimento.
- **Causa e responsável:** tabela fixa da seção 2 dos objetivos, mantida como tabela de dimensão versionada
  (`ctl.motivo_causa`), não `CASE` espalhado. `other_restaurant_dropped` herda do outro atendimento do mesmo pedido.
- **Horário da perda:** a transição terminal do atendimento (`occurred_at`); para entrega falhada, `deliveries.finished_at`.
  **Posição na janela:** a janela vigente do restaurante no horário da perda (hora de Brasília): `dentro`, `fora`, `sem janela`.
- **Tamanho:** soma de `quantity` dos itens do atendimento.
- **G2, esperado pelo acaso:** `p` = taxa global do ano de atendimentos com perda controlável; por restaurante com `n`
  atendimentos, `esperado = n·p` e **limite = n·p + z·√(n·p·(1−p))**, com `z = 3,0902` (99,9% unilateral, aproximação
  normal). "Acima do acaso" = observado > limite, calculado sobre o **ano inteiro**; a marca se repete nas linhas mensais.
  A mesma fórmula roda na Gold e na referência (A6 exige zero divergência), por isso a aproximação normal e não o quantil
  binomial exato.
- **G3, item faltante:** para cada atendimento rejeitado por `out_of_stock`, o item de estoque da ficha cujo **saldo
  disponível** (saldo menos o comprometido por atendimentos aceitos ainda fora de preparo, RN-39) era menor que
  ficha × quantidade pedida; o saldo vem da soma dos movimentos até o instante da rejeição. O tempo até a próxima reposição
  é o intervalo até o próximo movimento de tipo reposição do item (RN-40).

### Orquestração, ambiente e custo

- **Job `lakehouse_run`, disparo manual** (Q2): tarefa 1 pipeline, tarefa 2 conferências. Concorrência máxima **1**. Você
  dispara depois de ver o sync do Airbyte terminar. O ADF não entra.
- **Ambiente:** só `dsv` na Azure; catálogo, caminho da landing, workspace e `cutoff_ts` em variáveis do bundle e do Terraform.
  O `prd` não existe até você decidir.
- **Compute (D13):** serverless em tudo; falha → Lakeflow em cluster clássico de uma máquina; cota bloqueou → **para**.
- **Custo:** teto US$ 25. Tabela de preços de referência (`eastus2`, Premium, 2026-11-30): serverless interativo US$ 0,95/DBU,
  automatizado US$ 0,45/DBU. **O consumo em DBU não está estimado**; a task do serverless mede uma execução de amostra e
  projeta o total antes de qualquer execução completa. Regra de parada: ao chegar a US$ 15 (60%), o agente para e pergunta.
- **Retenção:** a landing inteira fica até o fim do projeto; Bronze, Silver e Gold são recriáveis a partir dela.

**Ordem e dependências (relógio)**

- Antes da conta: PRD → tasks → matriz e referência (consultas) → contrato (especificação) → prova do Airbyte com MongoDB.
  A abertura da conta depende também de Warehouse e Kappa prontos (ADR 015).
- Com a conta: **prova do serverless** → `apply` (com `plan`, estimativa e ok) → sync (você) → Bronze → Silver → Gold →
  conferências → veredito → *teardown*.

## Testing Decisions

**O que é um bom teste:** compara comportamento observável (contagens, somas, valores de G1 a G3) com a referência calculada
na origem, e não a implementação das transformações. Cada critério abaixo vira critério de aceite de task.

**Não há prova de código antes da conta (D4).** Isso inclui Terraform, bundle e pipeline. A validação é a execução real na
conta mais as conferências. O `/validar` roda só o que é Python puro (por exemplo, o lint do contrato ODCS e o gerador da
referência). Teste do Spark/Lakeflow em máquina local não está planejado.

| Critério | Como é medido | Onde |
|---|---|---|
| A1 G1 = atendimentos encerrados | diferença de chaves entre G1 e a lista de chaves da referência (faltando e duplicadas) | Job, tarefa 2 |
| A2 receita pedida e perdida por mês, cidade e causa | `full outer join` Gold × referência, `abs(diff) = 0,00` | Job |
| A3 toda perda com causa e responsável; cascata herda | contagem de perdidos sem causa = 0; amostra da cascata contra a referência | Job |
| A4 controlável + cliente = total | soma, por mês, igual a R$ 0,00 | Job |
| A5 posição na janela calculada | contagem de atendimentos com posição nula ou `sem janela` = 0 (o aviso da pergunta 9 não derruba o pipeline, mas faz o A5 falhar) | Job |
| A6 G2 e a marca "acima do acaso" | tabela G2 × referência, 0 divergências | Job |
| A7 item faltante em toda ruptura | 100% das faltas com item igual ao da referência | Job |
| A8 status em instante qualquer | amostra fixa (atendimento, instante, status esperado) da referência | Job |
| A9 reprodutibilidade | hash por tabela Gold na execução 1 e na 2, sem dado novo, iguais | Job (2 execuções) |
| C1 contrato | esquema da Silver real = ODCS (fora do veredito) | Job |

- **Referência congelada:** gerada localmente, uma vez por `cutoff_ts`, com as consultas versionadas em `azure/matrix/`.
  Cada consulta roda em transação somente leitura; o relatório grava só contagens, totais e chaves.
- **Evidência:** cada task fecha com `/validar`, evidence-gate e `revisor-codigo`; as de conta guardam as saídas das
  conferências em `evidencias/tasks/<id>/` (**só agregados**).
- **Veredito (D11):** *resolve* = A1 a A9; *resolve parcialmente* = A1 a A4 e A9 passam e falha algum de A5 a A8; *não
  resolve* = falha em A1 a A4 ou A9. Quem muda consulta, esperado ou tolerância para passar invalida o veredito.
- **Pendente com a conta:** tudo acima, exceto o lint do contrato e a referência local. A task correspondente carrega o
  critério como **pendente com a conta**, nunca verde.

## Out of Scope

- Retenção, coortes, nota, comentários e cardápio; atraso e espera do motorista (D1, D10).
- Modelo de previsão e classificação de comentários (D12). Primeira evolução: prever quais itens de estoque acabam antes da
  próxima reposição.
- As 18 tabelas do Postgres fora da D14 e **todo o Oracle**.
- Regeração do histórico e mudança no gerador ou no simulador (D0).
- Validação de código antes da conta (D4); Free Edition na Azure (D5).
- Camada de consumo: painel, aplicativo, Genie, Power BI (D2).
- Agendamento ligado, ADF no Lakehouse, alertas por e-mail ou Teams.
- Ambiente `prd` e a esteira de CD (projeto `github-cd`).
- AWS e GCP (herdam o problema, não o código).
- Cofre (Key Vault): N/A (mesma decisão da D18 do Warehouse).

## Further Notes

**Decisões de detalhe do PRD a confirmar com você (não vieram do grill):**

1. **Referência congelada enviada ao ADLS** (`reference/`), para a tarefa 2 do Job comparar dentro do Databricks, já que o
   Postgres local não é alcançável da nuvem. Alternativa: um script local que lê a Gold pelo SQL warehouse e compara com o
   Postgres (sem subir nada, mas as conferências saem do Job). Recomendo a primeira, por manter a Q2.
2. **Contrato ODCS da Silver:** sim, um arquivo, esquema = a tabela T2, escrito antes da conta e conferido na conta (C1).
3. **Colunas omitidas da Silver**, em especial `customer_id` de `orders` (a Bronze guarda; a Silver não leva).
4. **Fórmula do "acima do acaso"** (aproximação normal, z = 3,0902, `p` global controlável) e a definição de horário e posição
   da perda.
5. **Recurso do workspace:** resource group próprio do Lakehouse (destruir o Lakehouse não derruba a landing) ou o da base.
6. **Nome do agente:** mantido `cliente-retencao` (renomear quebra referências em arquivos do `azure-warehouse`, que não
   posso alterar); a descrição passa a dizer "pedidos perdidos".

**Riscos principais:** serverless em conta de teste sem garantia documentada; relógio de 30 dias acoplado a três projetos;
escrever o código sem ensaio (D4); número JSON do Airbyte virando `DOUBLE` (mitigado na história 13); `DELETE` físico na
fonte apagaria atendimento da Silver (o simulador deve ser confirmado; um `d` inesperado vira aviso); prova do Airbyte com
MongoDB ainda não feita; a maior fatia da perda (recusa) é sorteada, então o resultado de P4 pode ser "nenhum restaurante
acima do acaso" (resultado válido).

**Premissas a reconfirmar:** preço do serverless em `eastus2`; crédito exato da free account (lido no cadastro); dados da
origem inalterados desde a medição de 2026-11-30.

**Pendências fora do PRD:** matriz do veredito (esqueleto criado nesta fase); freio mecânico do disparo do Job
(`agent-policies`, task própria); lembrar você de voltar à janela do `regeracao-f5` ao fechar o projeto.

**Revisão adversarial do PRD:** a decidir com você (manual, a cargo do usuário; a crítica pode ser salva em `02b-judge.md`).
