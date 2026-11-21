# Medição de volume do histórico

**Status:** done (2026-11-21)  
**Blocked by:** tasks/azure-warehouse/01-infra-de-teste.md

## What to build

Relatório somente leitura com contagem e tamanho estimado por tabela (28 no Postgres, 3 no Oracle), tamanho esperado do JSONL e estimativa das horas de DW100c da carga inicial. O histórico de 1 ano já foi gerado (`regeracao-f5`, tasks 1 a 16).

## Acceptance criteria

- [x] `ac1` O relatório cobre todas as tabelas do domínio e traz a estimativa de horas de DW100c e o custo contra o teto de US$ 20. — tested by: azure/tests/test_volume_report.py::test_report_has_all_tables e ::test_report_has_the_hours_estimate_and_the_budget_comparison
- [x] `ac2` As consultas são só de leitura, feitas com o simulador desligado; o relatório só tem contagens e agregados, sem registro cru. — tested by: azure/tests/test_volume_report.py::test_collect_only_issues_read_queries, ::test_collect_refuses_when_the_simulator_is_running e ::test_report_never_contains_raw_records
- [x] `ac3` Se a estimativa estourar o orçamento, o relatório sinaliza e propõe amostra ou recorte. — tested by: azure/tests/test_volume_report.py::test_render_proposes_a_cut_or_sample_when_the_estimate_blows_the_budget e ::test_hours_estimate_flags_a_budget_overflow

## Notes

Não tocar nas tabelas de operação do Postgres com o simulador ligado. Bancos locais são tratados como produção.

### Fechamento (2026-11-21)

- **Resultado (dados reais, só leitura, simulador desligado):** 28 tabelas no Postgres (schema `ubereats`) e 3 no Oracle; **~6,4 GB** de JSONL estimado na carga inicial; **1,07 a 2,79 h** de DW100c (**US$ 1,29 a 3,35**), dentro do teto de US$ 20. O ponto de equilíbrio é ~0,4 GB/h: o teto só estoura se a taxa real de carga ficar abaixo disso. Relatório em `azure/docs/MEDICAO_DE_VOLUME.md` (regerar: `PYTHONPATH=azure/src python -m warehouse_tools.volume_report --write azure/docs/MEDICAO_DE_VOLUME.md`).
- **Premissas (não medidas):** taxas de carga (20 e 5 GB/h), horas fixas por carga (0,25 e 0,5 h) e envelope do Airbyte (250 bytes por registro). O teste do Synapse (D19, task 18) mede a taxa real e a prova do Airbyte (task 09) mede o envelope; recalcular o relatório depois.
- **Revisor:** 1ª rodada bloqueada (o AC3 pedia proposta de amostra ou recorte e o relatório só imprimia "sim/NÃO"; o mapeamento critério->teste citava nomes inexistentes); 2ª rodada aprovada com ressalvas. Tratadas: a coleta **falha** (em vez de assumir zero) se faltar tabela, aparecer tabela nova no schema, houver erro do banco ou linha fora do formato `nome|numero` (a mensagem nunca repete o conteúdo); recusa com gerador em container ou Docker ilegível; ponto de equilíbrio sempre no relatório e "sim, sob as premissas"; rótulo do tamanho (Oracle não inclui índices); `statement_timeout` de 10 min no Postgres; senha do Oracle pelo stdin do `sqlplus` com `printf` (nunca no argv); tabela vazia aceita; SQL de tamanhos do Oracle filtrado.
- **Diferença de centavos entre coletas (US$ 3,34 vs 3,35):** os números exatos (`COUNT(*)`) são idênticos; muda só a média de JSON da amostra (`LIMIT` sem `ORDER BY` lê as primeiras linhas físicas, que se rearranjam entre execuções). Viés conhecido e documentado.
- **Limite:** a amostra de tamanho tende ao início do histórico; o tamanho na `stg` (NVARCHAR, 2 bytes por caractere) pode diferir do JSONL e deve ser conferido no teste do Synapse.
