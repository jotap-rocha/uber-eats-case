# azure-warehouse — PRD

Gerado pelo `harness-design` (`/to-prd`) em 2026-11-13. Fontes: [00-ideia.md](00-ideia.md), [01-grill.md](01-grill.md)
(decisões D1–D24 e correções da revisão adversarial), ADRs
[014](../../../docs/adr/014-ingestao-batch-pelo-airbyte-e-debezium-so-no-kappa.md),
[015](../../../docs/adr/015-orquestrador-e-relogio-da-free-account-azure.md) e
[016](../../../docs/adr/016-promocao-dsv-prd-por-tag-e-aprovacao.md), `CLAUDE.md` (invariantes),
[objetivos de negócio](../../../shared/docs/OBJETIVOS_DE_NEGOCIO_POR_ARQUITETURA.md).

> Publicado em 2026-11-13 como issue [#24](https://github.com/jotap-rocha/uber-eats-case/issues/24) (label
> `ready-for-agent`). Este arquivo é a fonte; se mudar, atualizar a issue.

## Problem Statement

O Financeiro da plataforma de delivery precisa de um número **oficial** (exato em centavos, reproduzível e fechado por
período) para saber quanto a plataforma ganhou de fato por dia, cidade e restaurante depois dos estornos, e quanto deve
a cada restaurante e motorista. Hoje esse dado só existe nos bancos operacionais locais (Postgres com 28 tabelas do
domínio Pedido e catálogo; Oracle com 3 tabelas de Pessoas), sem histórico de dimensões e sem fechamento por período.

Para o dono do projeto (engenheiro solo, portfólio) o problema é duplo: levar esse dado a um warehouse na Azure com
carga controlada, **sem estourar o crédito de uma free account de 30 dias** (compartilhada com Lakehouse e Kappa), sem
deixar recurso caro ligado por esquecimento e sem tocar nas fontes locais, tratadas como produção.

## Solution

Um Warehouse Kimball na Azure: o Airbyte local grava JSONL na landing do ADLS; um Synapse Dedicated SQL Pool DW100c
carrega esse JSONL em três schemas (`stg`, `dw`, `ctl`); o Azure Data Factory liga o pool, executa a carga, controla
o lote e **pausa o pool em qualquer desfecho**. A infraestrutura é Terraform parametrizado por ambiente, promovida pela
esteira `github-cd`; a lógica de carga é SQL versionado e idempotente.

O trabalho se divide em duas etapas:

- **Etapa A, antes da conta (validável sem Azure):** prova local do Airbyte, Terraform validado, scripts SQL, pipeline
  do ADF declarado, esteira com stub, **etapa B** (modelagem do `dw`) e agentes-cliente. A conta só abre quando as três
  arquiteturas da Azure estiverem prontas (ADR 015).
- **Etapa com a conta (30 dias):** "teste do Synapse" no primeiro dia, `apply` pela esteira, sync Airbyte → ADLS,
  1 a 3 cargas disparadas pelo usuário e veredito do `cliente-financeiro`.

O resultado entregue é o `dw` consultável por SQL no Synapse. Não há camada de consumo.

**Sobre o D-1 até 08:00 (via adversarial-judge, GPT):** é objetivo de desenho (como seria em produção), **não** é
entregue nem medido neste projeto: o gatilho diário fica desligado e a carga roda 1 a 3 vezes, manual. O resultado não
deve ser apresentado como fechamento diário operacional.

## User Stories

**Dono do projeto (operação e custo)**

1. Como dono do projeto, quero que a conta Azure só seja aberta quando as três arquiteturas da Azure estiverem
   validadas sem conta, para que os 30 dias de crédito sirvam a `apply`, carga e conferência e não a desenvolvimento.
2. Como dono do projeto, quero uma lista de pré-requisitos verificável antes do cadastro, para abrir a conta com o
   agente acompanhando e sem itens faltando.
3. Como dono do projeto, quero que a primeira task pós-cadastro seja o "teste do Synapse" (criar workspace e pool
   DW100c, testar `OPENJSON` e autenticação só Entra, pausar), para descobrir cedo se a free account suporta o Synapse.
4. Como dono do projeto, quero um caminho de contingência para cota negada (chamado no mesmo dia; após 3 dias decido
   entre converter para pagamento conforme o uso ou Azure SQL Database serverless), para não perder o relógio de 30 dias.
5. Como dono do projeto, quero que o pool nunca seja apagado durante o projeto, só pausado, para não correr o risco de a
   free account não permitir recriá-lo.
6. Como dono do projeto, quero que todo `apply` de recurso pago mostre `plan` e estimativa por hora e por dia, e espere
   meu "ok", para controlar o gasto.
7. Como dono do projeto, quero um budget com alertas em 50/80/100% do crédito criado junto com o primeiro recurso pago,
   para ser avisado antes do *spending limit* desligar recursos no meio de uma carga.
8. Como dono do projeto, quero que o gasto do Warehouse fique em até US$ 20 e a reserva de 25% do crédito fique
   intocada, para sobrar crédito ao Lakehouse e ao Kappa.
9. Como dono do projeto, quero que o agente, ao fim de cada sessão com recurso caro ligado, liste o que está rodando e
   pergunte se pausa ou destrói, para nada ficar ligado em silêncio.
10. Como dono do projeto, quero que só eu dispare a carga (portal ou CLI), depois de ver o sync do Airbyte terminar, para
    eliminar a corrida Airbyte × ADF e saber exatamente quando o pool liga.
11. Como dono do projeto, quero que o preço do DW100c seja reconfirmado antes do `apply`, para a estimativa não usar
    número desatualizado (planejado US$ 1,20/h em `eastus2`).
12. Como dono do projeto, quero ser lembrado de que o pool cobra por hora ativa, para saber que ligar por minutos paga a
    hora cheia.

**Dono do projeto (infraestrutura e segredos)**

13. Como dono do projeto, quero Terraform separado em `base` (resource group, ADLS com `landing`, budget) e `warehouse`
    (Synapse, ADF, permissões), para destruir o Warehouse sem derrubar a landing.
14. Como dono do projeto, quero state remoto com lock, um state por ambiente, acesso restrito por RBAC, sem outputs
    sensíveis e com versionamento do blob, para recuperar de erro e não vazar nada.
15. Como dono do projeto, quero o código parametrizado por `env` (`dsv`/`prd`) com nomes derivados por sufixo, para que o
    prd seja só outro `.tfvars` e outro state.
16. Como dono do projeto, quero `terraform validate` verde em `base` e `warehouse` e `plan` com `env=prd` rodando sem
    mudar código, para provar a portabilidade sem aplicar nada.
17. Como dono do projeto, quero **nenhum segredo de runtime na nuvem** (OIDC no GitHub, *managed identity* no ADF,
    Synapse só com autenticação Entra), para não precisar de Key Vault e não ter o que vazar num repo público. A única
    exceção declarada é a credencial temporária de provisionamento da US 19.
18. Como dono do projeto, quero que o único segredo (SAS do Airbyte, com listar/ler/escrever/apagar no container
    `landing`, validade curta) seja gerado por mim via `az`, fora do Terraform e do git, para não ir ao state.
19. Como dono do projeto, quero que o Synapse nasça sem senha SQL se o provider `azurerm` 4.x permitir (a confirmar com
    `terraform validate`); se não permitir, que nasça com senha aleatória (credencial de provisionamento, só no state,
    nunca usada) e passe logo a autenticação só Entra, com a senha rotacionada ou desabilitada em seguida e o histórico
    de versões do blob do state considerado (a senha também fica nas versões antigas).
20. Como dono do projeto, quero o papel RBAC mínimo do ADF (`sqlPools/resume` e `sqlPools/pause`) e o acesso dele como
    usuário do banco, para ele ligar, pausar e executar procedures sem privilégio excedente.
21. Como dono do projeto, quero que o Synapse leia a landing por permissão mínima de identidade, para a leitura não
    depender de chave.

**Dono do projeto (esteira)**

22. Como dono do projeto, quero que o deploy no dsv saia pela esteira `github-cd` (merge na `main` → dsv da nuvem
    afetada, com minha aprovação mostrando `plan` e estimativa), para que aprovar seja o "ok" do invariante de custo.
23. Como dono do projeto, quero a esteira pronta e testada com stub (T1 a T8) antes de a conta abrir, para ela não
    consumir os 30 dias.
24. Como dono do projeto, quero um plano B só para o dsv (`apply` local com `plan`, estimativa e meu "ok", registrado
    como exceção), para um problema de OIDC ou firewall não travar a carga.
25. Como dono do projeto, quero que o prd só saia por tag `vX.Y.Z` de um commit da `main`, com minha aprovação, para
    nunca haver escrita direta em produção.
26. Como dono do projeto, quero que a esteira só aplique estrutura (tabelas, procedures) e nunca carregue dado, para
    erro de dado não aparecer em log público de CI.

**Dono do projeto (Airbyte e fontes)**

27. Como dono do projeto, quero uma prova local do Airbyte (sync completo do histórico, Postgres por CDC e Oracle por
    `UPDATED_AT`, para destino local) antes de abrir a conta, para descobrir cedo se ele cai por memória (exit 137).
28. Como dono do projeto, quero que a prova só rode depois do fim da geração do histórico de 1 ano, para não
    interferir na geração nem tocar nas tabelas de operação do Postgres durante ela.
29. Como dono do projeto, quero que a prova guarde só estrutura e metadados `_ab_cdc_*` dos registros (nunca linhas de
    `customers`/`drivers`), para definir o contrato da `stg` sem expor dado.
30. Como dono do projeto, quero uma decisão registrada de trocar para o **dlt** se o Airbyte cair de novo depois de
    liberar memória, para ter plano B sem rediscutir.
31. Como dono do projeto, quero que o slot e a publicação do Postgres só existam enquanto há sync previsto, e que criar
    ou remover cada um exija meu "ok" na hora, para o WAL não crescer por slot esquecido. O processo do Airbyte pode
    ficar desligado entre syncs da mesma série; o slot permanece até depois da última sync da série (D22), para não
    perder a posição do log e forçar novo *full refresh*.
32. Como dono do projeto, quero uma checagem somente leitura do espaço livre do Docker antes da prova, para não
    arriscar o volume do Postgres.
33. Como dono do projeto, quero confirmar no simulador se há `DELETE` em `CITIES`/`CUSTOMERS`/`DRIVERS`, para decidir se
    entra *full refresh* periódico das três tabelas pequenas.
34. Como dono do projeto, quero o Airbyte ligado só em janela de sync, com o simulador desligado, para caber nos ~9,7 GB
    do Docker.

**Carga e qualidade**

35. Como engenheiro de dados, quero o JSONL carregado por `COPY INTO` como texto (CSV com `FIELDTERMINATOR`,
    `FIELDQUOTE`, `ROWTERMINATOR` e encoding exatos, definidos no teste) numa `stg` em HEAP com `DISTRIBUTION =
    ROUND_ROBIN`, para que o Synapse aceite o formato que o Airbyte grava. O teste do Synapse (D19) compara esse caminho
    com `FILE_TYPE = 'JSONL'` nativo (preserva o documento inteiro? como trata linha quebrada, UTF-8 e `\n`?) e a
    escolha fica registrada.
36. Como engenheiro de dados, quero `ISJSON()` separando linhas quebradas para uma tabela de rejeitadas, para o limite
    de 1% valer sobre elas.
37. Como engenheiro de dados, quero `OPENJSON` abrindo o envelope `_airbyte_data` com fallback `JSON_VALUE` se o teste da
    D19 falhar, para a abertura do JSON não bloquear o projeto.
38. Como engenheiro de dados, quero que a `stg` tenha uma linha por evento e os campos `cdc_operation`, `cdc_commit_ts`,
    `cdc_sequence`, `cdc_source_system` (mapeados de `_ab_cdc_*`; linha não apagada → `u`, apagada → `d`; revisto em 2026-11-23, o Airbyte não emite `r`), para respeitar o contrato canônico.
39. Como engenheiro de dados, quero tudo em UTC na `stg` e o D-1 calculado no `dw` com `AT TIME ZONE` usando o
    identificador **Windows** do fuso de Brasília (`E. South America Standard Time`, confirmado em
    `sys.time_zone_info` no pool; `America/Sao_Paulo` não é aceito), para o fechamento diário bater com o dia de
    Brasília. Testado com registros próximos à meia-noite UTC e à de Brasília.
40. Como engenheiro de dados, quero o `ctl` registrando lote e arquivo por tabela, para recarga não duplicar (o `COPY
    INTO` não lembra arquivos lidos).
41. Como engenheiro de dados, quero reprocessar apagando o lote da `stg` e recarregando com o mesmo resultado, para a
    carga ser idempotente.
42. Como engenheiro de dados, quero que uma carga nova recupere o pendente sem duplicar, para falha parcial não deixar
    buraco.
43. Como engenheiro de dados, quero a carga **falhando sem marcar o `ctl`** quando: arquivo ilegível ou erro do `COPY
    INTO`; coluna esperada sumiu ou envelope diferente; landing ≠ `stg` + rejeitadas; rejeitadas > 1% do lote; soma
    monetária da `stg` ≠ soma na origem, para erro nunca virar dado aceito.
44. Como engenheiro de dados, quero que linha com problema (JSON quebrado, PK nula) vá para a tabela de rejeitadas com a
    contagem no `ctl`, sem derrubar a carga abaixo do limite.
45. Como engenheiro de dados, quero a conferência de soma monetária por tabela e por lote, para garantir exatidão em
    centavos. Regra (decisão 2 da revisão adversarial): reduzir a `stg` à **última versão de cada PK** (por
    `cdc_sequence`), descartar deletes, somar e comparar com a origem lida **congelada** (simulador desligado, mesmo
    corte do sync). Valores monetários em `DECIMAL` com precisão e escala do modelo físico; nunca `FLOAT`.
46. Como engenheiro de dados, quero que mudança de schema na origem faça a carga falhar de forma controlada até o script
    ser ajustado pela esteira, e a execução seguinte recupere o lote.
47. Como engenheiro de dados, quero que scripts SQL sejam versionados, numerados e idempotentes, aplicados com a CLI
    (`sqlcmd`), para o que roda dentro do Synapse ficar no git.
48. Como engenheiro de dados, quero a deduplicação no `dw` pela **chave determinística do evento** (`source_system` +
    tabela + PK + `cdc_sequence`), inclusive entre lotes diferentes (retry do Airbyte grava o mesmo evento em arquivo
    novo), para a entrega *at-least-once* não duplicar receita nem estorno.

**Orquestração (ADF)**

49. Como dono do projeto, quero um pipeline do ADF no Terraform que liga o pool por atividade Web na REST API com
    *managed identity*, para o orquestrador ter a visão empresarial.
50. Como dono do projeto, quero um loop `Until` esperando o pool ficar `Online` antes das procedures, para elas não
    falharem em pool ainda subindo.
51. Como dono do projeto, quero a pausa no caminho "ao concluir" (sucesso, falha ou *skipped*) e um segundo `Until`
    confirmando `Paused` (a REST devolve 202 assíncrono), para o pool não ficar ligado por falha de atividade. O ADF
    **não** cobre cancelamento manual nem timeout do pipeline: isso é coberto pela US 71.
52. Como dono do projeto, quero que a verificação de lote novo aconteça **antes** do `resume`, e que sem lote novo a
    execução termine sem ligar o pool, para não pagar hora à toa.
53. Como dono do projeto, quero concorrência 1 no pipeline, para a execução seguinte esperar.
54. Como dono do projeto, quero o gatilho diário declarado no Terraform e **desligado**, para mostrar o desenho de
    produção sem agendar nada.
55. Como dono do projeto, quero 1 a 3 cargas manuais no projeto inteiro, para limitar as horas de Synapse.

**Modelagem do `dw` (etapa B) e cliente**

56. Como Financeiro, quero margem por dia, cidade e restaurante já líquida de estornos, para saber quanto a plataforma
    ganhou de fato.
57. Como Financeiro, quero extratos de restaurante e motorista que conferem com a soma dos repasses, para pagar o valor
    correto.
58. Como Financeiro, quero que um pedido antigo não mude de valor quando o produto ou restaurante mudar (dimensões
    SCD2, RN-32), para o fechamento passado não se alterar.
59. Como Financeiro, quero que o mesmo período consultado duas vezes devolva o mesmo número, para o dado ser
    reproduzível.
60. Como Financeiro, quero as invariantes da RN-33 como testes que passam, para ter a prova de que a conta fecha.
61. Como Financeiro, quero chaves órfãs detectadas por teste do `dw`, para nenhum fato apontar para dimensão ausente.
62. Como dono do projeto, quero a modelagem do `dw` feita antes da conta, olhando o dado local depois do fim da geração,
    para não gastar crédito desenhando.
63. Como dono do projeto, quero a granularidade por sync do SCD2 do Oracle declarada (não "histórico fiel"), para a
    limitação do conector (sem exclusões, mudança intermediária perdida) ficar explícita.
64. Como dono do projeto, quero uma task de medição de volume após a geração do histórico, para dimensionar as horas de
    DW100c da carga inicial.
65. Como dono do projeto, quero três agentes-cliente somente leitura (`cliente-financeiro`, `cliente-retencao`,
    `cliente-operacao`), criados via `agent-creator` na fase do harness, para avaliar se cada arquitetura resolve o
    problema de negócio; neste projeto só o `cliente-financeiro` atua.
66. Como dono do projeto, quero o veredito "resolve / resolve parcialmente / não resolve" do `cliente-financeiro` como
    critério de aceite da última task, para fechar o projeto contra o problema de negócio.

**Governança**

67. Como dono do projeto, quero a landing mantida inteira durante o projeto (fonte de reprocessamento) e removida no fim,
    e a `stg` guardando o lote, para reprocessar sem reextrair da fonte.
68. Como dono do projeto, quero nenhum registro cru de `customers`/`drivers` em logs, docs ou PRs, para respeitar o
    invariante mesmo com dado sintético.
69. Como dono do projeto, quero o agente sem nunca escrever em PRD, nem disparar carga ou pausar o pool por conta
    própria, para a autonomia dele ficar limitada ao dsv.
70. Como dono do projeto, quero estar alertado de que os alertas de budget têm 8 a 24 h de atraso, para saber que a
    proteção real é a pausa do ADF e a checagem de fim de sessão.

**Acrescentadas pela revisão adversarial do PRD (2026-11-13)**

71. Como dono do projeto, quero um comando `az` de pausa de emergência documentado e a checagem de fim de sessão com o
    estado do pool registrado (verificação independente do ADF), para o cancelamento manual do pipeline não deixar o
    pool ligado. Sem watchdog automático (decisão 1).
72. Como engenheiro de dados, quero a máquina de estados do `ctl` definida (descoberto, carregando, carregado,
    rejeitado, aplicado, falhou) com a ordem de confirmação explícita: o arquivo só vira "aplicado" depois do `dw`, para
    uma falha entre `stg`, `dw` e `ctl` ser recuperada pela execução seguinte.
73. Como engenheiro de dados, quero que o `dw` só aplique um lote quando todos os streams esperados dele chegaram à
    `stg`, para as invariantes da RN-33 não falharem por pedido sem itens ou estornos.
74. Como engenheiro de dados, quero o tratamento de DELETE do Postgres CDC (`_ab_cdc_deleted_at` com colunas não-PK
    nulas, conforme `REPLICA IDENTITY`) sem quebrar `NOT NULL` na `stg` nem a conferência monetária.
75. Como engenheiro de dados, quero comparar hash dos atributos de negócio antes de fechar e abrir vigência no SCD2 do
    Oracle, para o cursor `UPDATED_AT` (que reenvia o último registro) não criar versões idênticas.
76. Como dono do projeto, quero uma tabela de orçamento do Warehouse (teste D19, depuração, cargas, armazenamento e
    *restore points* mesmo com o pool pausado, ADLS, ADF) e o custo medido por resource group, para provar o teto de
    US$ 20 e a reserva de 25%.
77. Como dono do projeto, quero uma checklist de encerramento (pool pausado, SAS revogado, slot removido, landing
    removida, destino do state e das evidências decidido, nenhum recurso pago esquecido), para fechar o projeto sem
    recurso esquecido.
78. Como Financeiro, quero uma matriz pergunta de negócio → consulta → resultado esperado → tolerância, para o veredito
    do `cliente-financeiro` ser reproduzível por outro avaliador.

## Implementation Decisions

**Módulos**

1. **Infra base (Terraform):** resource group, ADLS Gen2 com container `landing`, budget 50/80/100%, storage do state
   remoto (bootstrap à parte). `azurerm` 4.x. Sem *service principal* do Airbyte (D15 corrigida).
2. **Infra warehouse (Terraform):** Synapse workspace + DW100c, ADF com pipeline e gatilho (desligado), RBAC mínimo,
   leitura do Synapse na landing. Lê outputs da base. A pasta de infra antiga da Fase 1 fica congelada como referência.
3. **Scripts SQL do Synapse:** numerados, idempotentes, aplicados por `sqlcmd`; cobrem schemas `stg`, `dw`, `ctl`,
   `COPY INTO`, rejeitadas, procedures de carga e de controle.
4. **Pipeline do ADF:** verificação de lote novo (sem ligar o pool) → `Web resume` → `Until Online` → procedures →
   `Web pause` (caminho "ao concluir") → `Until Paused`. Concorrência 1. RBAC da identidade do ADF: `resume`, `pause` e
   leitura do estado do pool. Cancelamento manual e timeout do pipeline não disparam a pausa: cobertos pelo comando de
   emergência e pela checagem de fim de sessão (US 71).
5. **Prova do Airbyte (local):** procedimento e relatório; não é módulo de produção. Fora da esteira (D12).
6. **Agentes-cliente:** três subagentes somente leitura em `domain/`, criados na fase do harness.
7. **Esteira `github-cd`:** pré-requisito de outro projeto; aqui entra como dependência com stub (D24, ADR 016).

**Interfaces e contratos**

- **Landing:** uma pasta por stream do Airbyte, JSONL com envelope `_airbyte_data` (+ `_ab_cdc_*` no Postgres).
- **Contrato `stg`:** `cdc_operation`, `cdc_commit_ts`, `cdc_sequence`, `cdc_source_system` (`postgres-ubereats`,
  `oracle-ubereats`), operação só `u`/`d` (revisto em 2026-11-23: o Airbyte não emite `r`); mapeamento `_ab_cdc_*` → `cdc_*` conforme F4.6 do modelo físico. Oracle: `cdc_*`
  derivado de `UPDATED_AT` (vigência = `updated_at`, não commit).
- **`ctl`:** chave = lote × tabela × arquivo; guarda estado, contagens (carregadas, rejeitadas) e somas monetárias. O
  lote é identificado a partir de uma execução concreta do Airbyte (identificador informado pelo usuário ao disparar o
  ADF). Estados e ordem de confirmação na US 72.
- **Chave do evento no `dw`:** `source_system` + tabela + PK + `cdc_sequence`; separada da chave de lote/arquivo do
  `ctl` (que controla só a ingestão física).
- **Reconciliação monetária:** estado final por PK na `stg` contra a origem congelada (US 45).
- **Ordem de execução:** Airbyte (liga → sync → desliga) → usuário confere → usuário dispara o ADF (liga pool → carga →
  pausa).

**Decisões técnicas relevantes**

- Kimball em três schemas; sem medalhão no Synapse (D6). MongoDB e Debezium fora (D9, D10).
- Carga via `COPY INTO` em `stg` HEAP, com `OPENJSON` (fallback `JSON_VALUE`); `ERRORFILE` não valida JSON, por isso
  `ISJSON()`.
- Reprocessamento = apagar o lote da `stg` e recarregar; deduplicação no `dw`.
- Qualidade **bloqueante** vs **só registra** conforme as respostas 9 do grill; limite de 1% sobre rejeitadas.
- Segredos sem Key Vault (D18); região `eastus2` com plano B `eastus` (D2).
- A esteira só aplica estrutura, nunca dado (logs públicos). A carga roda no ADF (logs privados).
- Estimativa de custo do `plan` vem da API pública de preços da Azure (escopo do `github-cd`).
- Retenção: landing inteira até o fim do projeto; `stg` mantém o lote.

**Ordem e dependências (relógio)**

- Etapa A inteira e a etapa B antes da conta; a conta depende também de `azure-lakehouse` e `azure-kappa` estarem
  prontos (D23); a medição de volume e a modelagem do `dw` dependem do fim da geração do histórico.
- Com a conta: teste do Synapse → `apply` de base e warehouse → sync → 1 a 3 cargas → conferência → veredito.

## Testing Decisions

**O que é um bom teste:** valida comportamento externo observável (contagens, somas, estado do pool, resultado de
consultas), não a implementação interna dos scripts. Cada critério abaixo é verificável e vira critério de aceite de
task (regra `definicao-de-pronto.md`).

**Seams (propostos; a confirmar com o usuário):**

1. **Terraform:** `terraform validate` e `plan` por módulo (`base`, `warehouse`), incluindo `plan` com `env=prd`; teste
   nativo (`terraform test`) para convenções de nome por `env`. É o seam mais alto para infra sem conta.
2. **Banco SQL isolado (lógica, não plataforma):** scripts de `stg`/`dw`/`ctl` exercitados em um SQL Server local
   (container) com fixtures JSONL sintéticas; vale para regras de rejeição, `ISJSON`/`OPENJSON`, contagens,
   reconciliação, deduplicação por chave do evento, máquina de estados do `ctl` e recuperação após falha injetada
   (após COPY, após validação, durante o `MERGE`, antes do `ctl`). **Não prova** `COPY INTO`, CTAS, distribuição
   (HASH/ROUND_ROBIN/REPLICATE), restrições do `MERGE` no Dedicated, HEAP distribuído nem a memória do `OPENJSON` no
   DW100c: isso fica para o teste do Synapse e para as validações adiadas. Complemento sem conta: teste `pytest` com
   `sqlglot` (dialeto T-SQL) barrando construções proibidas no Synapse (triggers, UDF escalar, `MERGE` não suportado).
3. **Pipeline do ADF:** validar a definição (`terraform validate`/JSON do pipeline) e, com a conta, execuções
   controladas: caminho feliz, erro forçado, sem lote novo.
4. **Testes Python (`pytest`/`ruff`)** em `azure/tests/` para utilitários de apoio (conferência de soma na origem,
   verificação de estado do pool por CLI), na linha de `test_adls_sink_cdc_mapping.py`.
5. **Consultas do `cliente-financeiro`** sobre o `dw` para os critérios da etapa B.

**Critérios de aceite testáveis**

*Acrescentados pela revisão adversarial (2026-11-13):*
- Fixtures de evento: insert, update, delete, snapshot (vira `u`, revisto em 2026-11-23) e reentrega do mesmo evento em lote diferente →
  um único efeito no `dw`; eventos fora de ordem respeitam `cdc_sequence`.
- Falha injetada entre COPY, validação, aplicação no `dw` e `ctl`: a reexecução chega ao mesmo estado final.
- Fixtures de schema: coluna adicionada, removida, renomeada, tipo alterado e envelope alterado → carga falha de forma
  controlada.
- Lote incompleto (stream ausente) não é aplicado ao `dw`.
- Fronteira de fuso: pedido às 01:30 UTC cai no dia anterior em Brasília; `E. South America Standard Time` existe em
  `sys.time_zone_info`.
- Matriz de falha do ADF (com conta): falha do resume, timeout do `Until`, erro de procedure, falha da pausa, estado
  `Paused` confirmado; sem lote novo → nenhuma chamada de `resume`.
- SAS do Airbyte: escopo restrito ao container `landing` e validade curta, conferidos por script.
- State remoto: lock testado com duas execuções concorrentes e restauração de versão anterior do blob (com conta).
- Slot: duas syncs separadas com alterações entre elas capturadas sem remover o slot.
- Scan de valores-sentinela em logs do Airbyte, saídas de `sqlcmd`/`pytest` e artefatos de CI: nenhum registro cru.
- Custo: relatório por resource group no fim, com o método de atribuição; lembrar do atraso de até 24 h.
- Esteira: "stub validado" é distinto de "deploy real validado"; T1 a T8 estão definidos na ADR 016.

*Etapa A (sem conta):*
- A prova local do Airbyte termina o sync completo do histórico sem exit 137.
- `terraform validate` verde em `base` e `warehouse`; `plan` com `env=prd` roda sem alterar o código.
- Esteira `github-cd` com T1 a T8 verdes com stub.
- Scripts SQL aplicam duas vezes no banco local sem erro e sem mudança de estado (idempotência).
- Fixture com JSON quebrado: vai para as rejeitadas; > 1% do lote faz a carga falhar e o `ctl` não marcar.
- Fixture com coluna removida: carga falha de forma controlada.
- Recarga do mesmo lote: contagem da `stg` igual à da primeira execução.
- Landing = `stg` + rejeitadas, por tabela; soma monetária da `stg` = soma na origem.

*Com a conta:*
- Teste do Synapse: pool criado, `OPENJSON` e autenticação só Entra testados, pool **pausado**.
- Budget 50/80/100% criado com o primeiro recurso pago.
- Execução do ADF disparada pelo usuário: liga o pool, carrega a `stg`, marca o `ctl` e termina com o pool **pausado**,
  inclusive com erro forçado; sem lote novo termina **sem ligar** o pool.
- Pool pausado fora das cargas, verificado no fim de cada sessão.
- Gasto do Warehouse ≤ US$ 20 e reserva de 25% intocada.

*Etapa B (critérios do cliente):*
- Invariantes da RN-33 passam como teste; pedido antigo não muda de valor após mudança de produto/restaurante (SCD2);
  extratos de restaurante e motorista conferem com a soma dos repasses; mesmo período, mesmo número; veredito "resolve"
  do `cliente-financeiro`.

**Testes na Azure adiados (decisão do usuário, 2026-11-13):** não há como executar agora nenhum teste que dependa da
conta. Ficam anotados para depois da abertura da conta e das etapas correspondentes:
- teste do Synapse (D19): `OPENJSON` e autenticação só Entra no pool dedicado, e `COPY INTO` real de JSONL como texto;
- execuções do ADF (feliz, erro forçado, sem lote novo) e confirmação de `Paused`;
- `terraform plan`/`apply` contra a assinatura real e o `plan` com estimativa de custo;
- conferência de landing = `stg` + rejeitadas e de soma monetária contra os dados reais;
- verificação de pool pausado no fim de cada sessão e do gasto contra o teto de US$ 20.
Até lá, valem só os seams 1, 2 (banco local), 4 e a validação estática do seam 3. A etapa A segue sem conta.

**Prior art:** testes de `azure/tests/` (mapeamento CDC do sink); padrão `pytest`/`ruff` por trilha; gate
`/validar` + evidence-gate + `revisor-codigo` em cada task.

## Out of Scope

- Lakehouse e Kappa da Azure (projetos `azure-lakehouse`, `azure-kappa`); AWS e GCP.
- MongoDB no Warehouse; Debezium, Redpanda e sink no Warehouse.
- Consumo e visualização (Power BI, Genie, dashboards): a entrega termina no dado consultável por SQL.
- Alertas de falha do pipeline e de pool ligado (só o budget alert).
- Ambiente prd provisionado e a construção da esteira de CD (projeto `github-cd`).
- Liquidação com datas e fluxo de caixa; visão fiscal.
- Operação agendada: o gatilho diário fica desligado; sem manifesto de lote, script de ciclo ou pipeline "vigia".
- Key Vault, Azure SQL Database como solução principal (só contingência da D19) e Synapse Serverless.
- Databricks Free Edition no ADLS e tabelas/event hubs do Kappa.
- Política de fechamento e reabertura de período (watermark, dado tardio, *restatement*): decidida na etapa B, junto
  do desenho do `dw`. Contrato numérico monetário detalhado (precisão/escala por campo): também na etapa B, a partir do
  modelo físico.
- Watchdog automático de pool (alerta + runbook de pausa): descartado (decisão 1).

## Further Notes

- **Pendências fora do PRD:** ADRs 014–016 já aceitas; impacto da ADR 014 nas tasks 17/18 do `regeracao-f5` e na ADR
  013 é decisão do usuário; confirmar `DELETE` no simulador; projeto futuro `github-cd`; diagrama do Canva.
- **A confirmar na arquitetura:** suporte de Synapse Pipelines no Terraform (vs ADF); `sqlcmd` no runner e regra de
  firewall do Synapse (temporária, com permissão na identidade OIDC); senha opcional do Synapse no `azurerm`.
- **Riscos principais:** relógio de 30 dias acoplado a três projetos; cota do Synapse na free account; memória local do
  Airbyte; JSON via `OPENJSON` no pool dedicado ainda não provado.
- **Premissas a reconfirmar:** preço DW100c em `eastus2`; crédito exato da free account (valor lido no cadastro).
- **Revisão adversarial do PRD:** a decidir com o usuário (manual, Gemini e GPT; sem OpenRouter).
