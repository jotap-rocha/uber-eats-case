# azure-kappa — Harness (fase 3)

Gerado em 2026-12-19 a partir do [02-prd.md](02-prd.md) e da [ADR 025](../../../docs/adr/025-kappa-confluent-cloud-flink-e-debezium-server.md).  
**Modo desta etapa:** somente desenho e definição (nenhuma execução em ambiente; nenhuma edição em `agent-policies.yaml` ou arquivos de outros projetos nesta fase).

---

## Princípio

Harness mínimo. O repositório já possui `CLAUDE.md` (invariantes), `agent-policies` (freio de `terraform apply`, escrita em PRD e deletes), `cliente-operacao`, `iac-engineer` e `data-contracts-engineer`. Esta fase define **apenas o que o PRD do `azure-kappa` exige e ainda não existe**: a rule path-scoped do Kappa, o ajuste pontual do `cliente-operacao`, o esqueleto da matriz de veredito e o freio mecânico para comandos pagos da Confluent CLI (como task de build).

---

## Decisões de Harness

| # | Item | Decisão | Por quê |
|---|---|---|---|
| 1 | **Agente-cliente (`cliente-operacao`)** | **Reutilizar o existente** (`.claude/agents/domain/cliente-operacao.md` e espelho `.cursor/`), com 2 ajustes de texto na task inicial: (a) incluir **Confluent Cloud / Kafka (ADR 025)** na lista de barramentos aceitos; (b) atualizar "Lakehouse (retenção)" para "Lakehouse (pedidos perdidos, ADR 022)". | Evita agente duplicado; mantém separação limpa entre `cliente-financeiro`, `cliente-retencao` e `cliente-operacao`. |
| 2 | **Regra de edição path-scoped (`azure-kappa`)** | **Criar uma rule** `.claude/rules/azure-kappa.md` (e espelho `.cursor/rules/azure-kappa.mdc`) cobrindo `azure/kappa/**` e `azure/docs/MATRIZ_VEREDITO_OPERACAO.md`. | Trava tudo que um agente pode errar ao editar o Kappa: proibições duras (sem banco de serving, sem Event Hubs/ASA, sem Databricks, sem Azure Marketplace, sem Managed Connectors), schema `ubereats.*` (nunca `public.*`), `column.exclude.list`, fuso `America/Sao_Paulo`, watermark `30 s`, protocolo local em 2 estágios e `STOP` nos statements Flink ao fim de sessão. |
| 3 | **Skills (`skill-first.md`)** | **Nenhuma skill nova.** | O encerramento de sessão (`STOP` nos statements Flink + conferência de recursos ativos no Compute Pool) é curto e cabe como checklist fixo na rule `azure-kappa`, seguindo o padrão do `azure-lakehouse`. |
| 4 | **Freio mecânico (`agent-policies.yaml`)** | **Reusar o que existe** (`terraform apply` = `ask`, PRD = `deny`) + **adicionar em task de build (com teste)**: `confluent flink statement create/start` e `confluent kafka cluster create/delete` = **`ask`**. | Impede que um agente crie cluster ou deixe statement Flink consumindo CFU-minuto sem ok explícito do usuário. Alteração em `agent-policies.yaml` sempre vai em task própria com bateria de testes. |
| 5 | **Matriz do veredito** | **Criar esqueleto** `azure/docs/MATRIZ_VEREDITO_OPERACAO.md` cobrindo Perguntas 1–9, Critérios A1–A10 (ADR 021) + C1 (Schema Registry Avro `BACKWARD`), C2 (Desacoplamento 2 consumer groups) e C3 (`RESTAURANT_PREP_DELAY_SERIES` e `DRIVER_STALE_SHIFT`). | O `cliente-operacao` exige a matriz para emitir o veredito (`resolve` / `resolve parcialmente` / `não resolve`). |
| 6 | **Gate e validação (sem conta vs. trial Confluent)** | **Etapa A (sem conta, relógio parado):** `terraform fmt/validate` (`confluentinc/confluent`), validação de schemas Avro (`BACKWARD`), lint dos `application.properties` do Debezium Server, validação dos scripts Flink SQL e testes de `agent-policies`. **Etapa B (trial `confluent.io`, 30 dias):** provas Estágios 1 e 2, Flink SQL, desacoplamento (C2), replay A10 (`curated.kappa_alertas_v2` com Mongo desligado) e veredito `cliente-operacao`. | Protege o trial de 30 dias da Confluent Cloud (tudo pronto e revisado no repositório antes de abrir a conta em `confluent.io`). |
| 7 | **Delegação de agentes** | `iac-engineer` → `azure/kappa/infra/` (Terraform `confluentinc/confluent`); `data-contracts-engineer` → schemas Avro e evolução `BACKWARD`; `cliente-operacao` → veredito final (somente leitura); `uber-eats-case-expert` → referência de domínio/RNs. | Reaproveita 100% dos agentes existentes, sem criar especialistas redundantes. |
| 8 | **Roteador e índices** | Quando `cliente-operacao` ou a rule forem criados/editados, validar com `python3 scripts/tooling/validate-agent-router.py`. | Invariante do `CLAUDE.md`. |

---

## Mapa Decisão → Artefato → Pilar

| Decisão | Artefato | Pilar | Quando criar |
|---|---|---|---|
| 1 | `.claude/agents/domain/cliente-operacao.md` + espelho `.cursor/` (ajuste de 2 linhas) | Validação | Etapa A (task de preparo) |
| 2 | `.claude/rules/azure-kappa.md` + espelho `.cursor/rules/azure-kappa.mdc` | Estado | Etapa A (task de preparo) |
| 4 | `agent-policies.yaml` (freio `confluent`) + teste unitário | Execução | Etapa A (task dedicada) |
| 5 | `azure/docs/MATRIZ_VEREDITO_OPERACAO.md` | Validação | Etapa A (esqueleto → preenchida antes do trial) |
| 6 | `azure/kappa/infra/`, `azure/kappa/debezium/`, `azure/kappa/schemas/`, `azure/kappa/flink/` | Execução | Etapa A (código/config sem conta) → Etapa B (execução no trial) |

---

## Ordem Sugerida para a Fase 4 (`/to-tasks`)

### Etapa A — Preparação local e contratos (relógio parado, sem conta Confluent)

1. **Harness e freios:** criar rule `azure-kappa`, ajustar `cliente-operacao` (ADR 025/022), adicionar freio `confluent` em `agent-policies.yaml` com teste e validar roteador.
2. **Contratos Avro e Schema Registry:** definir arquivos `.avsc` dos tópicos `curated.kappa_alertas` e `curated.kappa_painel` + testes locais de compatibilidade `BACKWARD` e ausência de campos proibidos (dinheiro/PII).
3. **Infraestrutura Terraform (`azure/kappa/infra/`):** módulo `confluentinc/confluent` (Environment, Stream Governance Essentials, Cluster Basic Azure `brazilsouth`/`eastus`, API Keys segregadas, Compute Pool `max_cfu = 5..10`, pré-criação dos 12 tópicos + `curated.kappa_alertas_v2`), validado com `terraform fmt/validate`.
4. **Configs do Debezium Server (`azure/kappa/debezium/`):** `mongo.properties` (Estágio 1, `snapshot.mode=initial`) e `postgres.properties` (Estágio 2, schema `ubereats.*`, 8 tabelas, `column.exclude.list`, `pg-offsets.dat`, Avro + Schema Registry) + script de preparo da `PUBLICATION ubereats_kappa_pub` (somente DDL versionado, sem rodar ainda).
5. **Scripts Flink SQL (`azure/kappa/flink/`):** DDL de tabelas/watermarks (`INTERVAL '30' SECOND`, fuso `America/Sao_Paulo`), Temporal Join com `ref.mongo.restaurant_profiles` + `restaurants` + `cities`, lógica dos 4 alertas + perda evitável + projeção `curated.kappa_painel` + query `v2` de replay (A10).
6. **Matriz de veredito e consultas de referência:** preencher `azure/docs/MATRIZ_VEREDITO_OPERACAO.md` e as consultas de referência somente leitura no Postgres para A1–A10 + C1–C3.
7. **Gate de abertura da conta Confluent (`confluent.io`):** checklist de pré-abertura (Etapa A 100% verde + cenários de falha dirigidos no simulador resolvidos no `regeracao-f5` + plano FinOps do Dia 25).

### Etapa B — Execução no trial Confluent Cloud (30 dias independentes da Azure Free Account)

8. **Provisionamento (Fase 1):** abrir conta direto em `confluent.io` (US$ 400), `terraform plan` + estimativa + ok + `apply`, validar 12 tópicos e compatibilidade `BACKWARD`.
9. **Estágio 1 — MongoDB → tópico compactado (Fase 2):** subir Mongo local + Debezium Mongo → validar `ref.mongo.restaurant_profiles` → **desligar Mongo local e Debezium Mongo**.
10. **Estágio 2 — PostgreSQL → tópicos raw (Fase 3):** subir Postgres + simulador + Debezium Postgres → validar 8 tópicos `raw.pg.ubereats.*` + `raw.pg.heartbeat` + ausência de colunas excluídas.
11. **Flink SQL Serverless (Fase 4):** subir statements contínuos no Compute Pool, conferir Temporal Join, watermarks e saídas em `curated.kappa_alertas` e `curated.kappa_painel`.
12. **Provas Kappa e Veredito (Fase 5):** executar rodada ao vivo de 1 h com cenários injetados, teste de desacoplamento (C2: `grupo-a` × `grupo-b`), teste de replay A10 (`curated.kappa_alertas_v2` com Mongo desligado) e emitir veredito pelo `cliente-operacao`.
13. **Encerramento FinOps (Fase 6 — até o Dia 25):** `STOP` em todos os statements, coletar evidências finais e `terraform destroy` (com confirmação) antes do dia 30.

---

## O que NÃO entra no harness

- **Nenhuma alteração em `azure-warehouse`, `azure-lakehouse` ou `regeracao-f5`** (pendências do simulador ficam registradas para retomada no `regeracao-f5`).
- **Nenhum MCP novo, hook novo ou skill nova** (o ecossistema `agent-policies` + rules + agentes existentes já cobre tudo).
- **Nenhuma execução local ou em nuvem** nesta etapa de desenho.
