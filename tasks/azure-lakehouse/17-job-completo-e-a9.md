# Job completo, A9, C1 e grants

**Status:** in progress (ac1, ac2, ac7 ok; ac3-ac6 pendentes de execução no DEV)  
**Blocked by:** tasks/azure-lakehouse/14-gold-g1-e-conferencias.md, tasks/azure-lakehouse/15-gold-g3-rupturas.md, tasks/azure-lakehouse/16-gold-g2-marca-exata.md

## What to build

Fechar o Job `lakehouse_run` com as duas tarefas (pipeline e conferências), concorrência 1, *timeout* e agendamento desligado, e rodá-lo **duas vezes sem dado novo** (a segunda com *refresh* completo) para o A9. Incluir a conferência C1 do contrato (estrutura e semântica), os casos de mesa e os *grants* do Unity Catalog (Bronze fechada aos consumidores). Escrever o procedimento de recuperação.

## Acceptance criteria

- [x] `ac1` A definição do Job tem as duas tarefas, concorrência 1, *timeout* e agendamento desligado. — tested by: azure/lakehouse/tests/test_job_definition.py::test_job_has_two_tasks_timeout_and_schedule_off
- [x] `ac2` O hash canônico (linhas ordenadas, nulos e timestamps normalizados, sem colunas voláteis) dá o mesmo valor com ordem de linhas diferente. — tested by: azure/lakehouse/tests/test_canonical_hash.py::test_hash_independent_of_row_order_and_volatile_columns
- [ ] `ac3` A9: hash por tabela Gold igual nas duas execuções, a segunda com *refresh* completo. — tested by: conferência do Job (`ctl.conferencias`: A9) + waiver humano (`waiver: { human: true, reason: "execução no Databricks Free Edition; sem teste local" }`)
- [ ] `ac4` C1: estrutura (nome, tipo, escala, nulabilidade, chave) e semântica (qualidade, classificação, descrição) da Silver real iguais ao contrato. — tested by: conferência do Job (`ctl.conferencias`: C1) + waiver humano (`waiver: { human: true, reason: "execução no Databricks Free Edition; sem teste local" }`)
- [ ] `ac5` Casos de mesa: zero diferenças em todas as categorias. — tested by: conferência do Job (`ctl.conferencias`: casos de mesa) + waiver humano (`waiver: { human: true, reason: "execução no Databricks Free Edition; sem teste local" }`)
- [ ] `ac6` Grants: Bronze só do pipeline e do operador; consumidor lê Silver e Gold e **falha na Bronze**. Sem segundo principal no Free Edition, `SHOW GRANTS` e a limitação ficam registrados. — tested by: conferência do Job (`ctl.conferencias`: grants) + waiver humano (`waiver: { human: true, reason: "execução no Databricks Free Edition; sem teste local" }`)
- [x] `ac7` O procedimento de recuperação cobre os seis cenários do PRD (tabela isolada, JSONL malformado, MinIO indisponível, mudança de schema, reexecução após mudar o código, falha das conferências). — tested by: azure/lakehouse/tests/test_recovery_doc.py::test_recovery_covers_six_scenarios

## Notes

Quem dispara as duas execuções é o usuário. Atenção à cota diária do Free Edition: planejar em fatias e registrar o consumo.
