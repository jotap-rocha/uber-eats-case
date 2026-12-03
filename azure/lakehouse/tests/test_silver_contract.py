"""Testes da Task 08 (azure-lakehouse): contrato ODCS da Silver.

Cobre ac1 (ODCS válido + produtor/consumidor), ac2 (colunas e chaves exatamente iguais à T2 do PRD),
ac3 (sem customer_id/endereço/coordenadas e dinheiro em DECIMAL(12,2)), ac4 (regras que bloqueiam vs
avisam conforme pergunta 9 do grill) e ac5 (fuso explícito em toda coluna temporal).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]
CONTRACT_PATH = REPO_ROOT / "azure" / "lakehouse" / "contracts" / "silver.odcs.yaml"

T2_EXPECTED: dict[str, tuple[list[str], list[str]]] = {
    "orders": (
        ["order_id", "city_id", "status", "placed_at"],
        ["order_id"],
    ),
    "restaurant_orders": (
        [
            "restaurant_order_id",
            "order_id",
            "restaurant_id",
            "status",
            "estimated_prep_min",
            "accepted_at",
            "driver_arrived_at",
            "picked_up_at",
            "end_reason",
        ],
        ["restaurant_order_id"],
    ),
    "order_items": (
        ["restaurant_order_id", "line_number", "product_id", "unit_price", "quantity", "total_amount"],
        ["restaurant_order_id", "line_number"],
    ),
    "restaurant_order_status_transitions": (
        [
            "restaurant_order_id",
            "sequence_number",
            "from_status",
            "to_status",
            "actor",
            "reason",
            "occurred_at",
        ],
        ["restaurant_order_id", "sequence_number"],
    ),
    "deliveries": (
        [
            "delivery_id",
            "order_id",
            "status",
            "distance_km",
            "promised_at",
            "finished_at",
            "failure_reason",
        ],
        ["delivery_id"],
    ),
    "restaurants": (
        ["restaurant_id", "name", "city_id", "cuisine_type", "status"],
        ["restaurant_id"],
    ),
    "cities": (
        ["city_id", "name", "state_code"],
        ["city_id"],
    ),
    "product_recipes": (
        ["product_id", "stock_item_id", "quantity"],
        ["product_id", "stock_item_id"],
    ),
    "stock_items": (
        ["stock_item_id", "restaurant_id", "name", "kind", "unit", "quantity_on_hand"],
        ["stock_item_id"],
    ),
    "stock_movements": (
        [
            "stock_movement_id",
            "stock_item_id",
            "movement_type",
            "quantity",
            "restaurant_order_id",
            "occurred_at",
        ],
        ["stock_movement_id"],
    ),
    "restaurant_profiles": (
        ["restaurant_id", "window_number", "start_time", "end_time"],
        ["restaurant_id", "window_number"],
    ),
}

EXCLUDED_COLUMNS: frozenset[str] = frozenset(
    {
        "customer_id",
        "dropoff_address",
        "dropoff_latitude",
        "dropoff_longitude",
        "address",
        "latitude",
        "longitude",
        "cnpj",
        "phone_number",
        "menu_items",
    }
)

MONEY_COLUMNS: frozenset[str] = frozenset({"unit_price", "total_amount"})
TEMPORAL_TYPES: frozenset[str] = frozenset({"TIMESTAMP_NTZ", "TIMESTAMP", "DATE"})
VALID_TZ_SEMANTICS: frozenset[str] = frozenset({"local_america_sao_paulo", "utc_instant"})


def _load_contract() -> dict[str, Any]:
    assert CONTRACT_PATH.is_file(), f"contrato ausente: {CONTRACT_PATH}"
    data = yaml.safe_load(CONTRACT_PATH.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def _schema_by_name(contract: dict[str, Any]) -> dict[str, dict[str, Any]]:
    schema = contract.get("schema")
    assert isinstance(schema, list) and schema, "schema ODCS ausente ou vazio"
    return {entry["name"]: entry for entry in schema}


def test_contract_is_valid_odcs() -> None:
    """ac1: contrato ODCS v3 válido com produtor (Silver), consumidores (Gold e conferências) e SLA."""
    contract = _load_contract()
    assert str(contract.get("apiVersion", "")).startswith("v3.")
    assert contract.get("kind") == "DataContract"
    for required in ("id", "name", "version", "status", "domain", "dataProduct"):
        assert contract.get(required), f"campo ODCS obrigatório ausente: {required}"

    producer = contract.get("producer")
    assert isinstance(producer, dict) and "silver" in str(producer.get("layer", "")).lower()

    consumers = contract.get("consumers")
    assert isinstance(consumers, list) and len(consumers) >= 2
    consumer_names = {str(c.get("name", "")).lower() for c in consumers}
    assert any("gold" in n for n in consumer_names), "consumidor Gold não declarado"
    assert any("confer" in n for n in consumer_names), "consumidor conferências não declarado"

    sla = contract.get("slaProperties")
    assert isinstance(sla, list) and sla, "slaProperties ausente"
    classification = contract.get("classification")
    assert isinstance(classification, dict)
    assert classification.get("synthetic") is True
    assert classification.get("containsPersonalData") is False


def test_columns_match_t2() -> None:
    """ac2: exatamente os 11 conjuntos, colunas e chaves primárias da tabela T2 do PRD."""
    tables = _schema_by_name(_load_contract())
    assert set(tables.keys()) == set(T2_EXPECTED.keys())

    for table_name, (expected_cols, expected_pk) in T2_EXPECTED.items():
        table = tables[table_name]
        props = table.get("properties")
        assert isinstance(props, list), f"{table_name}: properties ausente"
        actual_cols = [p["name"] for p in props]
        assert actual_cols == expected_cols, f"{table_name}: colunas {actual_cols} != {expected_cols}"

        actual_pk = [p["name"] for p in props if p.get("primaryKey") is True]
        assert actual_pk == expected_pk, f"{table_name}: PK {actual_pk} != {expected_pk}"


def test_excluded_columns_absent_and_money_decimal() -> None:
    """ac3: customer_id, endereço e coordenadas ausentes; monetários em DECIMAL(12,2)."""
    tables = _schema_by_name(_load_contract())
    seen_money: set[str] = set()
    for table_name, table in tables.items():
        for prop in table["properties"]:
            col = prop["name"]
            assert col not in EXCLUDED_COLUMNS, f"{table_name}.{col} não pode passar para a Silver"
            if col in MONEY_COLUMNS:
                seen_money.add(col)
                assert prop.get("physicalType") == "DECIMAL(12,2)", (
                    f"{table_name}.{col} deve ser DECIMAL(12,2), obteve {prop.get('physicalType')}"
                )
    assert seen_money == MONEY_COLUMNS


def test_quality_blocking_vs_warning() -> None:
    """ac4: regras bloqueantes (expect_or_fail) e avisos (expect) separadas, refletindo pergunta 9."""
    contract = _load_contract()
    quality = contract.get("quality")
    assert isinstance(quality, dict)
    blocking = quality.get("blocking")
    warning = quality.get("warning")
    assert isinstance(blocking, list) and len(blocking) >= 5
    assert isinstance(warning, list) and len(warning) >= 3
    assert quality.get("silentDropAllowed") is False

    for rule in blocking:
        assert rule.get("enforcement") == "expect_or_fail"
        assert rule.get("severity") == "error"
    for rule in warning:
        assert rule.get("enforcement") == "expect"
        assert rule.get("severity") == "warning"

    blocking_ids = {r["id"] for r in blocking}
    for required_id in (
        "pk_not_null_or_duplicate",
        "loss_reason_mapped",
        "item_amount_non_negative",
        "closed_order_has_final_status",
        "no_delete_on_history_tables",
    ):
        assert required_id in blocking_ids, f"regra bloqueante ausente: {required_id}"

    warning_ids = {r["id"] for r in warning}
    for required_id in (
        "text_out_of_pattern",
        "missing_restaurant_window",
        "cross_table_arrival_delay",
    ):
        assert required_id in warning_ids, f"regra de aviso ausente: {required_id}"


def test_temporal_columns_declare_timezone() -> None:
    """ac5: toda coluna temporal declara se é hora local (America/Sao_Paulo) ou instante UTC."""
    tables = _schema_by_name(_load_contract())
    temporal_checked = 0
    for table_name, table in tables.items():
        for prop in table["properties"]:
            ptype = str(prop.get("physicalType", "")).upper()
            name = prop["name"]
            is_temporal = ptype in TEMPORAL_TYPES or name.endswith(("_at", "_time"))
            if is_temporal:
                temporal_checked += 1
                tz = prop.get("timeZoneSemantics")
                assert tz in VALID_TZ_SEMANTICS, (
                    f"{table_name}.{name} sem timeZoneSemantics válido ({VALID_TZ_SEMANTICS})"
                )
    assert temporal_checked >= 10
