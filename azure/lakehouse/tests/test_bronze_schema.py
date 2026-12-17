"""Testes da Task 10 (azure-lakehouse): Bronze dos 11 conjuntos da D14.

Cobre ac1 (schema de cada tabela Bronze igual ao DDL do modelo físico + cdc_* + _ingested_at),
ac2 (nenhum campo monetário em DOUBLE/FLOAT; conversão STRING -> DECIMAL(12,2) com expect_or_fail)
e ac3 (as quatro colunas do contrato cdc_* presentes em todos os 11 conjuntos).
"""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
BRONZE_DIR = REPO_ROOT / "azure" / "lakehouse" / "pipeline" / "bronze"

# Os 11 conjuntos da D14 (10 Postgres + 1 MongoDB), nomeados como bronze_<tabela_original>.
EXPECTED_BRONZE_DDL_COLUMNS: dict[str, tuple[str, ...]] = {
    "bronze_orders": (
        "order_id",
        "tracking_code",
        "checkout_id",
        "customer_id",
        "city_id",
        "status",
        "placed_at",
        "created_at",
        "updated_at",
    ),
    "bronze_restaurant_orders": (
        "restaurant_order_id",
        "order_id",
        "restaurant_id",
        "status",
        "estimated_prep_min",
        "accepted_at",
        "driver_arrived_at",
        "picked_up_at",
        "end_reason",
        "created_at",
        "updated_at",
    ),
    "bronze_order_items": (
        "restaurant_order_id",
        "line_number",
        "product_id",
        "product_name",
        "unit_price",
        "quantity",
        "total_amount",
        "created_at",
    ),
    "bronze_restaurant_order_status_transitions": (
        "restaurant_order_id",
        "sequence_number",
        "from_status",
        "to_status",
        "actor",
        "reason",
        "occurred_at",
        "created_at",
    ),
    "bronze_deliveries": (
        "delivery_id",
        "order_id",
        "status",
        "dropoff_address",
        "dropoff_latitude",
        "dropoff_longitude",
        "distance_km",
        "promised_at",
        "finished_at",
        "failure_reason",
        "created_at",
        "updated_at",
    ),
    "bronze_restaurants": (
        "restaurant_id",
        "name",
        "cnpj",
        "phone_number",
        "address",
        "postal_code",
        "latitude",
        "longitude",
        "city_id",
        "cuisine_type",
        "status",
        "created_at",
        "updated_at",
    ),
    "bronze_cities": (
        "city_id",
        "name",
        "state_code",
        "created_at",
        "updated_at",
    ),
    "bronze_product_recipes": (
        "product_id",
        "stock_item_id",
        "quantity",
        "created_at",
        "updated_at",
    ),
    "bronze_stock_items": (
        "stock_item_id",
        "restaurant_id",
        "name",
        "kind",
        "unit",
        "quantity_on_hand",
        "created_at",
        "updated_at",
    ),
    "bronze_stock_movements": (
        "stock_movement_id",
        "stock_item_id",
        "movement_type",
        "quantity",
        "restaurant_order_id",
        "occurred_at",
        "created_at",
    ),
    "bronze_restaurant_profiles": (
        "_id",
        "service_windows",
        "menu_items",
        "created_at",
        "updated_at",
    ),
}

CDC_COLUMNS: tuple[str, ...] = (
    "cdc_operation",
    "cdc_commit_ts",
    "cdc_sequence",
    "cdc_source_system",
)


def _bronze_files() -> dict[str, str]:
    assert BRONZE_DIR.is_dir(), f"pasta da Bronze ausente: {BRONZE_DIR}"
    files = {p.stem: p.read_text(encoding="utf-8") for p in sorted(BRONZE_DIR.glob("*.sql"))}
    assert files, f"nenhum arquivo SQL em {BRONZE_DIR}"
    return files


def test_bronze_schema_matches_ddl() -> None:
    """ac1: cada um dos 11 conjuntos tem todas as colunas do DDL + _ingested_at + timestampNtz."""
    files = _bronze_files()
    assert set(files.keys()) == set(EXPECTED_BRONZE_DDL_COLUMNS.keys())

    for table_name, expected_cols in EXPECTED_BRONZE_DDL_COLUMNS.items():
        sql = files[table_name]
        assert f"bronze.{table_name}" in sql, f"{table_name}: deve declarar bronze.{table_name}"
        assert "from_json(" in sql.lower(), f"{table_name}: deve usar from_json com schema explícito"
        assert "_ingested_at" in sql, f"{table_name}: falta _ingested_at"
        assert "delta.feature.timestampNtz" in sql, f"{table_name}: falta delta.feature.timestampNtz"
        assert "coalesce(" not in sql.lower(), f"{table_name}: Bronze não pode usar COALESCE"
        for col in expected_cols:
            assert re.search(rf"\b{re.escape(col)}\b", sql), f"{table_name}: coluna DDL ausente: {col}"


def test_money_not_float_and_checked() -> None:
    """ac2: nenhum campo monetário lido como DOUBLE/FLOAT; conversão para DECIMAL(12,2) com expect_or_fail."""
    files = _bronze_files()
    for table_name, sql in files.items():
        assert not re.search(r"\b(DOUBLE|FLOAT)\b", sql, re.IGNORECASE), (
            f"{table_name}: uso proibido de DOUBLE/FLOAT na Bronze"
        )

    items_sql = files["bronze_order_items"]
    for money_col in ("unit_price", "total_amount"):
        assert re.search(rf"\b{money_col}\s+STRING\b", items_sql), (
            f"bronze_order_items: {money_col} deve ser lido como STRING no schema de from_json"
        )
        assert re.search(
            rf"CAST\([^)]*{money_col}\s+AS\s+DECIMAL\(12,\s*2\)\)", items_sql, re.IGNORECASE
        ), f"bronze_order_items: falta CAST({money_col} AS DECIMAL(12, 2))"
    assert "ON VIOLATION FAIL UPDATE" in items_sql


def test_cdc_contract_columns_present() -> None:
    """ac3: as 4 colunas do contrato cdc_* existem em todos os 11 conjuntos da Bronze."""
    files = _bronze_files()
    assert len(files) == 11
    for table_name, sql in files.items():
        for col in CDC_COLUMNS:
            assert re.search(rf"\b{col}\b", sql), f"{table_name}: coluna {col} ausente"
