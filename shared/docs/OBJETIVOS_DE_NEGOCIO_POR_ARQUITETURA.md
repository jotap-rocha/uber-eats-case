# Objetivos de negócio por arquitetura

**Status:** aceito pelo usuário em 2026-11-02; seção 3 refeita em 2026-11-29; seção 2 refeita em 2026-12-01 (ADR 022). Fonte para o agente que assume o papel de **cliente** (dono do negócio) e
cobra os resultados de cada arquitetura.

Cada arquitetura do roadmap ([`ROADMAP_ARQUITETURA_MULTICLOUD.md`](ROADMAP_ARQUITETURA_MULTICLOUD.md)) resolve **um problema
de negócio diferente**, escolhido pelo que ela faz melhor. O mesmo problema se repete nas 3 nuvens, para que a comparação da
Fase 4 seja justa (mesma pergunta, implementação diferente).

As regras citadas (RN-xx) estão em [`modelagem/01-regras-de-negocio.md`](modelagem/01-regras-de-negocio.md).

---

## Visão geral: o mesmo negócio em três escalas de tempo

| Arquitetura | Problema de negócio | Horizonte | Quem pergunta | Em uma frase |
|---|---|---|---|---|
| **Warehouse** | Fechamento financeiro e conciliação de repasses | Dia / mês | Financeiro | **Fecha a conta** |
| **Lakehouse** | Pedidos perdidos: a receita que não entrou | Meses de histórico | Produto / Operação | **Entende o porquê** |
| **Kappa** | Falhas sistêmicas na operação (torre de controle por cidade) | Minutos | Operação | **Estanca a perda** |

O que separa as três não é a tecnologia, é a pergunta. Se uma entrega começar a responder a pergunta de outra (por exemplo,
o Kappa calculando margem financeira, ou o Warehouse tentando ser tempo real), ela saiu do escopo.

---

## 1. Warehouse: fechamento financeiro e conciliação de repasses

### Problema

"Quanto a plataforma ganhou **de fato** em cada dia, cidade e restaurante, depois dos estornos? E quanto devemos a cada
restaurante e a cada motorista?" O número precisa ser **oficial**: exato em centavos, reproduzível e fechado por período.

### Perguntas que o cliente faz

1. Qual foi a margem da plataforma ontem, por cidade? E no mês?
2. Quanto foi estornado no período, quanto a plataforma assumiu e por qual motivo (cancelamento, incidente procedente,
   motorista impossibilitado)?
3. Qual o extrato do restaurante X no mês: itens vendidos, comissão retida, repasse devido?
4. Qual o extrato do motorista Y: repasses de entrega e gorjetas recebidas?
5. Quais os 10 restaurantes que mais geram margem, e os 10 que mais geram estorno?
6. A conta fecha? Soma dos componentes = valor pago; soma dos reembolsos ≤ valor pago.

### Indicadores

| Indicador | Definição | RN |
|---|---|---|
| GMV | Soma dos valores pagos (itens + taxa de entrega + taxa de serviço), sem gorjeta | RN-19, RN-22 |
| Receita líquida de estornos | GMV − reembolsos | RN-08, RN-21 |
| Margem da plataforma por pedido | comissão + taxa de serviço + parcela da entrega − custo do meio de pagamento − estornos assumidos | RN-29 |
| Repasse devido ao restaurante | itens do atendimento retirado − comissão | RN-29 |
| Repasse devido ao motorista | parcela fixa da taxa de entrega (entregue ou cliente ausente) | RN-29 |
| Gorjetas | valor por motorista, fora do pagamento | RN-22 |
| Custo de estorno assumido | estornos de incidente procedente e de motorista impossibilitado | RN-14, RN-30 |
| Imposto embutido | por componente, decomposição do bruto | RN-09, RN-33 |

### Critérios de aceite (o cliente só aprova se)

- As invariantes da RN-33 são verificadas como teste e passam: soma dos reembolsos ≤ valor pago; cancelamento total
  reembolsa exatamente o pago; reembolsado por item ≤ valor alocado; o resultado não depende da ordem dos cancelamentos.
- O valor de um pedido antigo **não muda** quando o produto ou o restaurante mudam depois (preço congelado, RN-32;
  dimensões com histórico, SCD2).
- Um extrato de restaurante e um de motorista conferem com a soma dos repasses do período.
- O mesmo período, consultado duas vezes, devolve o mesmo número.

### Fora do escopo

Liquidação com datas (D+1, D+30) e fluxo de caixa (RN-29 diz que repasse é obrigação reconhecida). Visão fiscal de imposto a
recolher (RN-01 reabre a decisão se for preciso).

---

## 2. Lakehouse: pedidos perdidos, a receita que não entrou

Substitui "retenção do cliente e qualidade percebida" ([ADR 022](../../docs/adr/022-lakehouse-pedidos-perdidos-no-azure-databricks.md)):
a base não sustenta o churn (o cliente é sorteado ao acaso) e sustenta a perda, que tem causa e valor.

### Problema

"Quanto da receita pedida não entra, por quê, e sobre quanto disso a empresa tem alavanca?" Exige o ano inteiro e granular,
cruzando pedidos, transições de status, itens, fichas técnicas, movimentos de estoque e o dado semiestruturado do perfil do
restaurante (janelas de funcionamento no MongoDB).

### Definições

| Termo | Definição |
|---|---|
| Atendimento perdido | atendimento que não chegou ao cliente: recusado ou cancelado antes da retirada, ou retirado com a entrega falhada. É o grão; o pedido é agregação |
| Receita perdida | soma dos itens dos atendimentos perdidos, sem taxa de entrega nem gorjeta |
| Causa da perda | tabela fixa de motivo para causa e responsável (abaixo) |
| Perda controlável | perda cujo responsável é o restaurante ou a plataforma. Não é a "perda evitável" do Kappa (pedidos perdidos depois do alerta) |

| Motivo na origem | Causa | Responsável | Controlável |
|---|---|---|---|
| `out_of_stock` | falta de estoque | restaurante | sim |
| `restaurant_late` | atraso do restaurante | restaurante | sim |
| `restaurant_declined`, `restaurant_issue` | recusa ou problema do restaurante | restaurante | sim |
| `analysis_timeout` | restaurante não respondeu | restaurante | sim |
| `driver_unable` | falha na entrega | plataforma | sim |
| `customer_request` | desistência | cliente | não |
| `customer_absent` | cliente ausente | cliente | não |
| `other_restaurant_dropped` | efeito cascata (RN-34) | herda do outro atendimento | herda |

### Perguntas que o cliente faz

| # | Pergunta | Tabela |
|---|---|---|
| P1 | Quanto da receita pedida se perde, por mês, cidade e restaurante? | G1 |
| P2 | Por qual causa e responsável? Quanto é perda controlável? | G1 |
| P3 | Em que horário a perda acontece, em relação à janela de funcionamento? | G1 |
| P4 | Quais restaurantes concentram perda controlável acima do que o acaso explicaria? | G2 |
| P5 | Nas faltas de estoque, qual item faltou e quanto tempo antes da próxima reposição? | G3 |

### Entrega

Tabelas prontas para autoatendimento. O que o cliente faz com elas, e a camada de consumo, ficam fora.

| Tabela | Conteúdo |
|---|---|
| G1, atendimentos | uma linha por atendimento encerrado, concretizado ou perdido: valor, causa, responsável, horário, posição na janela e tamanho |
| G2, restaurantes por mês | volume, taxa de perda, valor perdido por causa e a comparação com o esperado pelo acaso |
| G3, rupturas | uma linha por falta de estoque e item faltante, **reconstruído** do saldo, dos movimentos, das fichas técnicas e do comprometido (RN-38, RN-39) |

### Critérios de aceite

A referência é calculada direto no Postgres de origem, na mesma data de corte, sem os atendimentos em andamento.

| # | Critério | Tolerância |
|---|---|---|
| A1 | G1 tem exatamente os atendimentos encerrados da origem | 0 linhas faltando ou duplicadas |
| A2 | Receita pedida e perdida por mês, cidade e causa batem com a referência | R$ 0,00 |
| A3 | Todo atendimento perdido tem causa e responsável; o cascata herda a causa certa | 0 sem causa |
| A4 | Perda controlável somada à do cliente é igual à perda total | R$ 0,00 |
| A5 | Todo atendimento tem a posição na janela calculada | 0 sem posição |
| A6 | G2 mostra volume, taxa, esperado e a marca "acima do acaso", igual à referência: limite de **99,9%** sobre o **ano inteiro**. Nenhum restaurante marcado é resultado válido | 0 divergências |
| A7 | Toda falta de estoque tem ao menos um item faltante, igual ao da referência | 100% |
| A8 | Dá para dizer em que status estava um atendimento num momento qualquer (RN-18) | 0 divergências numa amostra fixa |
| A9 | Rodar o pipeline de novo, sem dado novo, não muda nenhum número | 0 diferenças |

**Veredito:** *resolve* = A1 a A9; *resolve parcialmente* = A1 a A4 e A9 passam e algum de A5 a A8 falha; *não resolve* =
falha em A1 a A4 ou em A9.

### Premissa do dado sintético

Falta de estoque e atraso do restaurante têm mecanismo no simulador. Recusa, falta de resposta e desistência são
sorteadas: não há restaurante culpado por elas, e a análise deve dizer isso.

### Fora do escopo

Retenção, coortes, nota do restaurante, comentários e cardápio (a base não os sustenta); atraso da entrega e espera do
motorista; modelo de previsão. Primeira evolução: prever quais itens de estoque acabam antes da próxima reposição.

---

## 3. Kappa: torre de controle operacional por cidade

**Fechado em 2026-11-29** (grill do problema do Kappa, [ADR 021](../../docs/adr/021-problema-do-kappa-falhas-sistemicas.md)).

### Problema

"Que **falha sistêmica** está acontecendo **agora**, e o que ainda dá para salvar?" Uma falha sistêmica se repete pedido
após pedido até alguém perceber, tem uma causa comum e uma alavanca de quem opera. O Kappa a detecta em minutos, avisa a
operação e mede a **perda evitável**: os pedidos, com a mesma causa, que terminaram mal depois do alerta. Lê só do
barramento (Event Hub, Kinesis, Pub/Sub), nunca do storage batch.

A v1 tem **dois alertas**. Um motorista isolado preso no caminho não é um deles: não há posição nem trânsito (RN-35) e o
motorista fica travado no pedido depois da primeira retirada (RN-07).

### Alertas

| Alerta | Dispara quando | Encerra quando | Alavanca da operação |
|---|---|---|---|
| **Restaurante parou de responder** | 2 atendimentos seguidos rejeitados por tempo de análise (RN-28), em até 15 min, sem resposta do restaurante entre eles | o restaurante responde, ou a janela de funcionamento termina (RN-41) | tirar o restaurante do ar |
| **Cidade sem motorista** | 5 ou mais entregas esperando motorista há mais de 3 min (RN-06) | a fila (entregas esperando há mais de 3 min) fica abaixo de 3 | chamar motoristas |

Uma entrega espera motorista desde que o primeiro atendimento fica pronto, ou desde a desistência de quem a levava
(RN-07), até a nova atribuição ou o cancelamento. Os números (2, 15, 5, 3) são **parâmetros**, não regras de negócio.

### Perguntas que o cliente faz

Todo indicador usa o horário de negócio gravado no evento, nunca o horário de chegada ao barramento. Só o atendimento tem
histórico de transições entre as tabelas capturadas (RN-18); entrega, atribuição e turno usam os campos de horário da
própria linha.

| # | Pergunta | Indicador | Horário do evento vem de | RN |
|---|---|---|---|---|
| **Alertas** | | | | |
| 1 | Qual restaurante parou de responder? | alerta de restaurante | transições do atendimento | RN-18, RN-28 |
| 2 | Qual cidade está sem motorista? | alerta de cidade | transição para pronto, até a atribuição | RN-06 |
| **Painel (sintomas, sem alerta)** | | | | |
| 3 | Quantos pedidos abertos e motoristas livres há em cada cidade agora? | duas contagens lado a lado, sem razão entre elas | compra e fim do pedido; turnos e atribuições | RN-06, RN-36, RN-42 |
| 4 | Quais entregas esperam motorista, e há quanto tempo? | lista com a espera | os mesmos da pergunta 2 | RN-06 |
| 5 | Quais atendimentos estão prestes a ser rejeitados? | em análise há 4 min ou mais | transições do atendimento | RN-28 |
| 6 | Quais atendimentos estão atrasados? | passou do estimado + 50% sem ficar pronto | transições e tempo estimado | RN-12, RN-28 |
| 7 | Quais entregas vão estourar o prazo? | não finalizada, com 10 min ou menos para o prazo e nada retirado, ou prazo já vencido | prazo prometido e retirada | RN-28 |
| 8 | Onde o motorista está esperando mais? | chegou ao restaurante e ainda não retirou | chegada e retirada no atendimento | RN-17 |
| **Resultado** | | | | |
| 9 | O que se perdeu depois de cada alerta? | perda evitável, em pedidos | transições; fim da entrega contra o prazo | RN-28 |

Motorista livre é o que tem turno aberto e nenhuma entrega atribuída (RN-06). Os cortes de 4 e 10 min são parâmetros.

**Perda evitável (pergunta 9).** Medida em pedidos, sem dinheiro, enquanto o alerta está aberto:

- restaurante: atendimentos daquele restaurante rejeitados ou cancelados entre o disparo e o encerramento;
- cidade: entregas daquela cidade que esperaram motorista com o alerta aberto e passaram do prazo prometido.

### Tabelas de captura

Seis tabelas do Postgres, no conector dedicado ([ADR 012](../../docs/adr/012-captura-dedicada-ao-kappa-na-fase-1.md)):

| Tabela | Para quê |
|---|---|
| `orders` | cidade e compra do pedido (o perfil do restaurante não tem cidade) |
| `restaurant_orders` | restaurante, tempo estimado, chegada e retirada |
| `restaurant_order_status_transitions` | status do atendimento com o horário de cada mudança (RN-18) |
| `deliveries` | prazo prometido e fim da entrega |
| `driver_assignments` | atribuição, desistência e liberação |
| `shifts` | turno aberto e cidade do motorista |

Com os 3 tópicos internos do Kafka Connect e o heartbeat são **10 event hubs**, o teto do namespace Standard, sem folga.
O Oracle e `order_status_transitions` ficam fora.

**Referência de restaurante** (cópia do MongoDB): só o identificador do restaurante e as janelas de funcionamento
(horário de Brasília). Sem cardápio; o perfil não tem nome, então o painel mostra o identificador. A cópia pode ser
estática, porque as janelas se repetem todo dia.

### Latência e evento atrasado

- Alerta visível em **até 2 min**, sempre, contados do instante em que a condição se torna verdadeira.
- Do evento até aparecer no painel: **95% em até 1 min**, nenhum acima de 2 min.
- Tolerância a atraso: **30 s**.

| Situação | O que o cliente vê |
|---|---|
| Evento chega com até 30 s de atraso | entra na conta como se tivesse chegado na ordem |
| Evento chega com mais de 30 s | corrige o estado atual do painel e é contado como atrasado; alerta já disparado não é apagado, nem se cria alerta com data retroativa |
| A condição do alerta ainda vale quando o atrasado chega | o alerta dispara nesse momento, e a demora aparece na latência |
| Os eventos param de chegar | o painel mostra até que horário os dados vão |

Se o desenho mostrar que a captura normal atrasa mais de 30 s, a tolerância ou o limite de latência volta para o cliente.

### Critérios de aceite

Uma rodada ao vivo de pelo menos 1 hora no pico, com dois cenários injetados:

- **restaurante:** a partir de um horário, o restaurante X (dentro da janela) ignora tudo e recebe cerca de 1 pedido a
  cada 2 min;
- **cidade:** a partir de um horário, a cidade Y para de abrir turnos.

O que o Kappa mostra é comparado com a **referência**: as mesmas regras calculadas por consulta no Postgres de origem. A
consulta serve só para conferir e nunca alimenta o Kappa. As consultas exatas ficam na matriz de veredito, criada no
projeto do Kappa.

| # | Critério | Esperado | Tolerância |
|---|---|---|---|
| A1 | Restaurante que parou | alerta no restaurante injetado, um só enquanto durar; encerra se ele responder ou a janela fechar | obrigatório |
| A2 | Cidade sem motorista | alerta na cidade injetada; encerra com a fila abaixo de 3 | obrigatório |
| A3 | Alertas corretos | todos os alertas da rodada, inclusive os naturais, são os mesmos da referência | nenhum a mais, nenhum a menos |
| A4 | Latência dos alertas | visível depois que a condição vira verdadeira | todos em até 2 min |
| A5 | Latência do painel | do evento até aparecer, medida em todos os eventos da rodada | 95% em até 1 min, máximo 2 min |
| A6 | Painel correto | perguntas 3 a 8 conferidas em 3 instantes da rodada | zero de diferença |
| A7 | Perda por alerta | pedidos perdidos, contados depois que todos terminarem | zero de diferença |
| A8 | Evento atrasado | com a captura pausada, o painel mostra até que horário os dados vão, os atrasados são contados e nenhum alerta é apagado | obrigatório |
| A9 | Só o barramento | a única leitura de fora é a referência de restaurantes | obrigatório |
| A10 | Reprocessamento | mudar um parâmetro (fila de 5 para 3), reler o barramento (dentro dos 7 dias) e obter os alertas da referência com a regra nova; reler de novo dá o mesmo resultado | zero de diferença |

O trecho com a captura pausada (A8) fica fora de A3 a A6.

### Fora do escopo

| Fica fora da v1 | Motivo |
|---|---|
| Qualquer ação de volta (tirar restaurante, reatribuir, chamar motorista, mudar preço) | o Kappa **produz o sinal**; quem age é a operação |
| Aviso fora do painel (e-mail, Teams, SMS) | o critério é o alerta visível; notificar é evolução |
| Posição do motorista, distância e trânsito | não há o dado (RN-35) |
| Multiplicador de demanda | evolução ligada ao alerta de cidade (RN-43) |
| Perda em reais | a perda é medida em pedidos; dinheiro é do Warehouse |
| Terceira falha (restaurante com atraso de preparo em série) | evolução; o atraso aparece no painel como sintoma |
| Previsão ou modelo estatístico | os alertas são regras fixas com parâmetros |
| Análise histórica | é do Warehouse e do Lakehouse; o Kappa olha só o que o barramento retém |

---

## Lacunas nas regras que estes objetivos expõem

Os itens 2 e 3 foram **resolvidos em 2026-11-28**. Os demais são propostas, **ainda não formalizadas** como RN. A modelagem (L1a, L2) está com outro agente; formalizar segue
`/grill-with-docs` e, se afetar o modelo, ADR.

| # | Lacuna | Afeta | Proposta |
|---|---|---|---|
| 1 | Comissão é percentual fixo (RN-29): o histórico do restaurante não muda nada no dinheiro | Warehouse | Comissão por **plano do restaurante**, que muda no tempo; o repasse usa o plano vigente na compra (modelo real de planos com percentuais diferentes). |
| 2 | O valor da taxa de entrega não tinha regra (RN-19 só diz que existe) | Warehouse, Kappa | **Resolvido (RN-43):** taxa base mais valor por km, congelada na compra, igual em todas as cidades. Taxa por cidade e multiplicador de demanda ficam como evolução; o multiplicador está fora do Kappa v1. Sem mudança no modelo nem nos dados. |
| 3 | "Disponível" era só turno aberto (RN-06): motorista em entrega contaria como oferta | Kappa | **Resolvido (texto da RN-06):** turno aberto **e** nenhuma entrega atribuída (RN-42). O simulador já agia assim; sem mudança no modelo, nos dados ou no Warehouse. |
| 4 | Recompra sem relação com a experiência | Lakehouse | **Encerrado em 2026-12-01 (ADR 022):** o problema do Lakehouse mudou para pedidos perdidos; o gerador não muda. |
| 5 | Cupom e promoção | Lakehouse | Sem efeito depois da ADR 022. |

---

## Como o agente-cliente usa este documento

- Fala como **dono do negócio**: pergunta em linguagem de negócio (as listas "Perguntas que o cliente faz"), não em termos
  de tecnologia.
- Aprova ou recusa uma entrega pelos **critérios de aceite** da arquitetura correspondente, pedindo a evidência (consulta,
  número, teste).
- Cobra que cada arquitetura responda **só a sua pergunta**; se uma entrega invadir o problema de outra, aponta.
- Não decide regra de negócio sozinho: uma lacuna nova vira proposta para o usuário, não regra.
- Todo dado é sintético; mesmo assim não pede nem exibe registros crus de clientes e motoristas (só contagens e agregados).
