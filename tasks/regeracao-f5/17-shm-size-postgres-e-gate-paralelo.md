# Ajuste de `shm_size` no `postgres-ubereats` e revalidação do gate paralelo

> **Reescrita em 2026-12-19 (`harness-iterate`):** substituiu `17-conectores-e-snapshot.md` (Redpanda/Kafka Connect/Debezium local superados pelas ADRs 014 e 025). Incorpora a pendência de `shm_size` registrada na pausa de 2026-11-20.

**Status:** done (concluída em 2026-12-19)  
**Blocked by:** tasks/regeracao-f5/16-gate-do-banco-pos-historico.md

## What to build

Ajustar `shm_size: 256m` no serviço `postgres-ubereats` em `docker-compose.yml` (respeitando o `mem_limit: 768m` atual), recriar apenas o contêiner **sem `-v`** (preservando o volume `postgres_data`, com confirmação explícita do usuário) e reexecutar `python -m simulator.gate` (T1 a T19) com o paralelismo padrão do Postgres (sem precisar forçar `max_parallel_workers_per_gather=0`).

## Acceptance criteria

- [x] `ac1` `shm_size: 256m` configurado no `postgres-ubereats` em `docker-compose.yml` e confirmado no contêiner ativo (`df -h /dev/shm` → `256M`).
- [x] `ac2` Volume `postgres_data` intacto (`orders=400743`, `payments=400743`, `deliveries=400743`, sem perda de dados).
- [x] `ac3` `python -m simulator.gate` (T1 a T19, 47/47) verde sem desabilitar paralelismo (`max_parallel_workers_per_gather=2` confirmado nos workers paralelos).
