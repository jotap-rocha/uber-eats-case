# Convenção de nomes do Airbyte

Decidida em 2026-11-21 (brainstorm do usuário com o agente, task 09 do `azure-warehouse`). Vale para
sources, destinations, connections e para o slot e a publicação do Postgres criados para o Airbyte.

O nome responde, de relance: **de onde vem, e para onde vai**. O modo de leitura (CDC, cursor
`UPDATED_AT`, full refresh) **não entra no nome**: é detalhe da configuração, e o mesmo padrão
precisa servir para fontes que não são banco (por exemplo, MinIO).

## Padrões

| Objeto | Padrão | Exemplos |
|---|---|---|
| Source | `src-<fonte>-<domínio>` | `src-pg-pedido`, `src-ora-pessoas`, `src-mongo-restaurante` |
| Destination | `dst-<nuvem>-<arquitetura>-<área>` | `dst-local-prova`, `dst-azure-warehouse-landing` |
| Connection | `<source>__<destination>` | `src-pg-pedido__dst-local-prova` |
| Slot do Postgres | `ab_<domínio>_slot` | `ab_pedido_slot` |
| Publicação do Postgres | `ab_<domínio>_pub` | `ab_pedido_pub` |

## Regras

- **Fonte:** `pg`, `ora`, `mongo` (e `minio` se um dia houver source de objetos).
- **Domínio:** em português, os do [ADR 006](../../../docs/adr/006-inversao-de-dominios-entre-oracle-e-postgres.md):
  `pedido` (pedido e catálogo, no Postgres), `pessoas` (no Oracle), `restaurante` (satélite no MongoDB).
- **Um source por domínio**, não por tabela. As tabelas e os streams ficam escolhidos na connection.
- **Destination:** `<nuvem>` é `local`, `azure`, `aws` ou `gcp`; `<arquitetura>` é `warehouse`,
  `lakehouse` ou `kappa` (omitida em destino de prova); `<área>` é a camada ou o propósito
  (`landing`, `prova`).
- **Separador `__` (dois underscores)** só na connection, entre source e destination. Dentro de cada
  parte, hífen.
- **Prefixo `ab_`** em slot e publicação diferencia os do Airbyte dos do Debezium (`dbz_*`).
- **Legado:** os objetos antigos (`postgres-ubereats`, `ubereats-lakehouse-*`, `minio-ubereats-*`) não
  seguem esta convenção e ficam como estão. Os novos nascem já no padrão, e o prefixo `src-`/`dst-`
  os separa dos antigos.
