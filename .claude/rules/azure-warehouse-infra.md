---
# Pergunta que responde: "como a infraestrutura Terraform do Warehouse da Azure deve ser escrita e aplicada?"
# Quem lê: `iac-engineer`, `cloud-data-engineer`, qualquer agente que edite infra; o `revisor-codigo`.
# Fonte: PRD azure-warehouse (.claude/projetos/azure-warehouse/02-prd.md), ADRs 014-016, CLAUDE.md (custo).
paths:
  - "azure/infra/**"
---

# Warehouse Azure — infraestrutura (Terraform)

Valem os invariantes de custo e de ambiente do `CLAUDE.md`. Aqui ficam só as regras de edição.

## Estrutura

- Duas pastas: **`base`** (resource group, ADLS Gen2 com container `landing`, budget) e **`warehouse`**
  (Synapse, ADF, RBAC, leitura do Synapse na landing). A `warehouse` lê os outputs da `base`; destruir o
  Warehouse não derruba a landing. O state remoto tem bootstrap à parte.
- `azurerm` 4.x. `azure/infra/fase1-ingestao/` está **congelada como referência**: não editar.
- **Parametrizado por `env` (`dsv`/`prd`)**, com nomes derivados por sufixo. O prd é só outro `.tfvars` e outro
  state, nunca edição de nome no código. `terraform plan` com `env=prd` deve rodar sem mudar código.

## Segredos e state

- Nenhum segredo de runtime na nuvem: OIDC no GitHub, managed identity no ADF, Synapse só com Entra.
- Sem outputs sensíveis. `*.tfstate`, `*.tfvars` com valor real e `.terraform/` nunca vão ao git.
- O SAS do Airbyte é gerado pelo usuário via `az`, fora do Terraform.
- Placeholders para IDs de assinatura, tenant e conta em todo arquivo versionado.

## Custo e execução

- **Todo recurso de custo contínuo nasce com budget** (50/80/100% do crédito) no mesmo apply do primeiro
  recurso pago.
- `terraform apply`: só depois de `plan` + estimativa por hora e por dia + "ok" do usuário. O hook
  `agent-policies` pede confirmação. Apply em PRD é bloqueado: PRD só sai pela esteira, com tag.
- O pool do Synapse **nunca é destruído** durante o projeto, só pausado. Destroy e pausa nunca são
  automáticos (exceção única: o ADF pausa o pool no fim de uma carga disparada pelo usuário).
- O gatilho diário do ADF é declarado e fica **desligado**.
- Antes do apply, reconfirmar o preço do DW100c na região (planejado US$ 1,20/h em `eastus2`).

## Validação

- Gate: `terraform fmt -check` e `terraform validate` em `base` e `warehouse` (`init -backend=false`), mais
  `plan` offline com `env=prd`. `terraform test` para as convenções de nome por `env`.
- Dúvida aberta do PRD: se o provider permite Synapse sem senha SQL (US 19), confirmar com
  `terraform validate`, nunca por suposição.
- `plan` e `apply` contra a assinatura real só existem depois da conta: critério **pendente com a conta**.

## Conflito

Se uma regra aqui divergir do PRD ou de uma ADR, o PRD/ADR vence: pare e avise o usuário.
