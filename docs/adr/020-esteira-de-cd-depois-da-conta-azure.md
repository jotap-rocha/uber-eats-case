# 020 — Esteira de CD depois da conta Azure (revisa a ordem das ADRs 015 e 016)

**Status:** Aceita
**Data:** 2026-11-26
**Autores:** time
**Revisa:** [ADR 016](016-promocao-dsv-prd-por-tag-e-aprovacao.md) item 8 e [ADR 015](015-orquestrador-e-relogio-da-free-account-azure.md) item 5 (a esteira com stub antes da conta)

---

## Contexto

As ADRs 015 e 016 exigiam a esteira `github-cd`, testada com stub (T1 a T8), antes de abrir a conta. O usuário decidiu em
2026-11-26 que isso não cabe: uma esteira de CD do GitHub para o warehouse só pode existir com um ambiente criado e testado, e
o ambiente só nasce com a conta. A ordem pensada por ele é: base fundamental pronta, gate de abertura, conta de 30 dias, e só
depois a esteira.

## Decisão

1. **A esteira `github-cd` não é pré-requisito da conta.** A task 13 deixa de bloquear a task 17.
2. **No período da free account, o dsv sobe pelo plano B já previsto na ADR 016 (item 6):** `apply` local com `plan`,
   estimativa por hora e por dia e "ok" do usuário, registrado como exceção. Passa a ser o caminho normal até a esteira existir.
3. **Não há prd enquanto não houver esteira.** O prd continua saindo só pela esteira, por tag, com aprovação do usuário
   (ADR 016, itens 3 e 6). O agente nunca aplica em prd.
4. **A esteira vira fase própria depois da conta e dos testes do Synapse**, com o ambiente dsv real para validar. Stub e deploy
   real são validados separadamente (task 13 reescrita).
5. O restante da ADR 016 vale: Environments `dsv`/`prd`, OIDC, tag `vX.Y.Z`, esteira só aplica estrutura.

## Consequências

- A conta pode abrir sem a esteira; o custo é que os `apply` do período de 30 dias são manuais, cada um com `plan`,
  estimativa e "ok".
- A task 17 não exige mais o `github-cd`; o critério "esteira com stub" sai do gate da ADR 015.
- Risco: os 30 dias podem acabar antes da esteira. Aceito: a esteira não depende do crédito, só do ambiente, e o prd só
  existe com ela.
- Revisável pelo usuário.

### Impacto em SI/LGPD

Nenhum: dado sintético. O dsv por `apply` local usa credenciais fora do git, como já era o plano B.
