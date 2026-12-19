# Cenários de falha dirigidos no simulador (ADR 021)

> **Reescrita em 2026-12-19 (`harness-iterate`):** substituiu `18-tempo-real-e-gate-cdc.md` (gate de `source.txId` em Kafka local superado pelas ADRs 014 e 025). Incorpora os 2 cenários de falha dirigidos exigidos pela ADR 021 para o Kappa.

**Status:** not started (aprovada em 2026-12-19)  
**Blocked by:** tasks/regeracao-f5/17-shm-size-postgres-e-gate-paralelo.md

## What to build

Estender o simulador (`shared/gen/simulator` e `scripts/simulator/run-simulator.ps1`) com suporte a dois cenários de falha dirigidos por parâmetros (alvo, instante de início e duração/fim opcional), **sem alterar o modelo de dados nem regerar o histórico de 1 ano**:

1. **Restaurante sem resposta (`restaurant_unresponsive`):** o restaurante alvo `X` ignora todos os atendimentos recebidos (cai em rejeição por tempo de análise) e recebe demanda direcionada de ~1 pedido a cada 2 minutos durante a janela do cenário.
2. **Cidade sem motoristas (`city_no_drivers`):** a cidade alvo `Y` para de abrir novos turnos de motoristas durante a janela do cenário.

## Acceptance criteria

- [ ] `ac1` Parâmetros CLI/script implementados para ambos os cenários (alvo, início e duração/fim opcional), mantendo o comportamento padrão 100% inalterado quando nenhum cenário é informado.
- [ ] `ac2` Testes unitários (`pytest` em `shared/gen/tests/`) cobrindo: (a) execução sem cenário inalterada, (b) restaurante alvo rejeitando por tempo de análise com cadência ~1 pedido/2 min na janela, (c) cidade alvo sem abertura de novos turnos na janela.
- [ ] `ac3` Gate de qualidade (`/validar`: `ruff` e `pytest` em `shared/gen`) verde, sem mudanças de DDL nem regeração do histórico.
