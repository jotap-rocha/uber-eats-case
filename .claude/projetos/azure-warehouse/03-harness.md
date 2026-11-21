# azure-warehouse — Harness (fase 3)

Gerado pelo `harness-architect` (agente `harness-design`) em 2026-11-13, a partir do [02-prd.md](02-prd.md) e da
[triagem](02b-triagem.md). Entrevista conduzida pergunta a pergunta; todas as decisões abaixo foram confirmadas
pelo usuário. Nada foi commitado.

## Princípio

Harness mínimo: o projeto já tem `CLAUDE.md` com os invariantes, os agentes de apoio e as KBs. Esta fase só
acrescenta o que o PRD exige e que ainda não existia: **freio mecânico** dos invariantes de custo e de PRD, regras
por área, um procedimento de fim de sessão, e os **agentes-cliente**.

## Decisões da entrevista

| # | Pergunta | Decisão |
|---|---|---|
| 1 | Freio mecânico (`agent-policies`) | `terraform apply` = **ask**; apply em PRD, resume do pool, delete do pool/workspace, `create-run`/gatilho do ADF, `az group delete`, apagar container da landing e `az rest` de resume/pause/createRun = **deny**; pausa do pool e apagar blobs = **ask**; `--profile PRD` com verbo de escrita = **deny**; leitura livre |
| 2 | Rules e skills (`skill-first.md`) | 2 rules path-scoped (`azure-warehouse-sql`, `azure-warehouse-infra`) + 1 skill (`azure-warehouse-encerrar-sessao`). Nada além disso |
| 3 | Como o `cliente-financeiro` julga | Ele é somente leitura (sem Bash) e **não roda consulta**. A task de build executa a matriz com `sqlcmd` e grava só agregados em `evidencias/tasks/<id>/`; o agente compara obtido x esperado x tolerância e devolve o veredito na resposta; quem invocou grava em `veredito-financeiro.md` |
| 4 | Gate e seams de teste | **Opção C (híbrida enxuta):** gate leve no `/validar`; banco SQL Server local só para as 5 peças de lógica pura. O resto espera o teste do Synapse (D19) |

## Mapa decisão → artefato → pilar

| Decisão | Artefato gerado | Pilar | Quem lê |
|---|---|---|---|
| Freio de custo, carga e PRD | `agent-policies.yaml` (família nova `azure-cli`; `apply`, `apply-prd` e `prd-write` em `terraform`/`databricks-cli`); 8 entradas novas em `permissions.deny` de `.claude/settings.json` | Execução | Hook PreToolUse, toda sessão |
| Regras do SQL/testes | `.claude/rules/azure-warehouse-sql.md` (+ espelho `.cursor/rules/*.mdc`) | Estado | Agentes que editam `azure/sql/**` e `azure/tests/**`; `revisor-codigo` |
| Regras de infra | `.claude/rules/azure-warehouse-infra.md` (+ espelho `.mdc`) | Estado | `iac-engineer`, `cloud-data-engineer`; `revisor-codigo` |
| Fim de sessão | `.claude/skills/azure-warehouse-encerrar-sessao/SKILL.md` + entrada em `skill_reference` do router | Execução | Qualquer agente no fim de sessão com recurso pago |
| Clientes | `agents/domain/cliente-financeiro.md`, `cliente-retencao.md`, `cliente-operacao.md` (Read, Grep, Glob), espelhados em `.cursor/`, no README e no `AGENT_ROUTER.yaml` dos dois lados | Validação | Usuário e `harness-build` |
| Veredito reproduzível | `azure/docs/MATRIZ_VEREDITO_FINANCEIRO.md` (esqueleto; P1 a P6 + C1 a C4) | Validação | `cliente-financeiro`, task de build |
| Delegação | Linhas novas na seção "Delegação" do `uber-eats-case-expert` (dois lados) | Estado | Próximo agente |
| Índices | `CONTEXT.md` (3 linhas) e `shared/docs/00-INDEX.md` (matriz) | Estado | Próximo agente |
| Apoio | `iac-engineer` e `cloud-data-engineer` **reutilizados sem mudança** | Execução | `harness-build` |

### Gate de redundância dos agentes-cliente (Fase 0 do `agent-creator`)

Condições 1, 2 e 3 passam para os três (nenhum agente faz o papel de cliente de negócio; tools e fonte distintas;
mais de 3 triggers concretos em cada descrição). A condição 4 passa **com ressalva**: os três compartilham a
estrutura e diferem só na seção dos objetivos, na matriz e nos critérios. Mantidos por decisão do usuário (D16);
o GPT havia sugerido só o financeiro (ver [triagem da fase 1](01-grill.md)). O `agent-creator` foi aplicado em
linha (sem subagente) porque a entrevista já estava respondida.

## O gate de validação (opção C)

**Leve, em toda task (`/validar`):** `ruff`; `pytest` com o lint `sqlglot` (dialeto T-SQL) barrando trigger, UDF
escalar e `MERGE` não suportado; `terraform fmt -check` + `terraform validate` em `base` e `warehouse`
(`init -backend=false`); `plan` offline com `env=prd`; validação estática da definição do ADF.

**Pesado, explícito por task:** `pytest -m sqlserver`, container SQL Server `--rm`, **sem volume nomeado**, só para
as 5 peças: deduplicação pela chave do evento, máquina de estados do `ctl`, rejeição e limite de 1%, reconciliação
monetária, hash do SCD2 do Oracle. Fixtures sintéticas com valores-sentinela. Nunca junto com o Airbyte nem com o
simulador. Item obrigatório no manifesto do evidence-gate das tasks que tocam essas peças.

**Ajuste na fase 4 (2026-11-20):** os testes de negócio do `dw` (RN-33, SCD2, órfãs, reprodutibilidade, extratos,
fuso) e a execução local da matriz do veredito (tasks 15 e 16) também rodam no container local, sobre fixtures. Isso
estende as cinco peças acima; a plataforma continua sem prova local.

**Não prova (fica para o teste do Synapse, D19, com a conta):** `COPY INTO` real, CTAS, distribuição, restrições do
`MERGE` no Dedicated, `OPENJSON` e memória no DW100c, autenticação só Entra.

**Adiado até a conta (anotado no PRD):** execuções do ADF, `plan`/`apply` contra a assinatura, conferência de
landing = `stg` + rejeitadas com dado real, pool pausado no fim de cada sessão, gasto contra o teto de US$ 20.
As tasks correspondentes carregam o critério como **pendente com a conta**, nunca verde.

## Para o `/to-tasks` (fase 4)

- Task de infra de teste: `pyproject.toml` com `ruff`, o marker `sqlserver` **fora do `addopts`** com o motivo
  escrito (a `testes.md` proíbe skip silencioso) e o lint `sqlglot`.
- Task de teste do `agent-policies`: transformar a bateria de 25 comandos usada nesta fase em teste permanente
  (hoje só existe como script descartável) e rodar `python -m config.agent_policies check` no gate.
- Ordem do PRD: etapa A e etapa B antes da conta; **a primeira task pós-cadastro é o teste do Synapse (D19)**.
- Etapa B preenche as colunas "Consulta/Esperado/Tolerância" da matriz; a última task executa a matriz, grava as
  evidências e invoca o `cliente-financeiro`.
- Tasks que tocam `azure/sql/` ou `azure/infra/` seguem as rules novas; cada task fecha com `/validar`,
  evidence-gate, `revisor-codigo` e a linha em `metrics/entregas.jsonl`.

## O que NÃO entra agora (e por quê)

- **Watchdog automático de pool:** descartado na decisão 1 da triagem do PRD (cobertura: comando `az` de
  emergência e a skill de fim de sessão).
- **Skill do teste do Synapse (D19) ou de `sqlcmd`:** task única / cabe na rule.
- **Skills `github-*` e agente `cicd-engineer`:** são do projeto futuro `github-cd`.
- **MCP do Azure:** `az` e `sqlcmd` pela CLI bastam; um MCP ampliaria a superfície de escrita.
- **Hook novo, loop Ralph, commands novos, KB nova:** o hook `agent-policies` e o fluxo `/to-tasks` →
  `harness-build` bastam; as KBs `azure-synapse`, `azure-terraform`, `azure-adls-gen2` e `terraform` já existem.
- **Rules de custo e OIDC separadas:** ficam nos invariantes do `CLAUDE.md` e nas ADRs 015 e 016.
- **Skill em `.cursor/skills/`:** skills só são descobertas em `.claude/skills/` (`skill-first.md`).

## Ressalvas e dívidas encontradas (para o usuário decidir)

1. **Deriva anterior a esta fase:** o `AGENT_ROUTER.yaml` de `.claude/` e o de `.cursor/` já divergiam (por exemplo,
   o `.cursor/` tem `spark-cluster-migration-expert` que o `.claude/` não tem; o `.cursor/` não lista as skills do
   ShadowTraffic). O validador lê o de `.cursor/`. Não corrigi: fora do escopo.
2. **`az rest --method post` está bloqueado por inteiro** no `permissions.deny` (o `tool_deny` do hook precisa de
   um prefixo). O hook de regex é mais fino (só bloqueia resume/pause/createRun), mas o `deny` estático é largo.
   Se algum dia o agente precisar de `az rest` POST legítimo, ajustar essa entrada.
3. **Aprendizado:** o hook novo bloqueou um comando de teste meu porque o texto dos comandos-exemplo apareceu num
   heredoc (o matcher faz `search` no comando inteiro). Para testar políticas, ponha os casos num arquivo e rode
   só o Python. Isso é o ciclo "todo erro vira sinal permanente" funcionando.
4. **O veredito é gravado por quem invoca**, pois o `cliente-financeiro` não tem Write (decisão 3).

## Quem lê o quê (resumo)

- `agent-policies.yaml`: "o que o agente nunca faz sozinho no Azure/PRD?" — o hook.
- `azure-warehouse-sql.md`: "como escrevo SQL e teste do Synapse?" — quem edita `azure/sql`/`azure/tests`.
- `azure-warehouse-infra.md`: "como escrevo e aplico a infra?" — quem edita `azure/infra`.
- `azure-warehouse-encerrar-sessao`: "o que ficou ligado e o que o usuário decide?" — fim de sessão.
- `cliente-*`: "a arquitetura resolve o problema de negócio?" — veredito, por arquitetura.
- `MATRIZ_VEREDITO_FINANCEIRO.md`: "como o veredito é reproduzido?" — task de build e `cliente-financeiro`.

**Ciclo do erro:** toda falha real vira regra, hook, teste ou skill. O harness aperta um dente a cada erro.
