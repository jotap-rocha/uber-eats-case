-- Gold G1: gold.gold_atendimentos_perdidos (Task 14).
-- Grão: uma linha por atendimento encerrado até `${cutoff_ts}` (concretizado ou perdido).
-- Responde P1 (quanto de receita se perde), P2 (por causa/responsável) e P3 (quando/posição na janela).
-- Dinheiro = soma dos itens (`valor_itens`, DECIMAL(12,2)), sem taxa de entrega nem gorjeta.
-- Nenhum `current_timestamp()` em valor de negócio.

CREATE OR REFRESH MATERIALIZED VIEW gold.gold_atendimentos_perdidos (
  restaurant_order_id BIGINT COMMENT 'Identificador único do atendimento por restaurante (grão da G1)',
  order_id BIGINT COMMENT 'Identificador do pedido pai que agrupa até dois atendimentos (RN-03)',
  restaurant_id BIGINT COMMENT 'Identificador do restaurante responsável pelo atendimento',
  city_id INT COMMENT 'Código IBGE da cidade do pedido',
  status STRING COMMENT 'Status final do atendimento na tabela restaurant_orders',
  delivery_status STRING COMMENT 'Status final da entrega associada ao pedido (nulo se não houve entrega)',
  is_lost BOOLEAN COMMENT 'Indica se o atendimento resultou em receita perdida (rejeitado, cancelado ou entregue falhado após retirada)',
  is_cascata BOOLEAN COMMENT 'Indica se a perda ocorreu por efeito cascata RN-34 (other_restaurant_dropped)',
  is_entrega_falhada BOOLEAN COMMENT 'Indica se o atendimento foi retirado pelo entregador mas a entrega falhou (undelivered)',
  raw_reason STRING COMMENT 'Motivo bruto da perda na tabela de origem (end_reason ou failure_reason)',
  effective_reason STRING COMMENT 'Motivo efetivo após resolução da herança de cascata RN-34',
  causa STRING COMMENT 'Causa analítica padronizada via ctl.motivo_causa (nula para concretizados)',
  responsavel STRING COMMENT 'Responsável pela causa (restaurante, plataforma ou cliente) via ctl.motivo_causa',
  controlavel BOOLEAN COMMENT 'Indica se a perda é controlável pela operação (restaurante ou plataforma)',
  terminal_at TIMESTAMP_NTZ COMMENT 'Instante terminal de negócio do atendimento em hora local de Brasília',
  ano_mes STRING COMMENT 'Mês de competência do atendimento no formato YYYY-MM a partir de terminal_at',
  valor_itens DECIMAL(12, 2) COMMENT 'Soma monetária dos itens do atendimento em reais (sem taxa de entrega nem gorjeta)',
  qtd_itens BIGINT COMMENT 'Quantidade total de unidades de itens solicitadas no atendimento (tamanho do pedido)',
  posicao_janela STRING COMMENT 'Posição do instante terminal na janela diária do restaurante (dentro, fora ou sem_janela)',
  minutos_ate_fim_janela INT COMMENT 'Minutos restantes até o fim exclusivo da janela quando posicao_janela = dentro',
  minutos_ate_proxima_janela INT COMMENT 'Minutos até o início da próxima janela quando posicao_janela = fora'
)
COMMENT "Gold G1: atendimentos encerrados até o corte com valor monetário, causa, responsável, horário terminal, posição na janela e tamanho"
TBLPROPERTIES ('delta.feature.timestampNtz' = 'supported')
AS
-- 1. AGREGAÇÃO DE ITENS POR ATENDIMENTO (valor e tamanho)
WITH items_agg AS (
  SELECT
    restaurant_order_id,
    CAST(SUM(total_amount) AS DECIMAL(12, 2)) AS valor_itens,
    CAST(SUM(quantity) AS BIGINT) AS qtd_itens
  FROM silver.silver_order_items
  GROUP BY restaurant_order_id
)

-- 2. PROJEÇÃO FINAL DA G1 (somente encerrados com terminal_at <= cutoff_ts)
SELECT
  c.restaurant_order_id,
  c.order_id,
  c.restaurant_id,
  c.city_id,
  c.status,
  c.delivery_status,
  c.is_lost,
  c.is_cascata,
  c.is_entrega_falhada,
  c.raw_reason,
  c.effective_reason,
  c.causa,
  c.responsavel,
  c.controlavel,
  c.terminal_at,
  DATE_FORMAT(c.terminal_at, 'yyyy-MM') AS ano_mes,
  CASE WHEN i.valor_itens IS NOT NULL THEN i.valor_itens ELSE CAST(0.00 AS DECIMAL(12, 2)) END AS valor_itens,
  CASE WHEN i.qtd_itens IS NOT NULL THEN i.qtd_itens ELSE CAST(0 AS BIGINT) END AS qtd_itens,
  CASE WHEN j.posicao_janela IS NOT NULL THEN j.posicao_janela ELSE 'sem_janela' END AS posicao_janela,
  j.minutos_ate_fim_janela,
  j.minutos_ate_proxima_janela
FROM silver.silver_atendimentos_causa AS c
LEFT JOIN items_agg AS i
  ON i.restaurant_order_id = c.restaurant_order_id
LEFT JOIN silver.silver_atendimentos_janela AS j
  ON j.restaurant_order_id = c.restaurant_order_id
WHERE c.terminal_at IS NOT NULL
  AND c.terminal_at <= CAST('${cutoff_ts}' AS TIMESTAMP_NTZ);
