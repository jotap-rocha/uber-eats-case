-- Heartbeat do Airbyte (CDC do Postgres). Idempotente: aplicar de novo não muda o estado.
--
-- Por quê: num banco ocioso o Airbyte termina o sync com o offset salvo ATRÁS do confirmed_flush_lsn
-- do slot, e o sync seguinte falha ("Saved offset is before replication slot's confirmed lsn").
-- O Airbyte executa `heartbeat_action_query` a cada heartbeat; o UPDATE gera um evento no WAL que
-- passa pela publicação e faz o offset andar junto com o slot.
--
-- Escopo: um schema próprio (fora de `ubereats`, que o gerador e a regeração recriam) e uma tabela de
-- uma linha. Nenhuma tabela de negócio é tocada. Uso: psql -v ab_user=<usuário do Airbyte> -f ...
CREATE SCHEMA IF NOT EXISTS ab_heartbeat;
CREATE TABLE IF NOT EXISTS ab_heartbeat.heartbeat (
    id          integer PRIMARY KEY,
    beat_at     timestamptz NOT NULL DEFAULT now()
);
INSERT INTO ab_heartbeat.heartbeat (id) VALUES (1) ON CONFLICT (id) DO NOTHING;

GRANT USAGE ON SCHEMA ab_heartbeat TO :"ab_user";
GRANT SELECT, UPDATE ON ab_heartbeat.heartbeat TO :"ab_user";

-- A tabela precisa estar na publicação para o evento chegar ao Airbyte.
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_publication_tables
        WHERE pubname = 'ab_pedido_pub' AND schemaname = 'ab_heartbeat' AND tablename = 'heartbeat'
    ) THEN
        ALTER PUBLICATION ab_pedido_pub ADD TABLE ab_heartbeat.heartbeat;
    END IF;
END
$$;
