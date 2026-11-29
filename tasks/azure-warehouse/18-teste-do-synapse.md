# Teste do Synapse (D19)

**Status:** not started  
**Blocked by:** tasks/azure-warehouse/17-gate-de-abertura-da-conta.md

## What to build

**Primeira task pós-cadastro.** Criar workspace e pool DW100c e testar o que não dá para provar localmente: `OPENJSON`, `COPY INTO` de JSONL como texto vs `FILE_TYPE = 'JSONL'`, autenticação só Entra, `MERGE`/CTAS/distribuição e `sys.time_zone_info`. Termina com o pool **pausado**.

## Acceptance criteria

- [ ] `ac1` Pool criado; `OPENJSON` e autenticação só Entra testados; pool pausado ao fim: **pendente com a conta**. — tested by: execução assistida; evidência em evidencias/tasks/18/
- [ ] `ac2` `COPY INTO` como texto comparado com `FILE_TYPE = 'JSONL'` (documento inteiro preservado? linha quebrada, UTF-8, `\n`?), com a escolha registrada: **pendente com a conta**. — tested by: execução assistida; evidência em evidencias/tasks/18/
- [ ] `ac3` `E. South America Standard Time` existe em `sys.time_zone_info`; `MERGE`, CTAS e distribuição compatíveis com o Dedicated: **pendente com a conta**. — tested by: execução assistida; evidência em evidencias/tasks/18/
- [ ] `ac4` Cota negada: contingência da D19 (chamado no mesmo dia; após 3 dias decidir entre pagamento conforme o uso ou Azure SQL Database serverless): **pendente com a conta**. — tested by: no test — decisão do usuário; waiver humano

## Notes

O pool nunca é apagado, só pausado. Estimativa por hora e por dia antes do `apply`. Skill de fim de sessão obrigatória.
