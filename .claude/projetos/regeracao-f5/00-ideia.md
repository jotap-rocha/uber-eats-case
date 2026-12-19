# 00 — Ideia

> **Atualizado em 2026-12-19 (`harness-iterate`):** ADRs 014 e 025 tiraram Redpanda, Kafka Connect e Debezium local do escopo da regeração; a ADR 021 adicionou 2 cenários de falha dirigidos no simulador.

Pipeline de dados de portfólio que simula um aplicativo de delivery (Uber Eats): fontes locais em Docker
(Postgres, Oracle, MongoDB), geração sintética (ShadowTraffic e um simulador de operação), ingestão batch
(Airbyte) e streaming no Kappa (Debezium Server), além de Lakehouse e Warehouse nas três nuvens (Azure na Fase 1).

Esta pasta cobre a **regeração dos dados**: refazer as fontes do zero com o modelo aprovado
(ADR 006 a 014, 021 e 025) e entregar as fontes e o simulador prontos para alimentar as fases de nuvem.

**Fontes (não duplicadas aqui):** [CONTEXT.md](../../../CONTEXT.md),
[roadmap multi-cloud](../../../shared/docs/ROADMAP_ARQUITETURA_MULTICLOUD.md),
[regras de negócio](../../../shared/docs/modelagem/01-regras-de-negocio.md).

**Tipo:** pipeline-local. **SI:** dado 100% sintético, ver [STATUS.md](STATUS.md).
