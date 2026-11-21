# Confirmar DELETE no simulador

**Status:** done (2026-11-21)  
**Blocked by:** none

## What to build

Descobrir, lendo o código do simulador, se há `DELETE` em `CITIES`, `CUSTOMERS` ou `DRIVERS`, e registrar a decisão: entra ou não o *full refresh* periódico dessas três tabelas pequenas (US 33).

## Acceptance criteria

- [x] `ac1` Os `DELETE` do simulador por tabela estão enumerados e a lista bate com o registro da decisão. — tested by: azure/tests/test_simulator_deletes.py::test_deletes_match_recorded_decision
- [x] `ac2` A decisão sobre o *full refresh* periódico está escrita, com o motivo, no documento da prova do Airbyte. — tested by: azure/tests/test_simulator_deletes.py::test_recorded_decision_covers_the_three_small_tables

## Notes

Somente leitura de código. Não rodar o simulador. Pendência herdada do grill/PRD.

### Fechamento (2026-11-21)

- **Resultado:** nenhum `DELETE`, `TRUNCATE`, `DROP` nem `.delete(` no simulador, no gerador, nos checks nem na referência. Decisão: **não entra** *full refresh* periódico das três tabelas (registrada em `azure/docs/PROVA_LOCAL_AIRBYTE.md`, com o bloco JSON que o teste confere).
- **Revisor:** aprovado com ressalvas (sem bloqueante). Tratadas: scanner cobre `DELETE` sem `FROM`, SQL dinâmico (`<dinamico:...>`), literais concatenados, `DROP TABLE` e `.delete(`; escopo ampliado e provado não vazio; texto da decisão corrigido (a justificativa "status em vez de exclusão" saiu, por não ter base nas regras de negócio).
- **Limite:** a decisão vale para o que o simulador e o gerador fazem; exclusão manual por um DBA na origem não é detectada.
- **Para o usuário:** o ac2 (a decisão em si) agora tem teste, então não pede waiver. Se discordar da decisão "não entra full refresh", é só alterar o bloco JSON da doc.
