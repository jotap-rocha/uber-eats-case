# 022 — Lakehouse: pedidos perdidos, no Azure Databricks serverless

**Status:** Aceita (decisões 3 a 6 **revistas pela [ADR 023](023-lakehouse-no-free-edition-com-landing-no-minio.md)**: o Lakehouse roda no Free Edition, com landing no MinIO)  
**Data:** 2026-12-01  
**Autores:** time  
**Revisa:** a decisão 5 da [ADR 015](015-orquestrador-e-relogio-da-free-account-azure.md) (só para o Lakehouse da Azure) e
o invariante do `CLAUDE.md` que previa o Databricks Free Edition sem Terraform (só para a Azure)

---

## Contexto

O objetivo do Lakehouse era a **retenção do cliente** ("por que o cliente para de pedir?"). No grill do projeto
`azure-lakehouse` (2026-11-29 a 2026-12-01, decisões D0 a D14 de
[01-grill.md](../../.claude/projetos/azure-lakehouse/01-grill.md)), medições somente leitura no Postgres local mostraram
que a base não sustenta o problema:

1. A volta em 30 dias é a mesma com ou sem experiência ruim (87,1% a 87,4%): o simulador sorteia o cliente ao acaso.
2. A diferença de nota e de rejeição entre restaurantes é a que o acaso produziria.
3. Os 62.593 comentários têm 8 textos distintos.

O usuário decidiu **não gerar os dados de novo**. A mesma base tem, por outro lado, perda com causa e valor: R$ 3,50 mi de
R$ 40,94 mi em itens não chegaram ao cliente, e há mecanismos reais (a falta de estoque triplica com o tamanho do
atendimento e se concentra no fim das janelas).

Além disso, o Lakehouse previa o Databricks Free Edition, hospedado na AWS, cujo acesso ao ADLS nunca foi testado.

## Decisão

1. **O problema do Lakehouse passa a ser "pedidos perdidos: a receita que não entrou"**, nas três nuvens. O texto vigente
   (definições, perguntas P1 a P5, tabelas G1 a G3 e critérios A1 a A9) está na seção 2 de
   [`OBJETIVOS_DE_NEGOCIO_POR_ARQUITETURA.md`](../../shared/docs/OBJETIVOS_DE_NEGOCIO_POR_ARQUITETURA.md).
2. **A entrega termina em tabelas prontas para autoatendimento.** Camada de consumo (painel, aplicação) fica para depois.
   Modelo de previsão e classificação de comentários ficam fora da v1.
3. **Na Azure, o Lakehouse roda num workspace Azure Databricks**, criado por Terraform em `azure/infra/lakehouse/`, dentro
   da free account, lendo o ADLS por *external location* com identidade gerenciada. Sem Free Edition.
4. **Compute serverless desde o início:** pipeline Lakeflow, notebook, job e SQL warehouse 2X-Small. Se o serverless
   falhar na conta, tenta-se o Lakeflow em cluster clássico de uma máquina; se a cota de vCPUs bloquear, o agente para e o
   usuário decide sobre migrar para o pagamento conforme o uso (que remove o limite de gasto e **não está aprovado**).
   Teto do Lakehouse: **US$ 25**.
5. **Nada é validado antes da conta.** Para o Lakehouse, o que fica pronto antes é o planejamento (PRD, tasks, matriz); o
   código é escrito durante a free account. A exceção é a prova local do Airbyte com o MongoDB.
6. **Código novo em `azure/lakehouse/`**, com bundle próprio. `shared/pipeline/` fica congelada como referência e é
   removida quando as três arquiteturas da Azure fecharem.
7. **A Bronze lê 11 conjuntos** da landing: `orders`, `restaurant_orders`, `order_items`,
   `restaurant_order_status_transitions`, `deliveries`, `restaurants`, `cities`, `product_recipes`, `stock_items`,
   `stock_movements` (Postgres) e `restaurant_profiles` (MongoDB, pelo Airbyte, por change stream). O Oracle fica fora; na
   Silver entram só as janelas de funcionamento do perfil, e o endereço de entrega não passa da Bronze.

## Alternativas consideradas

| Alternativa | Por que não |
|---|---|
| Manter a retenção, com regeração do histórico e efeito plantado no gerador | o usuário descartou gerar dados de novo |
| Manter a retenção sobre a base atual (tabela de churn) | o resultado seria nulo: nenhum modelo acertaria mais que o acaso |
| Promessa de entrega (atraso sobre o prazo) | sinal real, mas de pouco retorno de negócio |
| Databricks Free Edition lendo o ADLS | acesso não documentado, workspace fora da Azure |
| All-purpose e job cluster desde o início | a free account limita a 4 vCPUs e pode não subir cluster, o que tiraria o Lakeflow |
| Landing simulada no Free Edition para validar antes da conta | o usuário preferiu escrever o código na hora |
| Notebooks PySpark no lugar do Lakeflow | perde o CDC declarativo e as *expectations* |

## Consequências

### Positivas

- Cada pergunta do cliente tem uma tabela e um critério comparável com a origem.
- A tabela de rupturas reconstrói o item faltante, que o sistema não grava: na origem, 2.660 de 2.660 faltas se explicam.
- Nenhuma mudança no modelo, no simulador ou nos dados.
- Nenhum dado de cliente ou de motorista entra no Lakehouse.

### Negativas / Tradeoffs

- A maior fatia da perda (recusa do restaurante) é sorteada: a análise vai mostrar que não há culpado.
- Escrever o código consome dias dos 30 da free account, sem ensaio.
- O serverless custa mais por DBU e não mostra a operação de clusters.
- A AWS e a GCP herdam o problema novo.

### Riscos

- **Serverless em conta de teste sem garantia documentada.** Mitigação: é a primeira task na conta (meio dia), com a ordem
  de falha do item 4.
- **Prova local do Airbyte com o MongoDB** ainda não feita.
- O agente `cliente-retencao` descreve o problema antigo até ser reescrito.

## Revisão

Esta ADR deve ser revisada se:

- o serverless e o cluster clássico falharem na free account;
- sobrar prazo e crédito para a previsão de ruptura antes da próxima reposição (primeira evolução);
- o histórico for gerado de novo com um mecanismo que sustente retenção.

## Impacto em SI/LGPD

Todo dado é sintético. O Lakehouse não ingere o Oracle (cadastro de pessoas). `deliveries` traz endereço e coordenadas,
que ficam na Bronze e não passam para a Silver.
