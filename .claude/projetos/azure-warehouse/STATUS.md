# STATUS — azure-warehouse

**Projeto:** Warehouse da Azure (Fase 1 do roadmap multi-cloud): conta, recursos e integrações do
Synapse Dedicated, com ingestão pelo Airbyte até o ADLS. Um dos 9 projetos `{cloud}-{arquitetura}`
(`azure-lakehouse`, `azure-kappa`, `aws-*`, `gcp-*` ganham processos próprios)  
**Slug:** azure-warehouse (era `azure-fase1`; renomeado em 2026-11-12)  
**Iniciado em:** 2026-11-11  
**Tipo:** pipeline cloud (Synapse Dedicated SQL Pool + ADLS; Airbyte local)  
**Fase atual:** 5 (build) em andamento. Tasks 01 a 12 e 14 a 16 feitas (02 a 05, 07, 10 e 12 com um critério pendente com a conta; 09 com o ac2 pendente da ingestão de produção). A 17 está montada e **pausada** (a 13 ficou para depois da conta, ADR 020). **Projeto pausado até azure-lakehouse e azure-kappa ficarem prontos sem conta**

## SI assessment

Nível **a**, confirmado pelo usuário em 2026-11-12 (o `codebase-explorer` foi dispensado por ele): dado 100% sintético. Sem PII real e sem `[AVISO_LGPD]`. Bancos locais tratados como produção;
o agente nunca escreve em PRD. Credenciais Azure só fora do git. Detalhes nos invariantes do `CLAUDE.md`.

## Git

- Branch: `feat/planejamento-conta-azure` (decisão do usuário: não abrir outra)
- Tronco: `main`; nada de SDD direto nele

## Guardas de custo desta fase

- Nada de abrir conta nem `terraform apply` antes dos pré-requisitos da seção 3 do
  [planejamento](../../../azure/docs/PLANEJAMENTO_CONTA_AZURE.md) e com o usuário acompanhando.
- Todo `apply` de recurso pago: `plan` + estimativa por hora e por dia, e esperar o "ok".
- Recurso contínuo nasce com budget alert. Fim de sessão: listar o que roda e perguntar se pausa ou destrói.

## Esteira `github-cd` (task 13, acompanhamento)

Decisão do usuário (2026-11-26, [ADR 020](../../../docs/adr/020-esteira-de-cd-depois-da-conta-azure.md)): a esteira só existe depois da conta, com o ambiente criado e testado; **não bloqueia** a task 17. Estado em 2026-11-26: **inexistente.** Não há projeto `github-cd` em `.claude/projetos/`, nem o agente `cicd-engineer`, nem
as skills `github-*`, nem workflow em `.github/workflows/`. Os testes T1 a T8 da ADR 016 não foram escritos.

- **Stub validado ≠ deploy real validado.** Quando o `github-cd` existir, T1 a T8 verdes com stub provam só o desenho da
  promoção (gatilhos, aprovação, OIDC, `paths:`); não provam um `apply` real no Azure. O deploy real só é validado com a conta,
  em dsv, na task 18 em diante. Os dois estados são registrados em separado aqui.
- **Plano B só no dsv** ([ADR 016](../../../docs/adr/016-promocao-dsv-prd-por-tag-e-aprovacao.md), item 6): se a esteira não
  estiver pronta ou falhar durante a free account, `apply` local com `plan`, estimativa por hora e dia e "ok" do usuário,
  registrado como exceção. O prd **nunca** sai por esse caminho: só pela esteira, por tag, com aprovação.
- **Efeito na task 17:** nenhum. A conta abre com o plano B no dsv e sem prd; a esteira vira fase própria depois da task 18.

## Pendência cruzada: voltar à regeração

Detalhes em [PENDENCIA-REGERACAO.md](PENDENCIA-REGERACAO.md). O essencial:

- O projeto `regeracao-f5` está **pausado nas tasks 17 a 20**, aguardando o desenho das três arquiteturas (Warehouse,
  Lakehouse e Kappa). Não executar essas tasks como estão escritas (a ADR 014 as substituiu).
- Ao terminar o desenho, o usuário deve **voltar à janela da regeração** (`regeracao-f5`) e dizer "voltei, pode
  retomar a regeração". Antes, a ADR 014 precisa estar na `main`.
- Esse aviso é item do **checklist de encerramento** deste projeto (skill `azure-warehouse-encerrar-sessao`) e deve
  entrar também no checklist de encerramento de `azure-lakehouse` e `azure-kappa` quando forem abertos:
  "Levar a ADR 014 à main e avisar o usuário de que ele deve voltar à janela do regeracao-f5".

## Checklist de fases

| Fase | Artefato | Estado |
|---|---|---|
| 0 | [00-ideia.md](00-ideia.md) | ok (2026-11-11) |
| 1 | [01-grill.md](01-grill.md) + revisão adversarial ([Gemini](01b-judge-gemini.md), [GPT](01b-judge-gpt.md)) | ok (2026-11-12) |
| 1b | ADRs [014](../../../docs/adr/014-ingestao-batch-pelo-airbyte-e-debezium-so-no-kappa.md), [015](../../../docs/adr/015-orquestrador-e-relogio-da-free-account-azure.md), [016](../../../docs/adr/016-promocao-dsv-prd-por-tag-e-aprovacao.md) + invariantes do `CLAUDE.md` | ok (2026-11-13) |
| 2 | [02-prd.md](02-prd.md) | ok (2026-11-13); revisão adversarial feita ([triagem](02b-triagem.md)); issue #24 atualizada |
| 3 | [03-harness.md](03-harness.md) | ok (2026-11-13); revisão adversarial a decidir |
| 4 | [04-tasks-index.md](04-tasks-index.md) + `tasks/azure-warehouse/` (22 tasks) | ok (2026-11-20); revisão adversarial do harness dispensada pelo usuário |
| 5 | build (`tasks/azure-warehouse/`) | em andamento: 01 a 12, 14 e 15 feitas |
| 6 | 05-retro.md | ao fim (`harness-ship`) |
