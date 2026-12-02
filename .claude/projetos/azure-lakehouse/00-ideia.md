# 00 — Ideia: azure-lakehouse

## Ideia (palavras do usuário, 2026-11-29)

> Projeto: azure-lakehouse (novo; não retomar azure-warehouse nem regeracao-f5).
> Objetivo desta sessão: só a ideia e o grill (/grill-with-docs), em português, uma pergunta por vez, com
> recomendação e em linguagem simples. Não gerar PRD, harness nem tasks nesta sessão, e não implementar.
>
> Resolver no grill, nesta ordem:
> 1. O efeito de retenção não está no gerador: o simulador sorteia o cliente ao acaso. Decidir o que muda no
>    gerador e no histórico (pendência para o regeracao-f5; não executar).
> 2. Como validar o Lakehouse sem conta Azure (ADR 015), já que o acesso do Databricks Free Edition ao ADLS não
>    foi testado.
> 3. O que reaproveitar de shared/pipeline, escrito para o modelo antigo.
> 4. Se e como o perfil de restaurante do MongoDB chega ao storage (o roadmap e a ADR 014 divergem). O Kappa
>    precisa do identificador e das janelas.
> 5. Critérios de aceite mensuráveis, em matriz (dias sem pedido que definem churn, tamanho mínimo da diferença
>    de recompra).
> 6. Classificação dos comentários e modelo de churn: o que entra na v1.
>
> Regras: nada toca a Azure; bancos locais são produção; não ligar gerador, simulador nem Airbyte; não alterar
> arquivos do azure-warehouse nem do regeracao-f5; commit e push só com meu ok.

**Fontes (não duplicadas aqui):**
[seção 2 de OBJETIVOS_DE_NEGOCIO_POR_ARQUITETURA.md](../../../shared/docs/OBJETIVOS_DE_NEGOCIO_POR_ARQUITETURA.md),
[roadmap, Fase 1](../../../shared/docs/ROADMAP_ARQUITETURA_MULTICLOUD.md),
[ADR 014](../../../docs/adr/014-ingestao-batch-pelo-airbyte-e-debezium-so-no-kappa.md),
[ADR 015](../../../docs/adr/015-orquestrador-e-relogio-da-free-account-azure.md),
[ADR 021](../../../docs/adr/021-problema-do-kappa-falhas-sistemicas.md),
[grill do azure-warehouse](../azure-warehouse/01-grill.md) (D5, D8, D9, D16, D23).

## Problema de negócio

> **Mudou no grill (2026-11-30, ADR 022):** agora é **pedidos perdidos**. O texto abaixo e a tabela de tipo de projeto
> registram o ponto de partida; o vigente está no [01-grill.md](01-grill.md).

Retenção do cliente e qualidade percebida (Produto/CRM): "por que o cliente para de pedir?". Agente-cliente:
`cliente-retencao` (já existe, somente leitura).

## Fatos levantados antes do grill (2026-11-29)

- O simulador sorteia o cliente de forma uniforme na cidade (`shared/gen/simulator/purchase.py`,
  `_pick_customer`); a demanda é fixada por cidade e hora (`parameters.yaml`, `demand`), não por cliente.
- Os 20 mil clientes têm `signup_date` espalhado nos anos anteriores ao histórico (F5.6 do modelo físico): não
  há entrada de clientes novos durante o ano simulado.
- O histórico de 1 ano já foi gerado (task 15 do `regeracao-f5`, done) com essa regra uniforme.
- `shared/pipeline/` é do modelo antigo (domínios invertidos pela ADR 006, fontes Kafka e MySQL que não existem
  mais).

## SI Assessment

Nível: **a** (derivado dos invariantes do `CLAUDE.md`; **confirmado pelo usuário em 2026-12-02**), dado 100% sintético. Sem
`[AVISO_LGPD]` nem `rules/pii.md`. Valem `rules/seguranca.md` e os invariantes: não imprimir registros crus de
`customers`/`drivers` (só contagens e agregados), bancos locais tratados como produção, nunca escrever em PRD.
Ponto de atenção próprio deste projeto: o texto livre dos comentários de avaliação é sintético, mas a mesma regra
de não expor registro cru vale para exemplos em docs e PRs.

## Tipo de projeto

**c**, pipeline de dados em nuvem (Azure), arquitetura Lakehouse:

| Item | Previsto (a confirmar no grill) |
|---|---|
| Ingestão | Airbyte local → landing JSONL no ADLS (ADR 014), a mesma landing do Warehouse (D5 do azure-warehouse) |
| Processamento | Databricks Free Edition (Lakeflow/DLT, Unity Catalog), Bronze → Silver → Gold |
| Consumo | Power BI / AI/BI Genie (roadmap) |
| IaC | Terraform só para recursos Azure; DAB para o Databricks |

## Runtime Pipeline (gate 4a)

| Campo | Valor |
|---|---|
| Runtime | databricks |
| Declaração | herdada do azure-warehouse (2026-11-11); confirmada no grill (Azure Databricks serverless, D5 e D13) |
| AI-DEV-KIT (gate 4a-bis) | **sim**, confirmado pelo usuário em 2026-12-02 |

## Git

Branch atual: `feat/planejamento-conta-azure` (o azure-warehouse decidiu manter as três arquiteturas da Azure
nela). Nenhum commit nesta sessão sem o ok do usuário. Os arquivos sem commit do `regeracao-f5` no working tree
não são tocados.

## Próximos passos

1. `/grill-with-docs`, uma pergunta por vez, na ordem dos 6 pontos acima.
2. `harness-define` salva em `01-grill.md` (sessão futura; fora do escopo desta).
