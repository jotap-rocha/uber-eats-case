# Provas da Arquitetura Kappa, Replay A10 e Veredito (Fase 5)

**Status:** not started  
**Blocked by:** tasks/azure-kappa/11-flink-sql-serverless-continuo.md

## What to build

Executar a rodada de validação completa e emitir o veredito oficial pelo `cliente-operacao`:
1. **Rodada ao vivo de 1 hora no pico** com os 2 cenários de falha dirigidos (restaurante ignorando tudo + cidade sem abrir turnos) e pausa controlada de captura (A8).
2. **Prova de Desacoplamento (C2):** 2 consumer groups distintos (`grupo-a` e `grupo-b`) lendo `curated.kappa_alertas` em momentos diferentes e recebendo o fluxo integral.
3. **Prova de Replay (A10):** com o MongoDB local desligado, rodar `05_replay_v2.sql` (`'scan.startup.mode' = 'earliest-offset'`, fila 5 → 3) gravando em `curated.kappa_alertas_v2` e conferir 0 divergência contra a referência v2 no Postgres (e determinismo na 2ª releitura).
4. Preencher `azure/docs/MATRIZ_VEREDITO_OPERACAO.md` com as evidências (A1–A10, C1–C3), invocar `cliente-operacao` e registrar o veredito em `azure/docs/VEREDITO_KAPPA.md`.

## Acceptance criteria

- [ ] `ac1` Critérios A1 a A9 e C3 conferidos contra as consultas de referência no Postgres, dentro das tolerâncias (latência alerta ≤ 2 min, painel 95% ≤ 1 min, zero divergência nos painéis e na perda evitável).
- [ ] `ac2` Prova C2 (desacoplamento) e Prova A10 (replay determinístico em `curated.kappa_alertas_v2` com MongoDB local desligado) verdes com evidência arquivada.
- [ ] `ac3` Veredito `resolve` emitido pelo agente `cliente-operacao` e registrado em `azure/docs/VEREDITO_KAPPA.md` sem nenhum registro cru de `customers`/`drivers`.
- [ ] `ac4` Todos os statements Flink colocados em `STOP` ao final da rodada.

## Notes

Referência: [02-prd.md](../../.claude/projetos/azure-kappa/02-prd.md), seção 8; [ADR 021](../../docs/adr/021-problema-do-kappa-falhas-sistemicas.md); [ADR 025](../../docs/adr/025-kappa-confluent-cloud-flink-e-debezium-server.md).
