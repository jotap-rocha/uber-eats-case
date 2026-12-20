---
name: simulador-operar
description: Opera o simulador de operação do Uber Eats (`shared/gen/simulator` / `scripts/simulator/run-simulator.ps1`) com segurança: consulta de status, retomada em tempo real (`-Live`), parada limpa, injeção dos 2 cenários de falha dirigidos da ADR 021 para testes do Kappa e verificação do gate do banco. Use sempre que for ligar, retomar, parar ou testar o simulador de pedidos/entregas/turnos contra os bancos locais. NÃO ligue o simulador sem confirmação explícita do usuário nem deixe rodando indefinidamente sem consumidor ativo.
---

# Simulador de Operação — Operar, Parar e Injetar Falhas (ADR 007 / ADR 009 / ADR 021)

## Quando usar

- Consultar o estado atual da operação gravada no Postgres (`-Status`).
- Retomar o simulador em tempo real (`-Live`) para alimentar provas do Kappa (Confluent Cloud + Debezium Server, ADR 025) ou gerar eventos recentes.
- Injetar os **2 cenários de falha dirigidos** exigidos pela [ADR 021](../../../docs/adr/021-problema-do-kappa-falhas-sistemicas.md) (restaurante sem resposta; cidade sem abertura de turnos).
- Parar o simulador de forma limpa e conferir a consistência dos bancos locais após a execução.

## Invariantes obrigatórios

1. **Nunca ligar o simulador sem confirmação explícita do usuário.**
2. **Bancos locais são tratados como produção:** nunca executar `DROP`, `TRUNCATE`, `docker compose down -v` ou purge sem confirmação explícita.
3. **Não deixar o simulador rodando sem consumidor ativo** — ao concluir a janela de teste, encerrar com `Ctrl-C` (ou `--until` / `--max-events`) e desligar `oracle-ubereats` se não for mais usado na sessão.
4. **Não usar `-Days` quando já há pedidos no Postgres:** o simulador ignora `-Days` e retoma automaticamente do último evento gravado (`resume_point` + `recover`).
5. **Privacidade (mesmo sintético):** não imprimir registros crus de clientes (`customers`) ou motoristas (`drivers`) em logs ou respostas.

## Pré-requisitos

- Contêineres `postgres-ubereats` (com `shm_size: 256m` no `docker-compose.yml`), `oracle-ubereats` e `mongo-ubereats` (`rs0` primário) em estado `healthy`.
- Ambiente virtual `shared/gen/.venv` instalado e `shared/gen/.env` contendo `POSTGRES_*`, `ORACLE_*`, `MONGO_*`, `TRACKING_SALT_ORDER` e `TRACKING_SALT_PAYMENT`.
- Antes de rodar, conferir se há slots de replicação inativos no Postgres (`SELECT * FROM pg_replication_slots;`) para evitar retenção indesejada de WAL (ADR 014).

## Procedimentos seguros

### 1. Consultar estado sem escrever

```powershell
.\scripts\simulator\run-simulator.ps1 -Status
```

Mostra contagens de `orders`, `payments`, `deliveries` e o `max(placed_at)` no Postgres sem abrir o simulador e sem tocar no Oracle/MongoDB.

### 2. Retomar em tempo real (`-Live`)

```powershell
.\scripts\simulator\run-simulator.ps1 -Live
```

- O relógio retoma do último evento gravado no Postgres, recupera entidades vivas (`in_analysis`, `accepted`, `preparing`, `in_transit`, `delivered`, `open` shifts) e, ao alcançar o relógio de parede, segue em tempo real.
- Logs gravados em `logs/simulator.log` (UTF-8).

### 3. Janela controlada (para validação rápida ou provas pontuais)

Para limitar a execução sem depender de parada manual, rode diretamente via módulo Python com `--max-events` ou `--until`:

```powershell
Push-Location shared/gen
.\.venv\Scripts\python.exe -m simulator run --max-events 200
Pop-Location
```

### 4. Injetar cenários de falha dirigidos (ADR 021 — provas do Kappa)

Os parâmetros abaixo **não alteram o modelo nem regeram o histórico**; quando omitidos, o comportamento padrão fica 100% inalterado.

**Cenário A — Restaurante sem resposta (~1 pedido a cada 2 minutos):**
```powershell
.\scripts\simulator\run-simulator.ps1 -Live `
  -FailRestaurantId 10 `
  -FailRestaurantStart "2026-12-20T12:00:00" `
  -FailRestaurantDurationMin 30 `
  -FailRestaurantIntervalSec 120
```
- O restaurante alvo ignora 100% dos atendimentos durante a janela (rejeição por `analysis_timeout`) e recebe demanda direcionada com média de 120s (uniforme 90–150s), respeitando janelas de funcionamento, cliente e estoque.

**Cenário B — Cidade sem abertura de turnos:**
```powershell
.\scripts\simulator\run-simulator.ps1 -Live `
  -FailCityId 1 `
  -FailCityStart "2026-12-20T12:00:00" `
  -FailCityDurationMin 60
```
- A cidade alvo para de abrir novos turnos (`shift_tick` e `open_shift` bloqueados na janela); turnos já abertos fecham normalmente.

Os dois cenários podem ser combinados na mesma execução. Se `-Fail*Start` for omitido, começa no instante inicial da execução; se `-Fail*DurationMin` for omitido, segue ativo até a parada do simulador.

### 5. Parada limpa e conferência pós-execução

1. **Parar:** pressione `Ctrl-C` no terminal. Cada ação do simulador executa dentro de uma transação atômica no Postgres (`KeyboardInterrupt` encerra limpo sem estado parcial).
2. **Conferir contagens:**
   ```powershell
   .\scripts\simulator\run-simulator.ps1 -Status
   ```
3. **Validar consistência dos 3 bancos (somente leitura, T1–T19, 47/47):**
   ```powershell
   Push-Location shared/gen
   .\.venv\Scripts\python.exe -m simulator.gate
   Pop-Location
   ```
4. **Liberar memória se o Oracle não for mais necessário:**
   ```powershell
   docker stop oracle-ubereats
   ```

## Referências

- `scripts/simulator/run-simulator.ps1` — wrapper PowerShell
- `shared/gen/simulator/__main__.py`, `engine.py`, `scenarios.py` — implementação do simulador e cenários ADR 021
- `shared/gen/simulator/gate.py` — gate de invariantes T1–T19 (47 verificações)
- `docs/adr/007-estoque-por-movimentos-e-gerador-hibrido.md`
- `docs/adr/009-simulador-cria-a-compra-numa-transacao.md`
- `docs/adr/021-problema-do-kappa-falhas-sistemicas.md`
- `docs/adr/025-kappa-confluent-cloud-flink-e-debezium-server.md`
