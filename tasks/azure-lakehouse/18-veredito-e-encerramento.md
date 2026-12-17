# Veredito e encerramento

**Status:** done (2026-12-11)  
**Blocked by:** tasks/azure-lakehouse/17-job-completo-e-a9.md

## What to build

Invocar o `cliente-retencao` sobre a matriz e as evidências para o veredito (resolve, resolve parcialmente, não resolve), gravá-lo, varrer as evidências e encerrar a sessão com o que ficou ligado ou exposto listado e perguntado. O PR só é aberto na entrega final, por decisão do usuário.

## Acceptance criteria

- [x] `ac1` O arquivo do veredito tem uma linha para cada critério A1 a A9 e o resultado pelas regras da D11. — tested by: azure/lakehouse/tests/test_verdict.py::test_verdict_file_has_all_criteria
- [x] `ac2` As evidências do projeto não contêm `customer_id` nem registro cru de pessoa. — tested by: azure/lakehouse/tests/test_verdict.py::test_evidence_has_no_personal_data
- [x] `ac3` O `cliente-retencao` foi invocado e o veredito é reproduzível por outro avaliador (matriz e evidências citadas). — tested by: no test — avaliação pelo agente-cliente + waiver humano (`waiver: { human: true, reason: "execução no Databricks Free Edition; sem teste local" }`)
- [x] `ac4` O acesso do Databricks ao MinIO foi fechado e a lista do que ficou ligado ou exposto foi registrada e perguntada ao usuário. — tested by: no test — checagem humana de fim de sessão + waiver humano (`waiver: { human: true, reason: "execução no Databricks Free Edition; sem teste local" }`)
- [x] `ac5` `STATUS.md`, `CONTEXT.md` e as ADRs descrevem o código que existe agora (`/sync-context`). — tested by: no test — sincronização de contexto + waiver humano (`waiver: { human: true, reason: "execução no Databricks Free Edition; sem teste local" }`)
- [x] `ac6` O lembrete de voltar à janela do `regeracao-f5` foi dado ao usuário. — tested by: no test — aviso ao usuário + waiver humano (`waiver: { human: true, reason: "execução no Databricks Free Edition; sem teste local" }`)

## Notes

Não abrir PR: o usuário decide na entrega final. Registrar os deltas de custo, cota e tempo para a retrospectiva.
