# Prova vertical no DEV (gate 2)

**Status:** in progress (ac1-ac2 ok em 2026-12-06; ac3-ac5 aguardam disparo do Job no DEV; PRD fora de escopo por decisão do usuário)  
**Blocked by:** tasks/azure-lakehouse/03-prova-do-minio-e-airbyte.md, tasks/azure-lakehouse/08-contrato-odcs-da-silver.md

## What to build

Criar o bundle do Databricks do Lakehouse e provar **uma fatia de ponta a ponta no `DEV`**: landing → Bronze → Silver com CDC → Gold mínima → Job → conferência. Os dados são **fixtures sintéticas** num prefixo de prova do bucket, no formato real que a task 03 registrou, com um insert, um update, um duplicado, um delete, um decimal, um timestamp e uma chave composta. **Ponto de parada:** se falhar, o trabalho para e reavalia antes de construir o resto.

## Acceptance criteria

- [x] `ac1` `bundle validate` no alvo `dsv` fica verde; o alvo `prd` só valida, e o catálogo e os schemas têm prefixo próprio (conferido por leitura no `DEV` antes de criar). — tested by: azure/lakehouse/tests/test_bundle.py::test_bundle_validate_dsv (marcador `databricks`)
- [x] `ac2` O gerador das fixtures cria os sete casos no formato real do JSONL (sem tocar o banco local). — tested by: azure/lakehouse/tests/test_prova_fixtures.py::test_fixture_generator_covers_seven_cases
- [ ] `ac3` No `DEV`: o update prevalece, o duplicado não duplica, o `d` em tabela de histórico derruba a execução e em cadastro vai para `ctl.deletes_ignorados`, o decimal chega exato e a chave composta é única. — tested by: conferência do Job (`ctl.conferencias`: prova vertical) + waiver humano (`waiver: { human: true, reason: "execução no Databricks Free Edition; sem teste local" }`)
- [ ] `ac4` A Gold mínima e ao menos uma conferência são gravadas em `ctl.conferencias` pelo Job de duas tarefas. — tested by: conferência do Job (`ctl.conferencias`: prova vertical, tarefa 2) + waiver humano (`waiver: { human: true, reason: "execução no Databricks Free Edition; sem teste local" }`)
- [ ] `ac5` O consumo da cota do Free Edition é registrado; a decisão de seguir ou parar fica escrita nas notas e no STATUS. — tested by: no test — decisão humana + waiver humano (`waiver: { human: true, reason: "execução no Databricks Free Edition; sem teste local" }`)

## Notes

**Gate 2.** O usuário dispara o Job. Bronze escrita em `read_files` com schema explícito; sem inferência. Escopo mínimo: não construir as 11 tabelas aqui. Cota do Free Edition: um pipeline ativo por tipo, 5 tarefas de Job simultâneas, SQL warehouse 2X-Small.
