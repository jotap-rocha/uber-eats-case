# 01 — Grill

> **Atualizado em 2026-12-19 (`harness-iterate`):** incorporado o impacto dos grills de `azure-warehouse`, `azure-lakehouse` e `azure-kappa` (ADRs 014, 021 e 025) nas entregas finais da regeração.

O grill deste projeto aconteceu antes da adoção do harness e não foi salvo no formato Q&A. As fontes são:

- Entrevista `/grill-me` de **2026-10-17**, registrada como invariantes na seção "Invariantes" do
  [CLAUDE.md](../../../CLAUDE.md) (ambientes dsv/prd, dados e fontes, ShadowTraffic, arquitetura por
  cloud, custo, segurança).
- Revisão adversarial em duas rodadas (GPT e Gemini), em
  [shared/docs/modelagem/](../../../shared/docs/modelagem/): `adversarial-*.md` e
  `pacote-revisao-adversarial*.md`.
- Decisões contestáveis em [docs/adr/](../../../docs/adr/) (ADR 006 a 014, 021 e 025). A 013 (2026-11-10) foi
  parcialmente superada pela 014 (batch por Airbyte, sem Redpanda/Debezium) e pela 025 (Kappa por Debezium Server
  standalone direto para Confluent Cloud, sem Kafka Connect nem Redpanda local). A 021 adicionou 2 cenários de falha
  dirigidos no simulador.

Pipeline: as 10 perguntas obrigatórias de pipeline estão cobertas pelo modelo físico F0 a F5. Lacunas
conhecidas ficam em "Pendências" do [HANDOFF.md](../../../HANDOFF.md).
