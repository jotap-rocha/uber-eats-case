---
# Pergunta que responde: "como o SQL e os testes do Warehouse da Azure devem ser escritos?"
# Quem lê: qualquer agente que edite scripts do Synapse ou os testes de apoio; o `revisor-codigo`.
# Fonte: PRD azure-warehouse (.claude/projetos/azure-warehouse/02-prd.md), ADRs 014-016.
paths:
  - "azure/sql/**"
  - "azure/tests/**"
---

# Warehouse Azure — SQL do Synapse e testes

Scripts em `azure/sql/` rodam **dentro do Synapse Dedicated SQL Pool** (DW100c). Valem os invariantes do
`CLAUDE.md`; aqui ficam só as regras que o agente esquece ao editar SQL.

## Scripts

- **Numerados (`NNN_nome.sql`, 3 dígitos) e idempotentes**, aplicados com `sqlcmd`. Só os numerados entram no lint; os legados sem número são referência. Aplicar duas vezes não muda o estado.
- Três schemas: `stg`, `dw`, `ctl`. Sem medalhão no Synapse.
- **Proibido no Dedicated:** trigger, UDF escalar, `MERGE` fora do que o pool suporta (confirmado no teste do
  Synapse, D19). O lint `sqlglot` (dialeto T-SQL) em `azure/tests/` barra o que dá para barrar sem conta; SQL dinâmico em literal ou variável só gera aviso e exige revisão humana.
- Valor monetário em **`DECIMAL`** com precisão e escala do modelo físico. Nunca `FLOAT`.
- `stg`: **HEAP** com `DISTRIBUTION = ROUND_ROBIN`; uma linha por evento; campos `cdc_operation`,
  `cdc_commit_ts`, `cdc_sequence`, `cdc_source_system` (`_ab_cdc_*` mapeados; `cdc_operation` só `u` ou `d`: linha não apagada vira `u`, snapshot incluso, porque o Airbyte não distingue snapshot de insert; decisão de 2026-11-23).
- **UTC na `stg`.** O D-1 é calculado no `dw` com `AT TIME ZONE 'E. South America Standard Time'`
  (nome Windows; `America/Sao_Paulo` não é aceito).
- Deduplicação no `dw` pela chave do evento: `source_system` + tabela + PK + `cdc_sequence`.

## Carga e `ctl`

- A carga **falha sem marcar o `ctl`** em: arquivo ilegível ou erro do `COPY INTO`, coluna ou envelope diferente,
  landing ≠ `stg` + rejeitadas, rejeitadas > 1% do lote, soma monetária da `stg` ≠ origem.
- Estados do `ctl`: descoberto, carregando, carregado, rejeitado, aplicado, falhou. O arquivo só vira
  **aplicado depois do `dw`**.
- Reprocessar = apagar o lote da `stg` e recarregar. A estrutura aplicada pela esteira nunca carrega dado.

## Testes (`azure/tests/`)

- Gate leve: `ruff` + `pytest` + lint `sqlglot`. Sem Docker.
- Gate pesado, **só para as 5 peças de lógica pura** (dedup, estados do `ctl`, rejeição e limite de 1%,
  reconciliação monetária, hash do SCD2): `pytest -m sqlserver`, container SQL Server `--rm`, **sem volume
  nomeado**, nunca junto com o Airbyte ou o simulador. Ele **não prova** `COPY INTO`, CTAS, distribuição,
  restrições do `MERGE` nem `OPENJSON` no DW100c: isso é do teste do Synapse (D19), com a conta.
- Fixtures 100% sintéticas, com valores-sentinela. **Nenhum registro cru** de `customers`/`drivers` em
  fixture, log, saída de `sqlcmd` ou evidência: só contagens, schemas e agregados.
- Critério que depende da conta Azure fica **pendente com a conta** na task; nunca marcado verde.

## Conflito

Se uma regra aqui divergir do PRD ou de uma ADR, o PRD/ADR vence: pare e avise o usuário.
