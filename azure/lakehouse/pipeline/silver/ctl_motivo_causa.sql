-- Controle: ctl.motivo_causa (Task 12 ac1).
-- Tabela fixa de referência (fonte única de causa, responsável e controlável).
-- Nenhum CASE espalhado no pipeline pode definir causa fora desta tabela.

CREATE OR REFRESH MATERIALIZED VIEW ctl.motivo_causa (
  CONSTRAINT ctl_motivo_causa_pk_not_null EXPECT (motivo IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT ctl_motivo_causa_fields_not_null EXPECT (
    causa IS NOT NULL AND responsavel IS NOT NULL AND controlavel IS NOT NULL
  ) ON VIOLATION FAIL UPDATE
)
COMMENT "Tabela fixa de referência: mapeamento motivo -> causa -> responsável -> controlável (seção 2)"
AS
SELECT
  motivo,
  causa,
  responsavel,
  controlavel
FROM VALUES
  ('out_of_stock',        'falta_de_estoque',                  'restaurante', true),
  ('restaurant_late',     'atraso_do_restaurante',             'restaurante', true),
  ('restaurant_declined', 'recusa_ou_problema_do_restaurante', 'restaurante', true),
  ('restaurant_issue',    'recusa_ou_problema_do_restaurante', 'restaurante', true),
  ('analysis_timeout',    'restaurante_nao_respondeu',         'restaurante', true),
  ('driver_unable',       'falha_na_entrega',                  'plataforma',  true),
  ('customer_request',    'desistencia',                       'cliente',     false),
  ('customer_absent',     'cliente_ausente',                   'cliente',     false)
AS t(motivo, causa, responsavel, controlavel);
