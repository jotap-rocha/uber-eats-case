# Triagem da revisão adversarial do PRD (azure-lakehouse)

Triado em 2026-12-02 a partir de [02b-judge-gpt.md](02b-judge-gpt.md) e [02b-judge-gemini.md](02b-judge-gemini.md).
**Aplicado em 2026-12-02** ao `02-prd.md` (worktree `D:/projetos/uber-eats-lakehouse`): R2, R5 e A-1 a A-27, exceto o que
depende de R1, R3 e R4 (marcados **[PENDENTE]** no PRD).

Legenda: **ACEITO** (entra no PRD) · **DECIDIR** (muda uma decisão sua) · **PARCIAL** · **REJEITO** (com motivo).

## Verificado antes de triar

| Afirmação | Resultado |
|---|---|
| Assinatura Free Trial não serve ao Azure Databricks (exige pay-as-you-go, sem spending limit, aumento de cota de vCPU) | **Plausível e grave.** A página oficial de limites diz que assinatura free trial não é elegível a aumento de cota ([limites](https://learn.microsoft.com/en-us/azure/azure-resource-manager/management/azure-subscription-service-limits)); a exigência "não pode ser Free Trial" vem de respostas da equipe Microsoft no [Q&A](https://learn.microsoft.com/en-us/answers/questions/1544/azure-databricks-is-not-available-in-free-trial-su). Cota por família de VM pode ser 0 mesmo com cota regional 4 ([Q&A 2026](https://learn.microsoft.com/en-us/answers/questions/5669529/azure-free-trial-shows-vcpu-quota-but-databricks-c)). **Não confirmei na página oficial "Before you begin"**; precisa ser lida antes da conta |
| Pipeline serverless exige edição ADVANCED | **Confirmado** ([doc](https://learn.microsoft.com/en-us/azure/databricks/ldp/concepts/how-to-use-pipelines)). O PRD só diz "Premium" |
| Budget do Azure não interrompe recurso e atrasa | Conhecido e correto (Cost Management só notifica) |
| `deliveries` é 1:N com `orders` (Gemini) | **Falso.** `uq_deliveries_order_id UNIQUE (order_id)` (RN-06): uma entrega por pedido |
| `stock_movements.quantity` pode ter sinal (Gemini) | **Não:** `quantity > 0`; o sentido vem de `movement_type IN ('consumption','restock')` |
| Status terminais de `deliveries` | `delivered` e `undelivered` (`finished_at` preenchido só neles) |

## O que muda o projeto (decisão sua)

| # | Ponto | Fonte | Proposta |
|---|---|---|---|
| **R1** | **A premissa "free account de 30 dias" pode não criar workspace Databricks.** Pode exigir converter para pay-as-you-go (e remover o spending limit), o que contraria a ADR 015 e o aviso da D13 ("não está pré-aprovado") | GPT 1.2, Gemini 1 | DECIDIR. Antes de abrir a conta: ler a página oficial, confirmar o tipo da assinatura e se serverless/Lakeflow aparece sem conversão. Se exigir conversão, é decisão sua com custo real; o teto de US$ 25 vira regra operacional, não do Azure. Afeta também o Warehouse (Synapse): o gate de abertura da conta é desse projeto e eu não o alterei |
| **R2** | **`cutoff_ts` sobre `cdc_commit_ts` está errado.** No snapshot inicial do Airbyte, `_ab_cdc_updated_at` é a hora do sync (MongoDB documenta isso; Postgres idem pelo Gemini). Se o sync na conta for depois do corte, o filtro descarta o histórico | GPT 1.6b, Gemini 1, 3, top 1 | ACEITO. O corte passa a valer sobre **timestamp de negócio** (`placed_at`, instante terminal do atendimento, `finished_at`), igual à referência. `cdc_commit_ts` fica só para ordenação e deduplicação. O perfil do MongoDB é estático (janelas iguais todo dia, RN-41): sem corte temporal |
| **R3** | **A estatística de G2 não sustenta "99,9%".** 235 testes a 0,1% dão ~21% de chance de algum falso positivo; a aproximação normal erra em restaurante pequeno (exemplo do Gemini: n=10, p=0,05, observar 3 dá ~1,15%, não 0,1%) | GPT 1.7, Gemini 1 e 3 | ACEITO. **DECIDIR o método:** recomendo teste binomial unilateral **exato** por restaurante, com **Bonferroni** (alfa por restaurante = 0,001 / 235), para o 99,9% valer para o conjunto. Cálculo exato na Gold por Python (pandas UDF) e na referência por script local independente (`scipy`), assim A6 deixa de ser a mesma fórmula nos dois lados |
| **R4** | **`p` mistura perda do restaurante com falha de entrega (plataforma).** Restaurante em região de entrega ruim seria marcado por culpa da plataforma | Gemini 2 e 3 | DECIDIR. Recomendo `p` e a marca de G2 só sobre causas **do restaurante**; a perda da plataforma continua em G1 e G2 como valor, sem entrar no teste. Ajusta a leitura de P4 (D10), não a D3 |
| **R5** | **Ordem do serverless:** a prova exige um workspace, e o workspace nasce no Terraform do próprio projeto | GPT 1.4, Gemini 2 | ACEITO. Apply em dois estágios: (1) só workspace + SQL warehouse, com `plan`, estimativa e ok → (2) prova do serverless → (3) resto do Terraform. Fallback para cluster clássico é **reconfiguração manual** decidida por você, não automática |

## Aceitos (entram no PRD)

| # | Ponto | Fonte | Mudança |
|---|---|---|---|
| A-1 | Budget é monitoramento, não teto (US 5) | GPT 1.1, Gemini | Reescrever US 5. Controles reais: *timeout* no Job e no pipeline, `auto_stop` curto no SQL warehouse, estimativa de custo antes de cada execução, conferir o consumo entre execuções; ciclos de depuração entram na projeção |
| A-2 | Edição `ADVANCED` do pipeline | GPT 1.3 | Declarar no bundle e no custo. Conferir a tarifa de Lakeflow serverless e de SQL warehouse serverless (a de "interativo/automatizado" não as discrimina) |
| A-3 | **A5 e US 22 se contradizem** (`sem janela` é aviso e é falha) | GPT 5.1, Gemini 5 | `sem janela` é resultado válido e medido à parte; A5 falha só quando uma posição calculada diverge da referência, ou quando falta posição havendo perfil. A5 passa a **comparar** a posição com a referência, não só contar nulos |
| A-4 | **MongoDB fora da referência** (A5 sem oráculo) | GPT 1.5, Gemini 2 e top 1 | O exportador da referência lê também o MongoDB (somente leitura) para a posição na janela |
| A-5 | Vazamento de lógica entre referência e pipeline | GPT 1.5 e 3.1, Gemini 3 e 4 | Acrescentar **casos de mesa** (10 a 20 atendimentos escolhidos, resultado esperado escrito à mão a partir dos eventos brutos): cascata RN-34, ruptura com comprometido, bordas de janela, entrega falhada, causas. A referência vira "reconciliação"; os casos de mesa são o "oráculo" de negócio |
| A-6 | Consistência da referência | GPT 2.5 | Uma única transação `REPEATABLE READ, READ ONLY` para toda a geração; guardar `cutoff_ts`, hash das consultas e dos arquivos, e a versão do código |
| A-7 | Política de `DELETE` (o PRD dizia "vira aviso", o que o `APPLY CHANGES` não faz sozinho) | GPT 1.6c e 3.3, Gemini 1 | Nenhum `d` é aplicado na v1. Tabelas de histórico (`restaurant_order_status_transitions`, `stock_movements`, `order_items`): `d` **derruba** a execução (`expect_or_fail`). Cadastros: `d` vai para uma tabela de quarentena contada. Confirmar se o simulador faz `DELETE` |
| A-8 | `cdc_sequence`: tipo, conversão do LSN, desempate, nulo no snapshot | GPT 1.6a, Gemini 4 | Definir tipo e conversão; desempate por `cdc_commit_ts` e depois nome do arquivo e posição; relatório da prova do Airbyte registra o que vem no snapshot. Para o MongoDB, `_ab_cdc_cursor` pode ser opaco |
| A-9 | `DECIMAL`: conversão no primeiro parse e falha explícita | GPT 1.6d, Gemini 3 | Ler monetário como `STRING` e converter com checagem (`expect_or_fail` se um valor não nulo virou nulo; `_rescued_data` vazio). Precisão e escala = DDL (`numeric(12,2)`) |
| A-10 | **G3 precisa de especificação** | GPT 2.1, Gemini 2 | Escrever no PRD (ver abaixo o que já tem resposta no modelo) |
| A-11 | RN-34: herança da causa e casos de borda | GPT 2.2, Gemini 2 | **PARCIAL.** A objeção de 3 atendimentos cai: RN-03 limita o pedido a **2 restaurantes**. Ficam as bordas (os dois perdidos por causa própria; o outro sem causa válida; cascata x entrega falhada), escritas no PRD e cobertas pelos casos de mesa |
| A-12 | G2: linhas mensais x métrica anual; mês sem pedido | Gemini 2 e 5 | Colunas anuais com sufixo (`esperado_ano`, `acima_do_acaso_ano`); mês sem atendimento: sem linha. Valores comparados com tolerância e escala explícitas |
| A-13 | A2: junção com causa nula | Gemini 5 | Comparar com `IS NOT DISTINCT FROM`, ou chave de causa `concretizado` explícita |
| A-14 | A4 é tautologia; A3 por amostra; A1 só confere chaves | GPT 5, Gemini 5 | A3 e A4 comparados **por atendimento** com a referência (causa e responsável, 100% da cascata); A1 inclui valor e horário. Em A4 a redação é "diferença" |
| A-15 | A7 ignora o tempo até a reposição | GPT 5, Gemini 5 | A7 compara também o tempo até a próxima reposição; sem reposição = nulo explícito, não zero |
| A-16 | A8: amostra sem tamanho nem bordas | GPT 5, Gemini 5 | Amostra fixa com tamanho e casos obrigatórios (antes da criação, exatamente no instante, entre transições, após o fim, cascata, entrega falhada); consulta definida (visão de intervalos `valid_from`/`valid_to` na Silver, por `LEAD(occurred_at)`) |
| A-17 | A9: hash sem definição, e segunda execução pode ser no-op | GPT 5, Gemini 5 | Hash sobre linhas canônicas ordenadas, sem colunas voláteis; a segunda execução faz **refresh completo** (não incremental vazio) |
| A-18 | C1 só confere esquema | GPT 5.3 | Dividir em estrutura (nome, tipo, escala, nulabilidade, chave) e semântica (qualidade, classificação, descrição). Continua fora do veredito |
| A-19 | Fuso: serverless usa UTC | GPT 2.3 | Declarar `spark.sql.session.timeZone` e a interpretação por coluna; janelas: regras para borda inclusiva, sobreposição e perfil ausente |
| A-20 | Segurança por exclusão de coluna não é controle de acesso | GPT 2.4 e 4.6, Gemini 2 e 4 | Grants no Unity Catalog: Bronze só do pipeline e do operador; consumidores só em Silver e Gold; `reference/` separado; SAS do Airbyte restrito à `landing`, TTL curto. Auditar `actor`, `reason`, `end_reason`, `failure_reason` (conteúdo é enumerado nos `CHECK`, risco baixo) |
| A-21 | Metastore do Unity Catalog | Gemini 1 e 3 | Não criar metastore às cegas: checar se a região já tem o padrão; criar só catálogo, credencial e *external location*. Resource group **próprio** do Lakehouse (teardown atômico) |
| A-22 | Teardown incompleto | GPT 4.5 | Inventário do que é do Lakehouse (workspace, access connector, credencial, *external location*, SQL warehouse, pipeline, Job, budget) x compartilhado (landing, `reference/`) |
| A-23 | Recuperação de falha e reprocessamento | GPT 2.6 | Seção curta: falha em tabela isolada, reset de checkpoint, mudança de schema, reexecução após mudar código |
| A-24 | Prova do serverless genérica demais; sem ponto de parada | GPT 3.4 e 4.2 | A prova vira **fatia vertical** (landing → Bronze → Silver com CDC → Gold mínima → Job → conferência) com um insert, update, duplicado, delete, decimal, timestamp e chave composta. Ponto de decisão: se falhar, para e reavalia antes de gastar mais |
| A-25 | Oplog do MongoDB e relatório da prova local | GPT 4.3 | Relatório registra tempo do snapshot, retenção do oplog, retomada após interrupção, `DELETE` e a estrutura real do JSONL |
| A-26 | Custo: DBU não estimada, storage fora da conta, ciclos de depuração | GPT 4.1 e 4.4, Gemini 4 | Dizer se o teto de US$ 25 inclui storage; estimar ciclos de depuração; modo Development x Production do pipeline |
| A-27 | Float em A6 | Gemini 4 | Resolvido por R3 (Python) mais escala e tolerância explícitas |

### G3: o que já tem resposta no modelo (para escrever no PRD, A-10)

- **Sentido do movimento:** `quantity > 0` sempre; `consumption` baixa, `restock` repõe (`CHECK` do modelo físico). Só esses dois tipos existem.
- **Saldo no instante t:** como `stock_items.quantity_on_hand` é o saldo final e a medição do grill mostrou saldo = soma dos
  movimentos, `saldo(t) = soma(restock até t) − soma(consumption até t)`. O estoque inicial entra como `restock` (F5.4). **Confirmar
  na prova com os dados** que não há saldo inicial fora dos movimentos.
- **Comprometido (RN-39):** atendimentos aceitos e ainda não em preparo, pela ficha técnica × quantidade, no instante da rejeição.
  Ainda falta: o **próprio** atendimento rejeitado entra? fronteira `<` ou `<=`? mesmo insumo em dois itens do atendimento
  (agregar por `restaurant_order_id` e `stock_item_id` antes de comparar)?
- **Fichas técnicas:** o modelo não tem histórico de `product_recipes`; tratar como imutáveis no ano e **escrever isso como premissa**.
- **Item faltante:** pode haver mais de um insumo insuficiente; **decidir se G3 tem uma linha por item faltante** (recomendo: todos).
- **Reposição:** `movement_type = 'restock'` posterior à rejeição; sem reposição até o corte = nulo, unidade em minutos.
- **Unidades:** `unit IN ('unit','gram','portion')`; a ficha e o item compartilham o `stock_item_id`, então não há conversão. Registrar.

## Rejeitados ou parciais

| Ponto | Veredito | Motivo |
|---|---|---|
| `orders` 1:N `deliveries` (Gemini 2) | REJEITO | `UNIQUE (order_id)` em `deliveries` (RN-06) |
| Sinal da quantidade em `stock_movements` (Gemini 2) | REJEITO | `quantity > 0`; o sinal vem do tipo |
| "SAS é a única credencial" é falso (Gemini 1) | PARCIAL | Correto que há login do Azure, perfil do Databricks e acesso local ao Postgres e ao MongoDB. Corrigir a US 37 para "única credencial **na nuvem** além da identidade do usuário e do OIDC" |
| Referência não é oráculo independente (GPT 1.5) | PARCIAL | A5/A6/A7 sim (tratado em A-4, A-5 e R3); a referência continua útil como reconciliação |
| Trocar `APPLY CHANGES` por SCD2 ou tabela de eventos nos históricos (GPT 3.3) | PARCIAL | Para transições e movimentos já são append-only na fonte (chave com número de sequência); aplicar como tabela de eventos, sem `d`. Cadastros ficam em SCD1. Sem SCD2 na v1 |
| Preços do serverless sem os SKUs certos (Gemini 1) | ACEITO como pendência | Conferir na página de preços antes da conta; não alterei o PRD |
| Nome `AUTO CDC INTO` no lugar de `APPLY CHANGES` | ACEITO (detalhe) | Citar a sintaxe atual no PRD |
| Consolidação dos 3 projetos no relógio de 30 dias (Gemini 2, GPT 4.2) | PARCIAL | Já é risco listado; acrescentar reserva de contingência e o ponto de parada de A-24. Estimar volume em linhas na task de medição |

## Próximo passo (atualizado)

Decisões R1, R3 e R4 pendentes; depois, adendo à ADR 022 e tasks. Texto original:

1. Você decide **R1 a R4** (R5 é ordem; só pedi confirmação).
2. Eu reescrevo o PRD com R1 a R5 e A-1 a A-27. O arquivo está no worktree; como você pediu para trabalhar só neste repositório, preciso
   que me diga: **trazer o `02-prd.md` (e o harness, a matriz, a regra e o agente reescrito) para cá**, ou editar no worktree.
3. As mudanças de R3, R4 e R2 alteram critérios de aceite da seção 2 dos objetivos (A5, A6) e a regra de `cutoff_ts`; precisam de
   ADR curto ou adendo à ADR 022.
