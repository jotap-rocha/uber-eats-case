# Acompanhar esteira github-cd (stub)

**Status:** deferred (depois da conta; [ADR 020](../../docs/adr/020-esteira-de-cd-depois-da-conta-azure.md), 2026-11-26)  
**Blocked by:** conta Azure aberta e teste do Synapse (task 18); projeto externo `github-cd`

## What to build

Acompanhamento da dependência externa: a esteira `github-cd` (projeto futuro) precisa estar pronta e testada com stub (T1 a T8 da ADR 016) antes da abertura da conta. Esta task **não constrói** a esteira: registra o estado e o plano B.

## Acceptance criteria

- [ ] `ac1` O estado do projeto `github-cd` está registrado no `STATUS.md` (inexistente / em andamento / T1 a T8 verdes com stub). — tested by: no test — acompanhamento; waiver humano
- [ ] `ac2` "Stub validado" está registrado como distinto de "deploy real validado". — tested by: no test — registro; waiver humano
- [ ] `ac3` O plano B só no dsv (`apply` local com `plan`, estimativa e "ok", registrado como exceção) está documentado. — tested by: no test — documentação; waiver humano

## Notes

Depende do projeto `github-cd` (agente `cicd-engineer` e skills `github-*`), fora deste projeto. **Não bloqueia mais a task 17**: o usuário decidiu em 2026-11-26 que a esteira só existe depois da conta, com o ambiente dsv criado e testado (ADR 020). No período da free account, o dsv sobe pelo plano B (ADR 016, item 6) e não há prd. Esta task fica adiada e é retomada depois da task 18; o estado de hoje (github-cd inexistente) está no `STATUS.md`.
