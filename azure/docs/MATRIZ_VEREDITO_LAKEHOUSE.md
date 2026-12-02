# Matriz do veredito do cliente-retencao (Lakehouse, desenho Azure: pedidos perdidos)

**Status:** esqueleto criado em 2026-12-02 (fase `harness-design`) e **ajustado após a revisão adversarial do PRD**
([triagem](../../.claude/projetos/azure-lakehouse/02b-triagem.md)). As colunas "Consulta de referência", "Esperado" e "Evidência"
são preenchidas pelas tasks de build; a execução no Lakehouse é no **Databricks Free Edition (`DEV`)**, com landing no MinIO ([ADR 023](../../docs/adr/023-lakehouse-no-free-edition-com-landing-no-minio.md)); a coluna "Evidência" fica **pendente de execução** até a task rodar. As consultas de referência ficam em
`azure/matrix/lakehouse_reference.sql` e os casos de mesa em `azure/matrix/lakehouse_casos_de_mesa.*` (a criar).

Fonte das perguntas e dos critérios: seção 2 de
[`shared/docs/OBJETIVOS_DE_NEGOCIO_POR_ARQUITETURA.md`](../../shared/docs/OBJETIVOS_DE_NEGOCIO_POR_ARQUITETURA.md) e
[ADR 022](../../docs/adr/022-lakehouse-pedidos-perdidos-no-azure-databricks.md). Detalhe de medição: "Testing Decisions" do
[PRD](../../.claude/projetos/azure-lakehouse/02-prd.md). Quem consome: o agente `cliente-retencao` (somente leitura).

## Como funciona

1. **Quem executa a referência** é a task de build, localmente, **somente leitura**, numa única transação
   `REPEATABLE READ, READ ONLY` no Postgres e no MongoDB, na `cutoff_ts` do projeto e sem atendimentos em andamento. Grava só
   agregados e chaves de atendimento (nunca `customer_id`) em `evidencias/tasks/<id>/`, com `cutoff_ts`, hash das consultas e dos
   arquivos e versão do código.
2. **Casos de mesa:** 10 a 20 atendimentos com resultado escrito **à mão** a partir dos eventos brutos (cascata, ruptura com
   comprometido, bordas de janela, entrega falhada, causas, status em instantes de borda). São independentes da referência: se a
   referência e o pipeline errarem juntos, os casos de mesa pegam.
3. **Quem executa as conferências** é a tarefa 2 do Job `lakehouse_run`, que grava `ctl.conferencias` (critério, esperado, obtido,
   resultado, `cutoff_ts`, execução). A task de build copia o resumo (contagens e diferenças) para as evidências.
4. **Quem julga** é o `cliente-retencao`: compara obtido x esperado dentro da tolerância, linha a linha.
5. O veredito é gravado por quem invocou em `.claude/projetos/azure-lakehouse/veredito-retencao.md`.

## Regras da matriz

- Tolerância: a da seção 2 (**0 linhas**, **R$ 0,00**, **100%** em A7). Toda exceção precisa de justificativa escrita na linha.
- Valores monetários em `DECIMAL(12,2)`; comparação exata, sem `FLOAT`. Valores estatísticos (G2) com escala e tolerância explícitas.
- Junções que incluem a causa usam `IS NOT DISTINCT FROM` (atendimento concretizado tem causa nula).
- Linha sem evidência = falha ("sem evidência").
- Nenhuma linha usa dado cru de pessoas.
- Quem muda consulta, esperado ou tolerância para fazer um resultado passar invalida o veredito.

## Perguntas de negócio (P1 a P5) e tabelas

| # | Pergunta de negócio | Tabela | Critérios que a sustentam |
|---|---|---|---|
| P1 | Quanto da receita pedida se perde, por mês, cidade e restaurante? | G1 | A1, A2 |
| P2 | Por qual causa e responsável? Quanto é perda controlável? | G1 | A2, A3, A4 |
| P3 | Em que horário a perda acontece, em relação à janela de funcionamento? | G1 | A5 |
| P4 | Quais restaurantes concentram perda controlável acima do que o acaso explicaria? | G2 | A6 |
| P5 | Nas faltas de estoque, qual item faltou e quanto tempo antes da próxima reposição? | G3 | A7 |

## Critérios de aceite (A1 a A9)

Referência = calculada direto na origem (Postgres e MongoDB), mesma data de corte, sem atendimentos em andamento. O corte vale
sobre o **instante terminal do atendimento**, não sobre a hora do sync.

| # | Critério | Como se mede | Esperado | Tolerância | Evidência |
|---|---|---|---|---|---|
| A1 | G1 tem exatamente os atendimentos encerrados da origem | chaves faltando e duplicadas **e** valor, horário e status por linha | _a preencher_ | 0 linhas, 0 diferenças | pendente de execução |
| A2 | Receita pedida e perdida por mês, cidade e causa | junção completa com `IS NOT DISTINCT FROM` na causa | _a preencher_ | R$ 0,00 | pendente de execução |
| A3 | Todo perdido tem causa e responsável **corretos**; o cascata herda a causa certa | por atendimento, 100% dos perdidos e 100% das cascatas contra a referência | _a preencher_ | 0 divergências | pendente de execução |
| A4 | Perda controlável + perda do cliente = perda total | por atendimento (classe exclusiva e exaustiva) contra a referência, mais a soma por mês | _a preencher_ | diferença R$ 0,00 | pendente de execução |
| A5 | Posição na janela de cada atendimento igual à da referência | por atendimento; `sem janela` contado à parte | _a preencher_ | 0 divergências; 0 sem posição havendo perfil | pendente de execução |
| A6 | G2 mostra volume, taxa, esperado e a marca "acima do acaso" (ano inteiro); nenhum marcado é válido | tabela G2 × referência: teste binomial exato com Bonferroni sobre causas do restaurante, calculado por método independente (Gold em Python, referência com `scipy`) | _a preencher_ | 0 divergências | pendente de execução |
| A7 | Toda falta de estoque tem os itens faltantes e o tempo até a reposição iguais aos da referência | conjunto (`restaurant_order_id`, `stock_item_id`) e minutos até o `restock`; sem reposição = nulo | _a preencher_ | 100% | pendente de execução |
| A8 | Status de um atendimento num instante qualquer (RN-18) | amostra fixa com bordas obrigatórias, na visão de intervalos da Silver | _a preencher_ | 0 divergências | pendente de execução |
| A9 | Rodar de novo, sem dado novo, não muda nenhum número | hash de linhas canônicas por tabela Gold; a 2ª execução com *refresh* completo | iguais | 0 diferenças | pendente de execução |

## Conferências fora do veredito

| # | Conferência | Esperado | Evidência |
|---|---|---|---|
| C1 | Silver real = contrato ODCS (`azure/lakehouse/contracts/silver.odcs.yaml`): **estrutura** (nome, tipo, escala, nulabilidade, chave) e **semântica** (qualidade, classificação, descrição) | 0 diferenças | pendente de execução |
| CM | Casos de mesa (10 a 20 atendimentos com esperado escrito à mão) | 0 diferenças | pendente de execução |
| GR | Consumidor não lê a Bronze (grants do Unity Catalog) | acesso negado | pendente de execução |

## Veredito

- **Resolve:** A1 a A9 passam.
- **Resolve parcialmente:** A1 a A4 e A9 passam, e falha algum de A5 a A8.
- **Não resolve:** falha em A1 a A4 ou em A9.

Falha em CM (casos de mesa) é **alerta ao avaliador**: indica erro de regra compartilhado entre referência e pipeline. O
`cliente-retencao` o registra e pede a causa antes de aceitar A1 a A9.

**Premissa do dado sintético:** recusa, falta de resposta e desistência são sorteadas. "Nenhum restaurante acima do acaso" em P4
é resultado válido; a análise não aponta culpado onde o simulador sorteia.
