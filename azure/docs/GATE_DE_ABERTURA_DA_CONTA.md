# Gate de abertura da conta Azure (task 17)

**Status:** montado em 2026-11-26; **a conta continua fechada**. O gate está pausado até as três arquiteturas da Azure
(Warehouse, Lakehouse e Kappa) estarem prontas sem conta ([ADR 015](../../docs/adr/015-orquestrador-e-relogio-da-free-account-azure.md)).
A esteira de CD não é pré-requisito ([ADR 020](../../docs/adr/020-esteira-de-cd-depois-da-conta-azure.md)).

Fontes legíveis por máquina: [`checklist.yaml`](../gate/checklist.yaml) e [`orcamento.yaml`](../gate/orcamento.yaml).
Testes: `azure/tests/test_account_gate.py`. O portão em si (`test_checklist_all_checked`) roda com
`python -m pytest -m account_gate azure/tests/test_account_gate.py` e fica vermelho até todos os itens estarem marcados.

## 1. Checklist de pré-cadastro

Itens de [PLANEJAMENTO_CONTA_AZURE.md](PLANEJAMENTO_CONTA_AZURE.md), seção 3, mais as exigências da ADR 015. Estado atual
(a fonte é o `checklist.yaml`):

| Tipo | Itens | Estado |
|---|---|---|
| Decisão do usuário | região, teto e alertas, tipo de conta e crédito, cartão e telefone | abertos |
| Só com a conta | ferramentas e `az login`, resource providers, service principal, estado remoto, budget primeiro | abertos (dependem do cadastro) |
| Código pronto sem conta | nomes e tags, landing sem VPN, Terraform e ADF, `dw` e matriz | **marcados, com evidência** |
| Outros projetos | `azure-lakehouse` e `azure-kappa` prontos sem conta | abertos (projetos ainda não abertos) |

Os itens "só com a conta" são do início do cadastro, não impedem a decisão de abrir: o gate exige os de decisão, de código e
de outros projetos antes do cadastro, e os de conta logo depois, antes do primeiro `apply`.

## 2. Orçamento do Warehouse (US$, `eastus2`, preços de tabela)

Preços: Synapse DW100c US$ 1,20/h; armazenamento do pool US$ 23/TB-mês; ADLS Hot US$ 0,0184/GB-mês; ADF US$ 1,00 por mil
execuções de atividade, US$ 0,00025/h de atividade externa e US$ 0,80/mês por pipeline inativo (API pública de preços da
Azure, 2026-11-26). Horas e volumes são **premissas**; a task 18 mede a taxa real e a task 22 recalcula.

| Item | Quantidade | Custo |
|---|---|---|
| Teste do Synapse (task 18) | 3 h de pool | US$ 3,60 |
| Depuração dos scripts e do pipeline no pool (tasks 19 a 21) | 4 h de pool | US$ 4,80 |
| Cargas (task 21): inicial e incrementais | 2,79 h de pool (cenário conservador da medição de volume) | US$ 3,35 |
| Matriz do veredito no Synapse (task 22) | 1,5 h de pool | US$ 1,80 |
| Armazenamento do pool, 30 dias | 10 GB | US$ 0,22 |
| Restore points com o pool pausado, 30 dias | 20 GB (cobrados como armazenamento) | US$ 0,45 |
| ADLS Gen2 (landing JSONL e estado do Terraform), 30 dias | 20 GB | US$ 0,37 |
| ADF: execuções de atividade | até 1.000 | US$ 1,00 |
| ADF: atividades externas (Web e procedures) por hora | 20 h | US$ 0,01 |
| ADF: pipeline inativo | 1 mês | US$ 0,80 |
| **Total previsto** | | **US$ 16,40** |

- **Teto do Warehouse:** US$ 20,00 (ADR 015). Sobra US$ 3,60 (18%).
- **Reserva de 25% do crédito intocada:** com crédito de US$ 200 (**a confirmar no cadastro**), a reserva é US$ 50 e o teto do
  Warehouse cabe nos US$ 150 restantes, que ainda atendem o Lakehouse e o Kappa. Se o crédito do Brasil for menor, o teste
  `test_reserve_is_untouched` obriga rever o teto antes de abrir.
- **Risco principal:** pool esquecido ligado custa US$ 28,80 por dia. A pausa pelo ADF e a rotina de fim de sessão
  (`PAUSA_DE_EMERGENCIA.md`) são a defesa; o orçamento acima já estoura se o pool ficar ligado mais de ~3 h além do previsto.
- Os custos do Lakehouse (Databricks Free Edition fora da subscription) e do Kappa (Event Hubs, Stream Analytics) entram nos
  orçamentos deles, dentro do que sobrar.

## 3. O que falta para abrir

1. Fechar o desenho e deixar prontos, sem conta, `azure-lakehouse` e `azure-kappa` (projetos próprios).
2. Decisões do usuário do checklist (região, teto, tipo de conta, cartão).
3. A **decisão de abrir a conta é do usuário** e fica registrada aqui, com data, quando acontecer: _pendente_.
