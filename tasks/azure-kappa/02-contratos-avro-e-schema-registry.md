# Contratos Avro e compatibilidade Schema Registry

**Status:** done (2026-12-19)  
**Blocked by:** tasks/azure-kappa/01-harness-freios-e-cliente-operacao.md

## What to build

Definir e versionar em `azure/kappa/schemas/` os schemas Avro (`.avsc`) dos tópicos curados `curated.kappa_alertas` (`append-only`/`delete`) e `curated.kappa_painel` (`upsert`/`compact`), conforme a seção 6 do [02-prd.md](../../.claude/projetos/azure-kappa/02-prd.md), com suíte de testes locais validando sintaxe Avro, evolução `BACKWARD` e ausência de campos proibidos (valores monetários e PII).

## Acceptance criteria

- [ ] `ac1` Schemas `.avsc` criados para chave e valor de `curated.kappa_alertas` e `curated.kappa_painel` cobrindo os 4 `alert_type`, os `event_type`, os 3 `entity_type` do painel e os campos de latência (`event_time`, `data_up_to_ts`, `emitted_at`).
- [ ] `ac2` Teste automatizado valida sintaxe Avro e compatibilidade `BACKWARD` (rejeita remoção de campo obrigatório sem default ou troca incompatível de tipo).
- [ ] `ac3` Teste automatizado garante ausência de campos monetários (`total_amount`, `price`, `fee`) e de PII (`customer_id`, `dropoff_address`, `latitude`, `longitude`, `cnpj`, `phone_number`).

## Notes

Referência: [02-prd.md](../../.claude/projetos/azure-kappa/02-prd.md), seção 6. Todo dado é sintético; sem execução em nuvem.
