# Gold G2 e conferência A6

**Status:** in progress (ac1-ac5 ok; ac6 pendente de execução no DEV)  
**Blocked by:** tasks/azure-lakehouse/14-gold-g1-e-conferencias.md

## What to build

Entregar a **G2**: restaurante por mês, com volume, taxa de perda e valor perdido por causa, mais as colunas anuais da marca "acima do acaso" (`esperado_ano`, `p_valor_ano`, `acima_do_acaso_ano`) por **teste binomial exato com Bonferroni** sobre **causas do restaurante**. A marca é calculada em Python na Gold e conferida por um script independente (`scipy`) na referência. Responde P4. Conferência A6.

## Acceptance criteria

- [x] `ac1` A função da Gold dá o mesmo p-valor exato que o `scipy` em uma grade de casos, incluindo n=10, p=0,05 e 3 perdas (≈ 0,0116, **não** marcado com alfa de 0,001/N). — tested by: azure/lakehouse/tests/test_binomial_test.py::test_exact_pvalue_matches_scipy_grid
- [x] `ac2` O alfa por restaurante é 0,001 dividido pelo número de restaurantes com atendimento no ano. — tested by: azure/lakehouse/tests/test_binomial_test.py::test_bonferroni_alpha
- [x] `ac3` A implementação da referência é um módulo **separado** do da Gold (não compartilham código) e coincide com ela na grade de casos. — tested by: azure/lakehouse/tests/test_binomial_test.py::test_reference_is_independent_implementation
- [x] `ac4` `p` e a contagem do teste usam só causas do restaurante; a perda da plataforma e a do cliente ficam fora do teste. — tested by: azure/lakehouse/tests/test_gold_g2.py::test_base_only_restaurant_causes
- [x] `ac5` As colunas anuais têm sufixo `_ano`; mês sem atendimento não gera linha; o `p_valor_ano` é comparado com escala e tolerância explícitas. — tested by: azure/lakehouse/tests/test_gold_g2.py::test_annual_columns_and_no_empty_months
- [ ] `ac6` A6: marca e `p_valor_ano` iguais aos da referência, 0 divergências; "nenhum restaurante marcado" é registrado como resultado válido. — tested by: conferência do Job (`ctl.conferencias`: A6) + waiver humano (`waiver: { human: true, reason: "execução no Databricks Free Edition; sem teste local" }`)

## Notes

`p` é estimada na própria população (limitação registrada). Atendimentos independentes e comparáveis são suposição do teste. A marca é indicador, não prova de culpa.
