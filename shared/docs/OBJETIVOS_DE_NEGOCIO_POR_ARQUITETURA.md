# Objetivos de negócio por arquitetura

**Status:** aceito pelo usuário em 2026-11-02; seção 3 refeita em 2026-11-29. Fonte para o agente que assume o papel de **cliente** (dono do negócio) e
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
| **Lakehouse** | Retenção do cliente e qualidade percebida | Meses de histórico | Produto / CRM | **Entende o porquê** |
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

## 2. Lakehouse: retenção do cliente e qualidade percebida

### Problema

"Por que o cliente para de pedir?" Entender quais experiências ruins (atraso, cancelamento parcial, incidente, restaurante
mal avaliado) antecedem o abandono, e quais restaurantes são a causa. Exige cruzar todos os domínios num histórico longo e
granular, inclusive dado semiestruturado (cardápio no MongoDB) e texto livre (comentário da avaliação).

### Perguntas que o cliente faz

1. De cada 100 clientes que fizeram o primeiro pedido em um mês, quantos voltaram em 30, 60 e 90 dias?
2. Quem teve atraso, incidente procedente ou cancelamento parcial volta menos do que quem não teve? Quanto menos?
3. Quais restaurantes têm a pior qualidade percebida, e isso aparece na nota, no cancelamento ou no atraso?
4. O que os comentários das avaliações ruins dizem? (temas: atraso, frio, item errado, embalagem...)
5. Quais clientes estão em risco de abandono hoje?
6. Seção ou destaque do cardápio tem relação com a nota do restaurante?

### Indicadores

| Indicador | Definição | RN |
|---|---|---|
| Recompra por coorte | % de clientes da coorte com novo pedido em 30/60/90 dias | RN-02 |
| Churn | cliente sem pedido há N dias (N é parâmetro) | — |
| Score de qualidade do restaurante | taxa de cancelamento, rejeição e atraso + média e **quantidade** de notas; avaliação ausente nunca conta como zero | RN-26 |
| Experiência ruim por pedido | atraso sobre o prazo prometido, cancelamento parcial, incidente procedente, não entregue | RN-10, RN-14, RN-28, RN-30 |
| Tema do comentário | classificação do texto livre da avaliação | RN-26 |
| Espera do motorista por restaurante | chegada → retirada, atribuída ao restaurante | RN-17 |

### Critérios de aceite

- As coortes fecham: todo cliente com pedido pertence a exatamente uma coorte (mês do primeiro pedido).
- A comparação "com experiência ruim × sem experiência ruim" mostra diferença de recompra (ver premissa do gerador abaixo).
- O score de qualidade mostra média **e** quantidade de avaliações, e não penaliza restaurante sem avaliação.
- É possível responder "como estava o pedido X no momento Y" (histórico de transições, RN-18).

### Etapa opcional

Modelo de risco de churn (tabela de features por cliente + modelo). É extensão, não critério de aceite: na AWS e na GCP não
há Databricks, e o custo de reproduzir lá é maior.

### Premissa do dado sintético

Se o gerador sorteia pedidos ao acaso, a análise de churn não encontra causa nenhuma. O gerador precisa de um **parâmetro**
que reduza a chance de o cliente voltar depois de atraso, incidente ou cancelamento parcial. Isso não é regra de negócio, é
premissa explícita do dado: o cliente deve saber que o efeito foi plantado e medir se o pipeline o recupera.

### Fora do escopo

Cupom e promoção (alavanca clássica de retenção): mexeriam na composição do valor (RN-19), na distribuição (RN-29) e no
rateio de estorno (RN-33). Fica como evolução.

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
| Análise histórica e retenção de cliente | são do Warehouse e do Lakehouse; o Kappa olha só o que o barramento retém |

---

## Lacunas nas regras que estes objetivos expõem

Os itens 2 e 3 foram **resolvidos em 2026-11-28**. Os demais são propostas, **ainda não formalizadas** como RN. A modelagem (L1a, L2) está com outro agente; formalizar segue
`/grill-with-docs` e, se afetar o modelo, ADR.

| # | Lacuna | Afeta | Proposta |
|---|---|---|---|
| 1 | Comissão é percentual fixo (RN-29): o histórico do restaurante não muda nada no dinheiro | Warehouse | Comissão por **plano do restaurante**, que muda no tempo; o repasse usa o plano vigente na compra (modelo real de planos com percentuais diferentes). |
| 2 | O valor da taxa de entrega não tinha regra (RN-19 só diz que existe) | Warehouse, Kappa | **Resolvido (RN-43):** taxa base mais valor por km, congelada na compra, igual em todas as cidades. Taxa por cidade e multiplicador de demanda ficam como evolução; o multiplicador está fora do Kappa v1. Sem mudança no modelo nem nos dados. |
| 3 | "Disponível" era só turno aberto (RN-06): motorista em entrega contaria como oferta | Kappa | **Resolvido (texto da RN-06):** turno aberto **e** nenhuma entrega atribuída (RN-42). O simulador já agia assim; sem mudança no modelo, nos dados ou no Warehouse. |
| 4 | Recompra sem relação com a experiência | Lakehouse | Parâmetro do gerador (ver premissa do dado sintético na seção 2). |
| 5 | Cupom e promoção | Lakehouse | Fora da v1. |

---

## Como o agente-cliente usa este documento

- Fala como **dono do negócio**: pergunta em linguagem de negócio (as listas "Perguntas que o cliente faz"), não em termos
  de tecnologia.
- Aprova ou recusa uma entrega pelos **critérios de aceite** da arquitetura correspondente, pedindo a evidência (consulta,
  número, teste).
- Cobra que cada arquitetura responda **só a sua pergunta**; se uma entrega invadir o problema de outra, aponta.
- Não decide regra de negócio sozinho: uma lacuna nova vira proposta para o usuário, não regra.
- Todo dado é sintético; mesmo assim não pede nem exibe registros crus de clientes e motoristas (só contagens e agregados).
