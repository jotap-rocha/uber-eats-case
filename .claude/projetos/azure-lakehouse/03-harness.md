# azure-lakehouse — Harness (fase 3)

Gerado em 2026-12-02 pelo `harness-design`, a partir do [02-prd.md](02-prd.md); **ajustado** depois da revisão adversarial e da [ADR 023](../../../docs/adr/023-lakehouse-no-free-edition-com-landing-no-minio.md) (Free Edition + MinIO). **Sem entrevista:** você pediu o harness no
mesmo comando do PRD, então as decisões abaixo são **propostas minhas**, não confirmadas. Cada uma está na tabela com o
motivo; discorde de qualquer uma e eu ajusto. Nada foi commitado.

## Princípio

Harness mínimo. O projeto já tem `CLAUDE.md` com os invariantes, o `agent-policies` (freio de escrita em
PRD e deletes), os agentes `databricks-*` e `data-contracts-engineer`, e as KBs. Esta fase só acrescenta o que
o PRD exige e **ainda não existia**: uma regra de edição do Lakehouse, o agente-cliente reescrito, a matriz do veredito e os
índices. O que muda com o grill (serverless, perda controlável, referência congelada) vira regra, não prosa solta.

## Decisões

| # | Pergunta | Decisão (proposta) | Por quê |
|---|---|---|---|
| 1 | Agente-cliente | **Reescrever `cliente-retencao` mantendo o id**; descrição e corpo passam a "pedidos perdidos", com a nota de nome histórico | Renomear quebraria referências em arquivos do `azure-warehouse` (README do harness, PRD, grill), que não posso alterar. Se quiser renomear (por exemplo, `cliente-perdas`), é uma task própria que toca os dois projetos |
| 2 | Regra de edição | **Uma rule path-scoped** `azure-lakehouse` (`azure/lakehouse/**`, `azure/matrix/lakehouse_*`, a matriz), com espelho `.mdc` | O que o agente esquece ao editar: schema explícito para `DECIMAL`, Silver sem `COALESCE`, endereço e `customer_id` fora da Silver, `expect_or_fail` x `expect`, `cutoff_ts` e `DELETE`, cuidados com o MinIO (produção local) e "nunca dispara o Job" |
| 3 | Skills (`skill-first.md`) | **Nenhuma nova.** A `azure-warehouse-encerrar-sessao` é do pool Synapse; no Lakehouse serverless não há pool a pausar, e o fim de sessão cabe como uma linha na rule | Procedimento repetível de uma linha não justifica skill |
| 4 | Freio mecânico (`agent-policies`) | **Reusar o que existe** (`terraform apply` = ask, escrita em PRD = deny, `databricks ... delete` = ask). **Falta um item**: `databricks bundle run`, `jobs run-now` e `pipelines start-update` = **ask** (o agente nunca dispara a carga, ADR 015). Fica como **task de build**, com teste na bateria do `agent-policies`, não editado agora | Editar `agent-policies.yaml` e gerar o `settings.json` é mudança mecânica de risco; a task tem teste e `check` no gate, como fez o Warehouse |
| 5 | Matriz do veredito | **Esqueleto criado** em `azure/docs/MATRIZ_VEREDITO_LAKEHOUSE.md` (P1 a P5, A1 a A9, C1, regras e veredito). As colunas de consulta e esperado são preenchidas em task | Era pendência do grill; o agente-cliente não julga sem matriz |
| 6 | Gate e testes | **Validação no `DEV` (a ADR 023 revoga a D4).** `/validar` para Python puro (lint do contrato ODCS, exportador da referência, casos de mesa) e `databricks bundle validate`; a validação real é a execução no Free Edition mais as conferências A1 a A9. **Gate Databricks (AI-DEV-KIT)** já instalado, usado no build | Spark local não prova o serverless; o Free Edition não custa nada |
| 7 | Delegação | `uber-eats-case-expert` ganha uma linha: pipeline e bundle do Lakehouse → rule `azure-lakehouse` e `databricks-pipeline-architect`, `databricks-platform-engineer`, `data-contracts-engineer` (sem `iac-engineer`: não há Terraform) | Os agentes de apoio existem; falta só o roteamento |
| 8 | Roteador e índices | `AGENT_ROUTER.yaml` (`.cursor` e `.claude`), READMEs de agentes e `CONTEXT.md` atualizados | `CLAUDE.md`: ao mexer em agente, validar o roteador |

## Mapa decisão → artefato → pilar

| Decisão | Artefato | Pilar | Quem lê |
|---|---|---|---|
| 1 | `.cursor/agents/domain/cliente-retencao.md` e espelho `.claude/` (reescritos) | Validação | Usuário e `harness-build`, no veredito |
| 2 | `.claude/rules/azure-lakehouse.md` e `.cursor/rules/azure-lakehouse.mdc` | Estado | Agentes que editam o Lakehouse; `revisor-codigo` |
| 4 | (task) `agent-policies.yaml` + teste | Execução | Hook PreToolUse, toda sessão |
| 5 | `azure/docs/MATRIZ_VEREDITO_LAKEHOUSE.md` | Validação | `cliente-retencao`, task de build |
| 7, 8 | `uber-eats-case-expert` (dois lados), roteador (dois lados), READMEs, `CONTEXT.md` | Estado | Próximo agente |
| Apoio | `databricks-pipeline-architect`, `databricks-platform-engineer`, `data-contracts-engineer`, `lakeflow-pipeline-builder` **reutilizados sem mudança** | Execução | `harness-build` |

### Gate de redundância do agente reescrito

Não é agente novo: o `cliente-retencao` já existia e continua com o mesmo papel (cliente de negócio do Lakehouse, somente
leitura, `Read, Grep, Glob`). Mudaram as fontes (seção 2 nova, matriz do Lakehouse) e o critério (A1 a A9). Nenhuma sobreposição
com `cliente-financeiro` e `cliente-operacao`: os três seguem diferindo só na seção dos objetivos, na matriz e nos critérios
(já aceito na D16 do Warehouse).

## Para o `/to-tasks` (fase 4)

Ordem sugerida (ADR 023: Free Edition, landing no MinIO, sem conta e sem custo):

1. **Prova do MinIO** (gate 1): bucket novo, chaves de escrita e leitura, destino S3 do Airbyte com o endpoint do MinIO (Postgres `cities` com CDC e
   um stream do MongoDB), formato real do JSONL, e o Databricks `DEV` alcançando e lendo o arquivo. Registra **como** o Databricks chega ao MinIO e
   o tipo de credencial. Quem dispara o Airbyte e abre o túnel é você. Reservas: R2, depois S3.
2. **Documento de mapeamento Azure ↔ stack executada** e inventário (o que é do Lakehouse e o que é produção local).
3. **Referência congelada** (Postgres e MongoDB, `REPEATABLE READ, READ ONLY`; `azure/matrix/lakehouse_reference.sql` e exportador em Python puro,
   sem `customer_id`) e **casos de mesa** (10 a 20 atendimentos com esperado à mão).
4. **Preencher a matriz** (consulta e esperado).
5. **Prova vertical** no `DEV` (fatia real com insert, update, duplicado, delete, decimal, timestamp e chave composta), com **ponto de parada**.
6. Bundle do Databricks (`azure/lakehouse/databricks.yml`), Bronze (11 conjuntos), contrato ODCS e lint.
7. Silver (cascata, causas, janelas, status no tempo) e **freio mecânico** do disparo do Job no `agent-policies`, com teste.
8. Gold em fatias verticais pela pergunta (G1: P1/P2/P3; G2: P4; G3: P5).
9. Conferências A1 a A9, C1 e casos de mesa no Job; veredito pelo `cliente-retencao`.
10. Encerramento: fechar a exposição do MinIO e listar o que ficou ligado.

Tasks que tocam `azure/lakehouse/` seguem a rule nova; cada task fecha com `/validar`, evidence-gate, `revisor-codigo` e a linha em
`metrics/entregas.jsonl`. Critério ainda não executado carrega **pendente de execução**.

## O que NÃO entra agora (e por quê)

- **Skill de fim de sessão do Lakehouse:** serverless não tem pool a pausar (decisão 3).
- **Hook novo, command novo, KB nova, MCP do Azure ou do Databricks:** o `agent-policies`, o fluxo `/to-tasks` → `harness-build`
  e o gate Databricks bastam; as KBs `databricks_*` e `azure-*` existem.
- **Edição do `agent-policies.yaml` e do `settings.json` nesta sessão:** vira task com teste (decisão 4).
- **Renomear o agente:** decisão 1.
- **Alterar arquivos do `azure-warehouse` ou do `regeracao-f5`:** fora do escopo.

## Ressalvas e dívidas encontradas

1. **Sem infra própria:** com a ADR 023 não há `azure/infra/lakehouse/`, então a sobreposição com a `azure-warehouse-infra` deixou de existir.
2. **Deriva anterior a esta fase:** `AGENT_ROUTER.yaml` e `README.md` de agentes em `.claude/` e `.cursor/` já divergiam, e o
   `uber-eats-case-expert` também. O validador lê o de `.cursor/`. Editei os dois lados só nas linhas que toquei.
3. **Referência no `DEV`:** o Postgres local não é alcançável do Databricks, então a tarefa 2 do Job só compara se a referência congelada for
   enviada a um Volume do `DEV` por você (agregados e chaves). É uma carga manual a mais.
4. **Revisão adversarial (2026-12-02):** o PRD, a matriz e a regra foram ajustados depois da [triagem](02b-triagem.md). Os casos de mesa
   e a verificação de elegibilidade da assinatura entram na ordem de tasks abaixo.
5. **Estado do git:** o `harness-define` foi **commitado** na branch `chore/lakehouse-harness-define` (commit `f473387`), ao contrário
   do "sem commit" da instrução. Estas mudanças da fase 3 estão **sem commit**, no worktree `D:/projetos/uber-eats-lakehouse`.

## Quem lê o quê (resumo)

- `azure-lakehouse.md` (rule): "como escrevo, executo e confiro o Lakehouse?", para quem edita `azure/lakehouse`.
- `cliente-retencao`: "o Lakehouse resolve os pedidos perdidos?", veredito por A1 a A9.
- `MATRIZ_VEREDITO_LAKEHOUSE.md`: "como o veredito é reproduzido?", task de build e `cliente-retencao`.
- `agent-policies.yaml`: "o que o agente nunca faz sozinho?", o hook (item novo pela task da decisão 4).

**Ciclo do erro:** toda falha real vira regra, hook, teste ou skill.
