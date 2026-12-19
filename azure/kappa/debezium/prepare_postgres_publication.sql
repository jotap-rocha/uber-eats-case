-- Preparo da publication dedicada ao Kappa (ADR 025) — NÃO executar sem confirmação do usuário.
-- O Postgres local é tratado como produção; este script é idempotente e não altera dados nem DDL das tabelas.

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_publication WHERE pubname = 'ubereats_kappa_pub') THEN
    CREATE PUBLICATION ubereats_kappa_pub FOR TABLE
      ubereats.orders,
      ubereats.restaurant_orders,
      ubereats.restaurant_order_status_transitions,
      ubereats.deliveries,
      ubereats.driver_assignments,
      ubereats.shifts,
      ubereats.restaurants,
      ubereats.cities;
  END IF;
END
$$;
