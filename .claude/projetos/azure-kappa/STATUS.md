# STATUS — azure-kappa

**Projeto:** Kappa da Azure (Fase 1 do roadmap multi-cloud): torre de controle operacional por cidade (ADR 021), com foco exclusivo em **desenho e definição detalhada** de componentes, papéis, tabelas consumidas e tabelas/saídas geradas.  
**Slug:** azure-kappa  
**Iniciado em:** 2026-12-17  
**Tipo:** arquitetura de streaming em nuvem (desenho e especificação; sem execução em ambiente)  
**Fase atual:** 5 — **Etapa A sem conta concluída (01–06 `done`, 07 montada e pausada)** em 2026-12-19. **Etapa B (08–13) PAUSADA** até o usuário abrir o trial em `confluent.io` e alcançar o estágio de execução do Kappa.

## SI assessment

Nível **a** (a confirmar no grill): dado 100% sintético. Sem PII real e sem `[AVISO_LGPD]`. Bancos locais tratados como produção; nenhuma escrita em PRD; nenhuma execução em ambiente local ou cloud nesta fase.

## Restrições desta fase

- **Somente desenho e definição detalhada** (componentes, papéis, tabelas de entrada, tabelas/saídas geradas, contratos e critérios).
- **Não executar** nada em nuvem nem em ambiente local (sem `terraform apply`, sem subir Debezium/Redpanda/Airbyte/simulador).
- **Não alterar** arquivos do `azure-warehouse`, `azure-lakehouse` ou `regeracao-f5`.
- Mudanças no simulador viram **pendência registrada para o `regeracao-f5`**.
- Commit e push somente com confirmação explícita do usuário.

## Pendência cruzada: voltar à regeração

Item do checklist de encerramento (ver `.claude/projetos/azure-warehouse/PENDENCIA-REGERACAO.md`): ao concluir o desenho do `azure-kappa`, avisar o usuário para retomar `regeracao-f5` (tasks 17–20 + `shm_size` + cenários de falha dirigidos no simulador).

## Git

- Branch: `feat/azure-kappa`
- Tronco: `main`; nada de SDD direto nele.

## Checklist de fases

| Fase | Artefato | Estado |
|---|---|---|
| 0 | [00-ideia.md](00-ideia.md) | ok (2026-12-17) |
| 1 | [01-grill.md](01-grill.md) + [ADR 025](../../../docs/adr/025-kappa-confluent-cloud-flink-e-debezium-server.md) | ok (2026-12-19) |
| 2 | [02-prd.md](02-prd.md) | ok (2026-12-19); revisão adversarial opcional |
| 3 | [03-harness.md](03-harness.md) | ok (2026-12-19) |
| 4 | [04-tasks-index.md](04-tasks-index.md) + `tasks/azure-kappa/` (13 tasks) | ok (2026-12-19) |
| 5 | build | **Etapa A concluída (01–06 done, 07 pausada)**; **Etapa B (08–13) pausada** aguardando conta Confluent |
| 6 | 05-retro.md | ao fim |
