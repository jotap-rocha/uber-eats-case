# 01 — Grill e requisitos: azure-lakehouse

**Status:** grill concluído (2026-11-29 a 2026-12-01); estruturado pelo `harness-define` em 2026-12-02, sem reabrir as
decisões D0 a D15. Onde a D13 substitui o compute da D6, vale a D13.

Este arquivo tem duas partes: **Requisitos estruturados** (abaixo, para o PRD) e **Registro do grill** (evidência e
decisões D0 a D15, mais adiante). A fonte do problema e das regras de aceite é a seção 2 de
[OBJETIVOS_DE_NEGOCIO_POR_ARQUITETURA.md](../../../shared/docs/OBJETIVOS_DE_NEGOCIO_POR_ARQUITETURA.md) e a
[ADR 022](../../../docs/adr/022-lakehouse-pedidos-perdidos-no-azure-databricks.md); não são duplicadas aqui.

# Parte 1 — Requisitos estruturados

## Contexto

### Problema

"Quanto da receita pedida não entra, por quê, e sobre quanto disso a empresa tem alavanca?" (D1, D3). Na base atual,
R$ 3,50 mi de R$ 40,94 mi em itens não chegaram ao cliente (8,6%). Substitui a retenção do cliente, que a base não
sustenta (ADR 022).

### Usuários

| Persona | Uso | Dor |
|---|---|---|
| Produto/CRM, agora dono das perdas (agente-cliente `cliente-retencao`, a reescrever na fase do harness) | Lê G1 a G3 em autoatendimento; cobra A1 a A9 | Não sabe quanto perde, por qual causa e quanto é controlável |
| Você (dono do projeto, `jotap-rocha`) | Dispara o Job, lê o veredito, decide custo e conta | Free account de 30 dias e teto de US$ 25 |

### Objetivos (MoSCoW)

**MUST:**
- Bronze com os 11 conjuntos da D14; Silver; Gold G1, G2 e G3 (D10).
- Critérios A1 a A9 medidos contra a referência calculada no Postgres, com o veredito da D11.
- Workspace Azure Databricks por Terraform, serverless, com *external location* por identidade gerenciada (D5, D13).
- Job do Databricks no bundle com pipeline Lakeflow e conferências A1 a A9 (Q2, abaixo).
- Prova local do Airbyte com o MongoDB, antes da conta (D9).
- Primeira task na conta: provar o serverless (D13).

**SHOULD:**
- *Expectations* do Lakeflow com a política bloqueia/avisa da pergunta 9.
- Comentários de tabela e coluna no Unity Catalog.
- Tabela de resultados das conferências (veredito e contagens) persistida.

**COULD:**
- Previsão de itens de estoque que acabam antes da próxima reposição (primeira evolução, D12).
- Camada de consumo (painel, Genie) e orquestração pelo ADF (D2; ver Q2).

### Out of Scope

Retenção, coortes, nota, comentários e cardápio; atraso e espera do motorista; modelo de previsão e classificação de
comentários; as 18 tabelas do Postgres fora da D14 e todo o Oracle; regeração do histórico (D0); validação de código
antes da conta (D4); camada de consumo (D2); Free Edition na Azure (D5); AWS e GCP (herdam o problema, não o código).

### Restrições

- Nada toca a Azure até as três arquiteturas da Azure estarem prontas sem conta (ADR 015); conta free de 30 dias.
- Teto do Lakehouse: **US$ 25**; reserva de 25% do crédito intocada; `apply` só com `plan`, estimativa e "ok".
- Serverless em conta de teste sem garantia documentada; se falhar, ordem da D13 (decisão de pagamento é do usuário).
- Código escrito durante a conta (D4); o histórico e o gerador ficam como estão (D0).
- Bancos locais são produção; sem gerador, simulador nem Airbyte ligados por este agente; PRD nunca recebe escrita direta.
- Não alterar arquivos do `azure-warehouse` nem do `regeracao-f5`; commit e push só com ok do usuário.

## Pipeline: 10 perguntas respondidas

Origem de cada resposta: **grill** (já decidida), **2026-12-02** (perguntada nesta fase) ou **derivada** (dos invariantes e
das decisões, sem pergunta).

1. **Fontes** (grill D14, ADR 014). Postgres local com 10 tabelas (`orders`, `restaurant_orders`, `order_items`,
   `restaurant_order_status_transitions`, `deliveries`, `restaurants`, `cities`, `product_recipes`, `stock_items`,
   `stock_movements`), por CDC do Airbyte; MongoDB com `restaurant_profiles`, por change stream do Airbyte. Formato: JSONL
   na landing do ADLS, a mesma do Warehouse. Contrato `cdc_*` na Bronze. Oracle fora.
2. **Schema** (derivada). Estável e conhecido: vem do modelo físico versionado (`shared/docs/modelagem/`). O perfil do
   MongoDB é semiestruturado (Bronze guarda o documento inteiro; só as janelas sobem para a Silver). Mudança de contrato da
   fonte volta para `/grill-with-docs` e, se afetar o modelo, vira ADR; a política de coluna inesperada na Bronze fica para
   o PRD.
3. **Volume** (grill, derivada). Histórico de 2025-11-10 a 2026-11-12: 400.743 pedidos, 17.945 clientes com pedido, 235
   restaurantes, 3.870 itens de estoque. O backfill é o próprio ano fechado (carga inicial única por data de corte); depois
   do corte não há dado novo (simulador desligado). Contagem por tabela a medir, só leitura, no PRD.
4. **Sensibilidade/PII** (grill D14, ADR 022). Dado 100% sintético; nenhum dado de cliente ou motorista entra; endereço e
   coordenadas de `deliveries` ficam na Bronze e não passam para a Silver. **Nível de SI "a" confirmado em 2026-12-02.**
5. **SLA** (2026-12-02). **Sob demanda sobre ano fechado**, com data de corte fixa; 1 a 3 execuções no projeto, disparadas
   por você. Prazo: execução completa (Bronze a Gold mais conferências) termina no mesmo dia, em **até 4 horas**. D-1 é
   objetivo de desenho, não meta operacional (como na ADR 015).
6. **Consumidores do Gold** (grill D2, D10). Autoatendimento em G1 a G3, por BI/SQL; o cliente é o agente `cliente-retencao`
   (a reescrever) e o usuário. Sem painel, API nem ML na v1.
7. **Owner/notificação** (2026-12-02). Dono: você. Falha vista na tela do Job e do pipeline; veredito A1 a A9 gravado numa
   tabela de conferências e no relatório de evidências. Sem e-mail nem Teams.
8. **Ambiente** (grill D5, D13). Nuvem: Azure Databricks serverless (workspace por Terraform, só `dsv`), ADLS e Unity
   Catalog. Migração futura: AWS e GCP têm stack própria (Fase 2 e 3), não herdam o código.
9. **Qualidade** (2026-12-02). **Bloqueia** (derruba a execução): chave do atendimento nula ou duplicada; motivo de perda
   sem causa na tabela fixa; valor de item nulo ou negativo; atendimento encerrado sem status final. **Só avisa** (conta e
   registra; nada é descartado): texto fora do padrão; janela do restaurante ausente (a posição vira "sem janela", visível
   no A5); atraso de chegada entre tabelas. Nenhuma linha é descartada em silêncio.
10. **Portabilidade** (derivada, invariante do `CLAUDE.md`). Código único, parametrizado por ambiente: catálogo, caminho da
    landing e workspace vão em variáveis do bundle e do Terraform, nunca em edição de nomes. Hoje só `dsv`; `prd` é decisão
    do usuário por fase. Replicação para outros clientes: N/A.

### Perguntas de orquestração e cofre (fora das 10, mas obrigatórias)

- **Q2, orquestração** (2026-12-02): **Job do Databricks, disparo manual**, declarado no bundle com duas tarefas (pipeline
  Lakeflow, depois conferências A1 a A9). O agendamento existe no código e fica desligado. Você dispara depois de ver o sync
  do Airbyte terminar. O ADF não entra no Lakehouse (não há pool a pausar); pode voltar como evolução.
- **Gate Databricks (AI-DEV-KIT)** (2026-12-02): **instalado, confirmado por você.**
- **Cofre** (2026-12-02): **N/A, sem Azure Key Vault.** Databricks lê o ADLS por identidade gerenciada, GitHub entra na Azure
  por OIDC; a única credencial é o SAS do Airbyte local (já existente pelo Warehouse, só escrita na landing, fora do git).
  Mesma decisão da D18 do Warehouse; o cofre volta se algum serviço na nuvem precisar ler segredo.
- **Nuvem:** `cloud: azure`, free account (teardown e custo viram requisito; ADR 015, teto da D6/D13).

## Medallion Gates: validação

- **T1 entidades:** 11 conjuntos (D14), listados na pergunta 1.
- **T2 colunas/amostra:** pendente. Vem do modelo físico (DDL); o PRD lista as colunas lidas por conjunto.
- **T3 `_source_system`:** `postgres` (10 conjuntos) e `mongodb` (`restaurant_profiles`), no campo `cdc_source_system`.
- **T4 formato da fonte:** JSONL na landing do ADLS (Airbyte).
- **T5 camada-alvo:** multi (Bronze, Silver e Gold no mesmo projeto, motor Lakeflow, D7).
- **T7 JSON aninhado:** sim, só o `restaurant_profiles`: Bronze com o documento inteiro, Silver normaliza só as janelas.
- **T8 Genie/NL:** não na v1 (camada de consumo fora, D2).
- **Contrato dual:** ingestão Bronze sim (`cdc_operation`, `cdc_commit_ts`, `cdc_sequence`, `cdc_source_system`); ODCS na
  Silver: a decidir no PRD.
- **Semântica/ontologia:** N/A; a tabela fixa motivo → causa → responsável (D3) é a semântica do projeto.

### Bronze

Fiel à fonte, sem tipagem de negócio nem `COALESCE` (D8); endereço e coordenadas ficam aqui. Deduplicação at-least-once do
Airbyte (ADR 014) por chave e posição do log: a Silver aplica `APPLY CHANGES`. Detalhe de schema rescue: PRD.

### Silver

Normaliza e tipa os 10 conjuntos do Postgres; do MongoDB só as janelas por restaurante. Aplica a tabela motivo → causa e
resolve a cascata (RN-34). Reconstrói o estado do atendimento no tempo (A8, RN-18). Sem endereço nem coordenadas.

### Gold

G1 (atendimentos), G2 (restaurantes por mês, com esperado pelo acaso e limite de 99,9% sobre o ano), G3 (rupturas, item
faltante reconstruído, RN-38 e RN-39). Descrições no catálogo para o autoatendimento. Sem camada semântica na v1.

## Especificações implícitas detectadas

- **Lente 2, concorrência:** N/A. Um único Job, disparado por uma pessoa; sem escrita concorrente na Gold. O PRD limita a
  uma execução simultânea.
- **Lente 3, idempotência:** coberta pelo **A9** (rodar de novo sem dado novo não muda número).
- **Lente 4, quem dispara:** só você; o agente nunca dispara a carga, o Airbyte nem o Job (ADR 015, invariantes).
- **Lente 10, contrato da fonte mudando:** ver pergunta 2; mudança volta ao grill e, se tocar o modelo, vira ADR.
- **Lente 9, ciclo de vida:** N/A para dado (sintético, sem expiração); o *teardown* do workspace ao fim da conta é requisito
  de custo (pergunta 8, nuvem free).
- **Lente 1, falha de dependência externa:** coberta pela ordem de falha do serverless (D13).

## Critérios de sucesso mensuráveis

- **A1 a A9** da D11, com as tolerâncias da seção 2 dos objetivos (0 linhas, R$ 0,00, 100% em A7); veredito *resolve* =
  A1 a A9.
- **Prazo:** execução completa em até 4 horas.
- **Custo:** gasto do Lakehouse até **US$ 25**, dentro da reserva de 25% da conta.
- **Serverless provado** na primeira task na conta (meio dia).

## Próximo passo

Rode `harness-design` para gerar o PRD e montar o harness (fora desta sessão).

---

# Parte 2 — Registro do grill (D0 a D15)

## Evidência da base (leitura local, 2026-11-29 e 2026-11-30)

Somente leitura no `postgres-ubereats` (transação `default_transaction_read_only=on`), só agregados. Histórico de
2025-11-10 a 2026-11-12: 400.743 pedidos, 17.945 clientes com pedido, 235 restaurantes.

| Medida | Resultado | Leitura |
|---|---|---|
| Volta em 30 dias por experiência | 87,4% atrasado, 87,1% cancelado/não entregue, 87,3% incidente procedente, 87,1% sem problema | Efeito nulo: o cliente é sorteado ao acaso (`purchase.py`, `_pick_customer`) |
| Estreia por mês | 12.131 no mês 1, 3.438 no mês 2, ~190/mês depois | Coortes calculáveis, sem nada a explicar |
| Nota e rejeição entre restaurantes | Desvio igual ao do acaso (0,047 x 0,045; 0,50 x 0,49) | Nenhum restaurante "ruim" de verdade; nota sorteada por pesos fixos (`aftersales.py`, `_rating`) |
| Comentários | 62.593 comentários, 8 textos distintos, escolhidos pela faixa da nota | Classificação de texto trivial |
| Atraso sobre o prometido | 49,7% das entregas; mediana do desvio 0 min, p90 +13 min; 7h-10h: 61% e espera da retirada 14,4 min x 8,9 no pico | Sinal real (frota fora do pico), mas sem efeito a jusante relevante |
| Valor dos atendimentos não concretizados | R$ 3,50 mi de R$ 40,94 mi em itens (8,6%) | Ver D1 |
| Ruptura de estoque (`out_of_stock`) | 0,30% em atendimento de 1 unidade a 0,86% em 8+; picos às 12h-13h e 20h | Mecanismo real: política de reposição (`kitchen.py`, `restock_restaurant`) x demanda |
| Cancelamento por atraso do restaurante | 0,69% a 0,98% conforme o tamanho do atendimento | Mecanismo real |

## Decisões

| # | Tema | Decisão | Por quê |
|---|---|---|---|
| D0 | Regerar o histórico | **Não.** O histórico atual fica como está; nenhuma pendência de gerador para o `regeracao-f5` sai deste projeto | Decisão do usuário (2026-11-29) |
| D1 | Problema de negócio do Lakehouse | **Pedidos perdidos: a receita que não entrou.** Substitui "retenção do cliente e qualidade percebida" (seção 2 de `OBJETIVOS_DE_NEGOCIO_POR_ARQUITETURA.md`). Quanto da receita pedida não se concretiza, por qual causa, quanto é evitável e quais atendimentos vão falhar | A base não sustenta churn (efeito nulo, ver evidência); pedido perdido tem dinheiro na mesa, mecanismos reais (estoque, atraso do restaurante) e não invade Warehouse (dinheiro que entrou) nem Kappa (falha em minutos). Usuário de acordo em 2026-11-30. **Vira ADR** e exige reescrever a seção 2 e o agente `cliente-retencao` |
| D3 | Definição de atendimento perdido | **Grão: atendimento** (pedido é agregação). **Perdido:** recusado ou cancelado antes da retirada, ou retirado com a entrega falhada (`driver_unable`, `customer_absent`). **Valor:** soma dos itens (`order_items.total_amount`), sem taxa de entrega nem gorjeta. **Causa e responsável** por tabela fixa: `out_of_stock`, `restaurant_late`, `restaurant_declined`, `restaurant_issue`, `analysis_timeout` → restaurante; `driver_unable` → plataforma; `customer_request`, `customer_absent` → cliente; `other_restaurant_dropped` herda a causa do outro atendimento (RN-34). Perda "que não depende do cliente" separada de "previsível" (resultado do modelo, não coluna da definição). Termo: **perda controlável** (causa do restaurante ou da plataforma, em reais, no ano); "evitável" não se usa no Lakehouse porque já é do Kappa (ADR 021: pedidos perdidos depois do alerta) | Causas são por restaurante; pedido com dois restaurantes perde só um; taxa de entrega contaria em dobro e dinheiro cobrado é do Warehouse. Usuário de acordo em 2026-11-30 |
| D4 | Validação antes da conta | **Nenhuma validação de código antes da conta.** O que fica pronto antes é o **planejamento** (PRD, tasks, matriz); o código do Lakehouse é escrito durante a free account. Rejeitada a proposta de landing simulada num Volume do Free Edition com export somente leitura do Postgres | Decisão do usuário (2026-11-30). **Revisa a ADR 015, item 5, para o Lakehouse** (lá: código "pronto e validado sem conta"): entra na ADR do fim do grill. Custo: dias do relógio de 30; escrever no Free Edition não gasta crédito Azure |
| D5 | Onde roda o Lakehouse da Azure | **Workspace Azure Databricks** dentro da free account, criado por Terraform (`azure/infra/lakehouse/`), lendo o ADLS por *external location* com identidade gerenciada. **Sem Free Edition** na Azure. Todo `apply` com `plan`, estimativa e "ok" | Decisão do usuário (2026-11-30). É a decisão que o `CLAUDE.md` reserva a ele. Elimina o risco do Free Edition (hospedado na AWS) ler o ADLS. **Revisa:** invariante do `CLAUDE.md` (Free Edition, nenhum workspace por Terraform) e a linha do Lakehouse no roadmap, para a Azure: entra na ADR do fim do grill |
| D6 | Compute e teto de custo (**o compute foi substituído pela D13; o teto de US$ 25 vale**) | **All-purpose** no desenvolvimento, **job cluster** na execução "de produção". Teto do Lakehouse: **US$ 25**. Rejeitada a proposta de só serverless. Em aberto: o que fazer se a cota da free account (4 vCPUs) impedir cluster clássico; pipeline Lakeflow não roda em all-purpose | Decisão do usuário (2026-11-30). Preços de tabela em `eastus2`, Premium, por DBU (API pública da Azure, 2026-11-30): all-purpose US$ 0,55, jobs US$ 0,30 (mais a VM; DS3 v2 US$ 0,229/h); serverless interativo US$ 0,95, automatizado US$ 0,45 (VM inclusa) |
| D7 | Motor do medalhão | **Lakeflow (DLT)** para Bronze, Silver e Gold, em compute de pipeline próprio (uma máquina); all-purpose para exploração; job cluster para o que fica fora do pipeline (modelo, conferências). Rejeitados notebooks PySpark com Auto Loader | Decisão do usuário (2026-11-30): o roadmap prevê, `shared/pipeline` já usa e vale mais no portfólio (`APPLY CHANGES`, *expectations*) |
| D8 | `shared/pipeline/` | **Reescrever em `azure/lakehouse/`**, com bundle próprio apontando para o workspace Azure; **pasta antiga congelada** como referência, removida quando as três arquiteturas da Azure fecharem. Reaproveita só padrões (`read_files`, `APPLY CHANGES`, molde da Silver, comentários no catálogo) | Escrito para o modelo antigo (README da pasta); Kafka, MySQL e MinIO saíram; `COALESCE` que inventa valor distorceria a perda. **Revisa** o roadmap ("Silver/Gold mantidos como já implementados") e o `CLAUDE.md` (Lakehouse em `shared/pipeline/`): entra na ADR |
| D9 | Perfil de restaurante (MongoDB) | **Entra:** Airbyte local, change stream, mesma landing do ADLS, contrato `cdc_*`. Bronze com o documento inteiro; Silver só com **janelas por restaurante**; cardápio parado na Bronze. Kappa reaproveita a cópia. Prova local do Airbyte com MongoDB é task antes da conta (local, não toca a Azure) | As janelas só existem no MongoDB e explicam o horário da ruptura; o cardápio não responde pergunta de perda. Resolve a pendência da ADR 021 e a divergência roadmap x ADR 014. Usuário de acordo em 2026-11-30 |
| D10 | Perguntas e tabelas | **P1** receita perdida por mês, cidade e restaurante; **P2** causa, responsável e perda controlável; **P3** horário em relação à janela; **P4** restaurantes com perda controlável acima do acaso; **P5** item faltante nas rupturas e tempo até a próxima reposição. Tabelas Gold: **G1** atendimentos (uma linha cada, concretizado ou perdido), **G2** restaurantes por mês (com esperado pelo acaso), **G3** rupturas (falta × item, **reconstruído**). Fora: coortes, nota, comentários, cardápio, atraso e espera do motorista | Medição na origem (2026-11-30, somente leitura): saldo = soma dos movimentos nos 3.870 itens; item faltante reconstruído em 2.660 de 2.660 faltas (1.763 com um item só), descontando o comprometido (RN-39; só pelo saldo, 1.001) |
| D11 | Critérios de aceite | Referência calculada direto no Postgres, mesma data de corte, sem atendimentos em andamento. **A1** G1 = atendimentos encerrados da origem (0 linhas); **A2** receita pedida e perdida por mês, cidade e causa (R$ 0,00); **A3** toda perda com causa e responsável, cascata herda (0); **A4** controlável + cliente = total (R$ 0,00); **A5** posição na janela em todos (0 sem posição); **A6** G2 e marca "acima do acaso" iguais à referência (0), limite de **99,9%** sobre o **ano inteiro**, nenhum marcado é resultado válido; **A7** toda ruptura com item faltante igual à referência (100%); **A8** status num momento qualquer, amostra fixa (0); **A9** rodar de novo não muda número (0). **Veredito:** resolve = A1 a A9; parcialmente = A1 a A4 e A9 passam e falha algum de A5 a A8; não resolve = falha em A1 a A4 ou A9 | Usuário de acordo em 2026-12-01 |
| D12 | ML e comentários | **Fora da v1** os dois. **Evolução registrada** (primeiro candidato se sobrar prazo e crédito após o veredito): prever quais itens de estoque acabam antes da próxima reposição | Falta de estoque é a própria checagem do aceite (prever ali repete a regra); atraso do restaurante tem sinal fraco (0,69% a 0,98%); recusa é sorteada; comentários são 8 textos. Corrige a proposta inicial de "prever no aceite". Usuário de acordo em 2026-12-01 |
| D13 | Compute (**substitui o compute da D6**; o teto de US$ 25 continua) | **Serverless desde o início:** Lakeflow serverless (Bronze, Silver, Gold), notebook serverless no desenvolvimento, job serverless na execução final, SQL warehouse serverless 2X-Small. **Em falha:** Lakeflow em cluster clássico de uma máquina; se a cota bloquear, parar e o usuário decide sobre pagamento conforme o uso (remove o limite de gasto; não está pré-aprovado). Teste do serverless é a primeira task na conta (meio dia) | Não depender da cota de 4 vCPUs para não perder o Lakeflow. Serverless em conta de teste **sem garantia documentada**. Usuário confirmou em 2026-12-01 |
| D14 | Escopo da Bronze | **11 conjuntos.** Postgres: `orders`, `restaurant_orders`, `order_items`, `restaurant_order_status_transitions`, `deliveries`, `restaurants`, `cities`, `product_recipes`, `stock_items`, `stock_movements`; MongoDB: `restaurant_profiles`. **Fora:** as outras 18 tabelas do Postgres e **todo o Oracle** (nenhum dado de cliente ou motorista). Endereço e coordenadas de `deliveries` ficam na Bronze e **não passam para a Silver** | Só o que P1 a P5 e A8 usam; a landing comum já tem o resto, então incluir depois é barato. Usuário de acordo em 2026-12-01 |
| D15 | Documentação | ADR 022, seção 2 dos objetivos, roadmap v2.5 e invariante do `CLAUDE.md` atualizados, sem commit. `cliente-retencao` fica para a fase do harness | Usuário de acordo em 2026-12-01 |
| D2 | Ponto final da entrega (vale para as três arquiteturas, a confirmar) | **Tabelas e indicadores prontos para autoatendimento** (self-service BI). Camada de consumo (painel, app) fora da v1, fica como evolução | Decisão do usuário (2026-11-30): "o dado tá disponibilizado, o que o cliente vai fazer com aquilo já não é problema meu" |

## Estado ao fim do grill (2026-12-01)

Os seis pontos pedidos e as pendências derivadas estão resolvidos (D0 a D15). Registrado na
[ADR 022](../../../docs/adr/022-lakehouse-pedidos-perdidos-no-azure-databricks.md).

**Pendências para as próximas fases:**

- ~~`harness-define`: estruturar este rascunho com as 10 perguntas obrigatórias de pipeline~~ (feito em 2026-12-02: Parte 1).
- Reescrever (e talvez renomear) o agente `cliente-retencao` na fase do harness; atualizar o roteador e o `CONTEXT.md`.
- Criar a matriz do veredito a partir de D11.
- Task antes da conta: prova local do Airbyte com o MongoDB.
- Primeira task na conta: provar o serverless na free account (D13).
- Checklist de encerramento: lembrar o usuário de voltar à janela do `regeracao-f5`. (A ADR 014 já está na `main`, conferido
  em 2026-12-02.)
