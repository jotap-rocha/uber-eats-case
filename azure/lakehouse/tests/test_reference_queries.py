"""Testes da Task 05 (azure-lakehouse): consultas SQL da referência em Postgres descartável.

Cobre ac3: o corte vale sobre o instante terminal do atendimento (e deliveries.finished_at para
entrega falhada) e exclui atendimentos em andamento, em fixture sintética num Postgres descartável
(`docker run --rm`, sem volume; nunca o `postgres-ubereats`).
"""

from __future__ import annotations

import csv
import shutil
import subprocess
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path

import pytest
from reference_export import (
    DEFAULT_SQL_PATH,
    DockerPsqlRunner,
    StaticMongoReader,
    export_reference,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
PG_DDL_DIR = REPO_ROOT / "shared" / "sql" / "postgres"
DDL_FILES = ("00_schema.sql", "01_catalogo.sql", "02_operacao.sql")


@contextmanager
def _disposable_postgres() -> Iterator[str]:
    """Sobe um postgres:15 descartável (`--rm`, sem volume, sem tocar em postgres-ubereats)."""
    if not shutil.which("docker"):
        pytest.fail("docker não encontrado no PATH")

    name = f"lh-ref-test-{uuid.uuid4().hex[:10]}"
    assert name != "postgres-ubereats"
    subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "-d",
            "--name",
            name,
            "-e",
            "POSTGRES_PASSWORD=test",
            "-e",
            "POSTGRES_DB=ubereats_ref_test",
            "-e",
            "TZ=America/Sao_Paulo",
            "postgres:15",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    try:
        consecutive_ok = 0
        for _ in range(60):
            ready = subprocess.run(
                [
                    "docker",
                    "exec",
                    name,
                    "psql",
                    "-U",
                    "postgres",
                    "-d",
                    "ubereats_ref_test",
                    "-c",
                    "SELECT 1",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            if ready.returncode == 0:
                consecutive_ok += 1
                if consecutive_ok >= 2:
                    break
            else:
                consecutive_ok = 0
            time.sleep(0.5)
        else:
            pytest.fail(f"Postgres descartável {name} não ficou pronto a tempo")

        for ddl_name in DDL_FILES:
            ddl_sql = (PG_DDL_DIR / ddl_name).read_text(encoding="utf-8")
            proc = subprocess.run(
                [
                    "docker",
                    "exec",
                    "-i",
                    name,
                    "psql",
                    "-v",
                    "ON_ERROR_STOP=1",
                    "-U",
                    "postgres",
                    "-d",
                    "ubereats_ref_test",
                ],
                input=ddl_sql,
                text=True,
                encoding="utf-8",
                check=False,
                capture_output=True,
            )
            if proc.returncode != 0:
                pytest.fail(f"falha ao aplicar {ddl_name}: {proc.stderr}")
        yield name
    finally:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True, check=False)


SEED_FIXTURE_SQL = """\
SET search_path TO ubereats;

INSERT INTO cities (city_id, name, state_code) VALUES (3550308, 'Sao Paulo', 'SP');

INSERT INTO restaurants (
  restaurant_id, name, cnpj, phone_number, address, postal_code,
  latitude, longitude, city_id, cuisine_type, status
) VALUES
  (1, 'Rest A', '00000000000001', '11999990001', 'Rua A', '01000000', -23.55, -46.63, 3550308, 'brazilian', 'active'),
  (2, 'Rest B', '00000000000002', '11999990002', 'Rua B', '01000000', -23.56, -46.63, 3550308, 'pizza', 'active');

INSERT INTO products (
  product_id, restaurant_id, name, product_type, price, unit_cost,
  calories, prep_time_min, is_vegetarian, is_gluten_free, is_active
) VALUES
  (101, 1, 'Prato A', 'mains', 50.00, 15.00, 500, 15, false, false, true),
  (201, 2, 'Pizza B', 'mains', 40.00, 12.00, 700, 20, false, false, true);

INSERT INTO stock_items (stock_item_id, restaurant_id, name, kind, unit, quantity_on_hand) VALUES
  (1001, 1, 'Frango', 'ingredient', 'gram', 100.000);

INSERT INTO product_recipes (product_id, stock_item_id, quantity) VALUES
  (101, 1001, 200.000);

-- Estoque inicial de 100g antes do pedido, e reposição de 500g às 14:00 (60 min depois da rejeição das 13:00).
INSERT INTO stock_movements (stock_item_id, movement_type, quantity, restaurant_order_id, occurred_at) VALUES
  (1001, 'restock', 100.000, NULL, '2026-10-01 08:00:00'),
  (1001, 'restock', 500.000, NULL, '2026-10-01 14:00:00');

-- Pedido 1: entregue antes do cutoff (concretizado, entra em G1).
INSERT INTO orders (order_id, tracking_code, checkout_id, customer_id, city_id, status, placed_at)
VALUES (1, '000000000001', 1, 9001, 3550308, 'completed', '2026-10-01 11:00:00');
INSERT INTO restaurant_orders (restaurant_order_id, order_id, restaurant_id, status, estimated_prep_min, accepted_at, picked_up_at)
VALUES (1, 1, 1, 'picked_up', 15, '2026-10-01 11:02:00', '2026-10-01 11:20:00');
INSERT INTO order_items (restaurant_order_id, line_number, product_id, product_name, unit_price, quantity, total_amount)
VALUES (1, 1, 101, 'Prato A', 50.00, 1, 50.00);
INSERT INTO restaurant_order_status_transitions (restaurant_order_id, sequence_number, from_status, to_status, actor, reason, occurred_at) VALUES
  (1, 1, NULL, 'in_analysis', 'platform', NULL, '2026-10-01 11:00:00'),
  (1, 2, 'in_analysis', 'accepted', 'restaurant', NULL, '2026-10-01 11:02:00'),
  (1, 3, 'accepted', 'preparing', 'restaurant', NULL, '2026-10-01 11:05:00'),
  (1, 4, 'preparing', 'ready_for_pickup', 'restaurant', NULL, '2026-10-01 11:15:00'),
  (1, 5, 'ready_for_pickup', 'picked_up', 'driver', NULL, '2026-10-01 11:20:00');
INSERT INTO deliveries (delivery_id, order_id, status, dropoff_address, dropoff_latitude, dropoff_longitude, distance_km, promised_at, finished_at)
VALUES (1, 1, 'delivered', 'Rua X', -23.55, -46.63, 2.50, '2026-10-01 11:40:00', '2026-10-01 11:35:00');

-- Pedido 2: dois restaurantes, 1 rejeitado por out_of_stock às 13:00 e 2 em cascata às 13:02 (ambos entram em G1).
INSERT INTO orders (order_id, tracking_code, checkout_id, customer_id, city_id, status, placed_at)
VALUES (2, '000000000002', 2, 9002, 3550308, 'cancelled', '2026-10-01 12:55:00');
INSERT INTO restaurant_orders (restaurant_order_id, order_id, restaurant_id, status, end_reason)
VALUES (2, 2, 1, 'rejected', 'out_of_stock');
INSERT INTO restaurant_orders (restaurant_order_id, order_id, restaurant_id, status, estimated_prep_min, accepted_at, end_reason)
VALUES (3, 2, 2, 'cancelled', 20, '2026-10-01 12:57:00', 'other_restaurant_dropped');
INSERT INTO order_items (restaurant_order_id, line_number, product_id, product_name, unit_price, quantity, total_amount) VALUES
  (2, 1, 101, 'Prato A', 50.00, 1, 50.00),
  (3, 1, 201, 'Pizza B', 40.00, 1, 40.00);
INSERT INTO restaurant_order_status_transitions (restaurant_order_id, sequence_number, from_status, to_status, actor, reason, occurred_at) VALUES
  (2, 1, NULL, 'in_analysis', 'platform', NULL, '2026-10-01 12:55:00'),
  (2, 2, 'in_analysis', 'rejected', 'restaurant', 'out_of_stock', '2026-10-01 13:00:00'),
  (3, 1, NULL, 'in_analysis', 'platform', NULL, '2026-10-01 12:55:00'),
  (3, 2, 'in_analysis', 'accepted', 'restaurant', NULL, '2026-10-01 12:57:00'),
  (3, 3, 'accepted', 'cancelled', 'customer', 'other_restaurant_dropped', '2026-10-01 13:02:00');
INSERT INTO deliveries (delivery_id, order_id, status, dropoff_address, dropoff_latitude, dropoff_longitude)
VALUES (2, 2, 'cancelled', 'Rua Y', -23.55, -46.63);

-- Pedido 3: picked_up às 14:40, mas entrega falhou (driver_unable) às 15:10 -> DEPOIS do cutoff 15:00 (deve ficar FORA!).
INSERT INTO orders (order_id, tracking_code, checkout_id, customer_id, city_id, status, placed_at)
VALUES (3, '000000000003', 3, 9003, 3550308, 'undelivered', '2026-10-01 14:20:00');
INSERT INTO restaurant_orders (restaurant_order_id, order_id, restaurant_id, status, estimated_prep_min, accepted_at, picked_up_at)
VALUES (4, 3, 1, 'picked_up', 15, '2026-10-01 14:22:00', '2026-10-01 14:40:00');
INSERT INTO order_items (restaurant_order_id, line_number, product_id, product_name, unit_price, quantity, total_amount)
VALUES (4, 1, 101, 'Prato A', 50.00, 1, 50.00);
INSERT INTO restaurant_order_status_transitions (restaurant_order_id, sequence_number, from_status, to_status, actor, reason, occurred_at) VALUES
  (4, 1, NULL, 'in_analysis', 'platform', NULL, '2026-10-01 14:20:00'),
  (4, 2, 'in_analysis', 'accepted', 'restaurant', NULL, '2026-10-01 14:22:00'),
  (4, 3, 'accepted', 'preparing', 'restaurant', NULL, '2026-10-01 14:25:00'),
  (4, 4, 'preparing', 'ready_for_pickup', 'restaurant', NULL, '2026-10-01 14:35:00'),
  (4, 5, 'ready_for_pickup', 'picked_up', 'driver', NULL, '2026-10-01 14:40:00');
INSERT INTO deliveries (delivery_id, order_id, status, dropoff_address, dropoff_latitude, dropoff_longitude, distance_km, promised_at, finished_at, failure_reason)
VALUES (3, 3, 'undelivered', 'Rua Z', -23.55, -46.63, 3.00, '2026-10-01 15:00:00', '2026-10-01 15:10:00', 'driver_unable');

-- Pedido 4: picked_up às 13:30 e entrega falhou (driver_unable) às 14:50 -> ANTES do cutoff 15:00 (entra como perdido!).
INSERT INTO orders (order_id, tracking_code, checkout_id, customer_id, city_id, status, placed_at)
VALUES (4, '000000000004', 4, 9004, 3550308, 'undelivered', '2026-10-01 13:10:00');
INSERT INTO restaurant_orders (restaurant_order_id, order_id, restaurant_id, status, estimated_prep_min, accepted_at, picked_up_at)
VALUES (5, 4, 2, 'picked_up', 20, '2026-10-01 13:12:00', '2026-10-01 13:30:00');
INSERT INTO order_items (restaurant_order_id, line_number, product_id, product_name, unit_price, quantity, total_amount)
VALUES (5, 1, 201, 'Pizza B', 40.00, 1, 40.00);
INSERT INTO restaurant_order_status_transitions (restaurant_order_id, sequence_number, from_status, to_status, actor, reason, occurred_at) VALUES
  (5, 1, NULL, 'in_analysis', 'platform', NULL, '2026-10-01 13:10:00'),
  (5, 2, 'in_analysis', 'accepted', 'restaurant', NULL, '2026-10-01 13:12:00'),
  (5, 3, 'accepted', 'preparing', 'restaurant', NULL, '2026-10-01 13:15:00'),
  (5, 4, 'preparing', 'ready_for_pickup', 'restaurant', NULL, '2026-10-01 13:25:00'),
  (5, 5, 'ready_for_pickup', 'picked_up', 'driver', NULL, '2026-10-01 13:30:00');
INSERT INTO deliveries (delivery_id, order_id, status, dropoff_address, dropoff_latitude, dropoff_longitude, distance_km, promised_at, finished_at, failure_reason)
VALUES (4, 4, 'undelivered', 'Rua W', -23.55, -46.63, 2.00, '2026-10-01 14:40:00', '2026-10-01 14:50:00', 'driver_unable');

-- Pedido 5: em andamento (preparing), deve ficar FORA.
INSERT INTO orders (order_id, tracking_code, checkout_id, customer_id, city_id, status, placed_at)
VALUES (5, '000000000005', 5, 9005, 3550308, 'preparing', '2026-10-01 14:30:00');
INSERT INTO restaurant_orders (restaurant_order_id, order_id, restaurant_id, status, estimated_prep_min, accepted_at)
VALUES (6, 5, 1, 'preparing', 15, '2026-10-01 14:32:00');
INSERT INTO order_items (restaurant_order_id, line_number, product_id, product_name, unit_price, quantity, total_amount)
VALUES (6, 1, 101, 'Prato A', 50.00, 1, 50.00);
INSERT INTO restaurant_order_status_transitions (restaurant_order_id, sequence_number, from_status, to_status, actor, reason, occurred_at) VALUES
  (6, 1, NULL, 'in_analysis', 'platform', NULL, '2026-10-01 14:30:00'),
  (6, 2, 'in_analysis', 'accepted', 'restaurant', NULL, '2026-10-01 14:32:00'),
  (6, 3, 'accepted', 'preparing', 'restaurant', NULL, '2026-10-01 14:35:00');
INSERT INTO deliveries (delivery_id, order_id, status, dropoff_address, dropoff_latitude, dropoff_longitude)
VALUES (5, 5, 'awaiting_assignment', 'Rua K', -23.55, -46.63);
"""


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_cutoff_on_business_timestamp_excludes_in_progress(tmp_path: Path) -> None:
    """ac3: cutoff vale sobre instante terminal (e deliveries.finished_at) e exclui em andamento."""
    with _disposable_postgres() as container:
        subprocess.run(
            [
                "docker",
                "exec",
                "-i",
                container,
                "psql",
                "-v",
                "ON_ERROR_STOP=1",
                "-U",
                "postgres",
                "-d",
                "ubereats_ref_test",
            ],
            input=SEED_FIXTURE_SQL,
            text=True,
            encoding="utf-8",
            check=True,
            capture_output=True,
        )

        mongo = StaticMongoReader(
            [
                {
                    "_id": 1,
                    "service_windows": [
                        {"start_time": "11:00", "end_time": "15:00"},
                    ],
                },
                # Restaurante 2 sem perfil -> deve cair em sem_janela.
            ]
        )

        export_reference(
            cutoff_ts="2026-10-01 15:00:00",
            output_dir=tmp_path,
            pg_runner=DockerPsqlRunner(
                container=container,
                dbname="ubereats_ref_test",
                user="postgres",
            ),
            mongo_reader=mongo,
            sql_path=DEFAULT_SQL_PATH,
        )

    g1 = {int(row["restaurant_order_id"]): row for row in _read_csv(tmp_path / "g1_atendimentos.csv")}
    # Entram: 1 (delivered 11:35), 2 (rejected 13:00), 3 (cascata 13:02), 5 (undelivered 14:50).
    # Ficam fora: 4 (undelivered 15:10 > cutoff 15:00), 6 (em andamento: preparing).
    assert set(g1.keys()) == {1, 2, 3, 5}

    # Cascata (3) herda causa e responsável de 2 (falta_de_estoque / restaurante).
    assert g1[3]["raw_reason"] == "other_restaurant_dropped"
    assert g1[3]["effective_reason"] == "out_of_stock"
    assert g1[3]["causa"] == "falta_de_estoque"
    assert g1[3]["responsavel"] == "restaurante"

    # Entrega falhada (5) usa deliveries.finished_at e failure_reason = driver_unable.
    assert g1[5]["terminal_at"] == "2026-10-01 14:50:00"
    assert g1[5]["causa"] == "falha_na_entrega"
    assert g1[5]["responsavel"] == "plataforma"

    # G3 reconstrói o item faltante (1001) e minutos até reposição (14:00 - 13:00 = 60 min).
    g3 = _read_csv(tmp_path / "g3_rupturas.csv")
    assert len(g3) == 1
    assert int(g3[0]["restaurant_order_id"]) == 2
    assert int(g3[0]["stock_item_id"]) == 1001
    assert Decimal(g3[0]["minutos_ate_reposicao"]) == Decimal(60)

    # A5: restaurante 1 dentro da janela 11:00-15:00; restaurante 2 sem perfil -> sem_janela.
    a5 = {int(row["restaurant_order_id"]): row for row in _read_csv(tmp_path / "a5_posicao_janela.csv")}
    assert a5[1]["posicao_janela"] == "dentro"
    assert a5[2]["posicao_janela"] == "dentro"
    assert a5[3]["posicao_janela"] == "sem_janela"
    assert a5[5]["posicao_janela"] == "sem_janela"
