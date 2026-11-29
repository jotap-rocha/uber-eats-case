# 021 — Problema do Kappa: falhas sistêmicas, seis tabelas e reprocessamento

**Status:** Aceita  
**Data:** 2026-11-29  
**Autores:** time  
**Completa:** a decisão 2 da [ADR 012](012-captura-dedicada-ao-kappa-na-fase-1.md) (quais tabelas entram no conector)

---

## Contexto

A [ADR 012](012-captura-dedicada-ao-kappa-na-fase-1.md) deu ao Kappa um conector próprio, só com as tabelas do problema de
negócio, dentro dos 10 event hubs e 7 dias de retenção do Event Hubs Standard. O problema estava descrito como uma torre de
controle genérica, com seis perguntas, sem limite de latência numérico e sem a lista de tabelas.

Fatos que pesaram no grill de 2026-11-28 e 2026-11-29:

1. Salvar um pedido isolado tem pouca alavanca no modelo: não há posição nem trânsito (RN-35) e o motorista fica travado
   depois da primeira retirada (RN-07).
2. Medição agregada no histórico local: cerca de 1% dos atendimentos é rejeitado por tempo de análise (perto de 12 por dia),
   e 3,76% das entregas com atendimento pronto esperam motorista por mais de 3 minutos.
3. O perfil de restaurante no MongoDB não tem cidade nem nome.

O texto vigente do problema, dos alertas e dos critérios está na seção 3 de
[`OBJETIVOS_DE_NEGOCIO_POR_ARQUITETURA.md`](../../shared/docs/OBJETIVOS_DE_NEGOCIO_POR_ARQUITETURA.md); esta ADR registra o
porquê.

## Decisão

1. O Kappa detecta **falhas sistêmicas** e mede a **perda evitável em pedidos**. Só produz o sinal.
2. A v1 tem **dois alertas**: restaurante que parou de responder e cidade sem motorista. Os demais indicadores são painel.
3. O conector captura **seis tabelas** do Postgres: `orders`, `restaurant_orders`, `restaurant_order_status_transitions`,
   `deliveries`, `driver_assignments` e `shifts`. Da cópia do MongoDB vêm só o identificador e as janelas.
4. Latência: alerta em até 2 min; painel com 95% em até 1 min; tolerância a evento atrasado de 30 s.
5. **Reprocessamento** pela releitura do barramento é critério de aceite (A10).

## Alternativas consideradas

| Alternativa | Por que não |
|---|---|
| Torre de controle genérica, só indicadores | não diz qual ação o cliente toma nem o que ela salva |
| Alerta por pedido individual em risco | pouca alavanca no modelo atual |
| Avisar antes da primeira rejeição | uma resposta normal pode levar até 4,5 min |
| Alertar com uma única rejeição | cerca de 12 a 14 alarmes falsos por dia |
| Razão entre pedidos abertos e motoristas livres | a fila de entregas esperando é um sinal mais direto |
| `order_status_transitions` no lugar de `orders` | sem `orders` não há cidade |
| Capturar o Oracle | nenhum alerta ou pergunta usa cadastro de pessoas |
| Sem referência de restaurante, encerrando o alerta por tempo | confunde "voltou ao normal" com "parou de receber pedidos" |
| Perda em reais | os estornos não representam a perda; dinheiro é do Warehouse |
| Sem reprocessamento | perde a vantagem própria do Kappa: corrigir uma regra sem um segundo pipeline em lote |

## Consequências

### Positivas

- Cada alerta tem uma ação e um número que mostra o que ela evitaria.
- O veredito é reproduzível: o resultado do Kappa é comparado com uma referência calculada na origem.
- Nenhuma mudança no modelo nem nos dados históricos; a taxa de entrega só foi formalizada (RN-43) e a RN-06 teve o texto
  ajustado.

### Negativas / Tradeoffs

- **Zero folga no Event Hubs:** uma sétima tabela exige tirar outra, mover tópicos internos do Connect para fora do
  namespace ou mudar de tier.
- Os cenários injetados exigem mudar o simulador.
- O painel identifica o restaurante por número.

### Pendências para o `regeracao-f5` (não executadas)

- O simulador precisa de **dois cenários de falha dirigidos**, com alvo e horário de início: (a) um restaurante ignora tudo
  e recebe cerca de 1 pedido a cada 2 minutos; (b) uma cidade para de abrir turnos. Hoje os parâmetros são só
  probabilidades globais. Muda o simulador; não muda o modelo nem o histórico.

### Pendências para o Lakehouse

- Decidir se e como o perfil de restaurante do MongoDB chega ao storage (a
  [ADR 014](014-ingestao-batch-pelo-airbyte-e-debezium-so-no-kappa.md) deixa a decisão a cada projeto). Se o Lakehouse o
  ingerir, o Kappa pode reaproveitar a cópia.

### Para o desenho do Kappa

- Origem da cópia de referência no storage.
- Estado inicial no reprocessamento: turnos e pedidos abertos antes do começo da releitura precisam estar dentro dos 7 dias
  (snapshot e retenção).
- Tempo do evento: espera de 30 s por atrasados, fonte parada e deduplicação (entrega *at-least-once*).
- Confirmar que a captura normal cabe nos 30 s de tolerância.
- Como pausar a captura (A8) e como medir a latência (A4 e A5).
- Criar a matriz de veredito (`azure/docs/MATRIZ_VEREDITO_OPERACAO.md`).

## Revisão

Esta ADR deve ser revisada se:

- o desenho não atender a latência ou a tolerância;
- um terceiro alerta (candidato: atraso de preparo em série) pedir tabela nova;
- a releitura com resultado determinístico se mostrar inviável dentro da retenção.

## Impacto em SI/LGPD

Todo dado é sintético. O Oracle (cadastro de pessoas) fica fora da captura. `deliveries` traz endereço e coordenadas de
entrega, que nenhum alerta ou pergunta usa: o desenho do conector deve avaliar a exclusão dessas colunas.
