# Triagem da revisão adversarial do PRD (2026-11-13)

Revisores (manuais, prompt em [02b-prompt-judge.md](02b-prompt-judge.md)): [Gemini](02b-judge-gemini.md) e
[GPT](02b-judge-gpt.md). Consultivos; as decisões abaixo já estão incorporadas no [02-prd.md](02-prd.md).

## Conferido na documentação

| Alegação | Veredito |
|---|---|
| Gemini: o conector Azure Blob do Airbyte não aceita SAS | **Falsa.** SAS, Entra SP e Account Key; SAS "recomendado" ([docs](https://docs.airbyte.com/integrations/destinations/azure-blob-storage)). US 18 mantida |
| GPT: `AT TIME ZONE` usa nome Windows | **Verdadeira.** `sys.time_zone_info`; suportado no Synapse ([Learn](https://learn.microsoft.com/en-us/sql/t-sql/queries/at-time-zone-transact-sql?view=azure-sqldw-latest)). US 39 corrigida |
| GPT: `COPY INTO` aceita `FILE_TYPE='JSONL'` | **Existe na doc** (página compartilhada com Fabric); disponibilidade no pool dedicado a confirmar na D19. US 35 compara os dois caminhos |
| Gemini: `azuread_authentication_only` dispensa a senha | **Não confirmado** (Learn e PR do provider divergem). US 19 condicional a `terraform validate` |

## Decisões do usuário

| # | Pergunta | Decisão |
|---|---|---|
| 1 | Pool ligado após cancelamento manual do ADF | **Verificação manual + comando `az` de emergência**; sem watchdog (US 71) |
| 2 | Reconciliação monetária em CDC | **Estado final por PK na `stg` vs origem congelada**, `DECIMAL` (US 45) |

## Correções aceitas (sem decisão nova)

Ordem do pipeline (US 52), RBAC de leitura do estado do pool, `Until Paused`, chave determinística do evento (US 48),
máquina de estados do `ctl` (US 72), completude do lote (US 73), DELETE do Postgres (US 74), hash no SCD2 Oracle (US 75),
`ROUND_ROBIN` na `stg`, limites do seam SQL local + lint `sqlglot`, esclarecimento do slot (US 31), orçamento (US 76),
checklist de encerramento (US 77), matriz do veredito (US 78), D-1 às 08:00 como objetivo, critérios de aceite novos.

## Contestado e mantido

- Contingências dlt e Azure SQL Database (GPT 1.6/1.7): decisões do usuário (D19, D21), não a "restrição fixa" do
  prompt.
- Abrir a conta em fases (Gemini): contraria a D23.
- Fechamento/restatement de período e contrato numérico fino: etapa B.
