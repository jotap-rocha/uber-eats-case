"""Task 04 (azure-kappa): validação estática das configs do Debezium Server (2 estágios)."""

from __future__ import annotations

from pathlib import Path

DEB_DIR = Path(__file__).resolve().parents[1] / "debezium"

EXPECTED_PG_TABLES = [
    "ubereats.orders",
    "ubereats.restaurant_orders",
    "ubereats.restaurant_order_status_transitions",
    "ubereats.deliveries",
    "ubereats.driver_assignments",
    "ubereats.shifts",
    "ubereats.restaurants",
    "ubereats.cities",
]

EXPECTED_EXCLUDED_COLS = [
    "ubereats.deliveries.dropoff_address",
    "ubereats.deliveries.dropoff_latitude",
    "ubereats.deliveries.dropoff_longitude",
    "ubereats.orders.customer_id",
    "ubereats.restaurants.cnpj",
    "ubereats.restaurants.phone_number",
    "ubereats.restaurants.address",
    "ubereats.restaurants.postal_code",
    "ubereats.restaurants.latitude",
    "ubereats.restaurants.longitude",
]


def test_postgres_properties_uses_ubereats_schema_and_excludes_pii() -> None:
    text = (DEB_DIR / "postgres.properties.template").read_text(encoding="utf-8")
    assert "public." not in text, "schema errado: usar ubereats.*, nunca public.*"
    for table in EXPECTED_PG_TABLES:
        assert table in text, f"tabela ausente em table.include.list: {table}"
    for col in EXPECTED_EXCLUDED_COLS:
        assert col in text, f"coluna sensível ausente em column.exclude.list: {col}"
    assert "debezium.format.key=avro" in text
    assert "debezium.format.value=avro" in text
    assert "FileOffsetBackingStore" in text
    assert "/debezium/data/pg-offsets.dat" in text
    assert "ubereats_kappa_pub" in text


def test_mongo_properties_captures_only_restaurant_profiles() -> None:
    text = (DEB_DIR / "mongo.properties.template").read_text(encoding="utf-8")
    assert "restaurant_profiles" in text
    assert "debezium.source.snapshot.mode=initial" in text
    assert "ref.mongo.restaurant_profiles" in text
    assert "debezium.format.value=avro" in text
    assert "FileOffsetBackingStore" in text


def test_compose_isolates_two_stages_with_separate_profiles() -> None:
    text = (DEB_DIR / "docker-compose.debezium-kappa.yml").read_text(encoding="utf-8")
    assert 'profiles: ["mongo-stage1"]' in text
    assert 'profiles: ["postgres-stage2"]' in text


def test_publication_sql_matches_all_8_tables() -> None:
    sql = (DEB_DIR / "prepare_postgres_publication.sql").read_text(encoding="utf-8")
    assert "ubereats_kappa_pub" in sql
    for table in EXPECTED_PG_TABLES:
        assert table in sql, f"tabela ausente na publication: {table}"
