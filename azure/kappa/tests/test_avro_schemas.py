"""Task 02 (azure-kappa): validação de schemas Avro, evolução BACKWARD e ausência de campos proibidos."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

SCHEMAS_DIR = Path(__file__).resolve().parents[1] / "schemas"
SCHEMA_FILES = [
    "curated.kappa_alertas-key.avsc",
    "curated.kappa_alertas-value.avsc",
    "curated.kappa_painel-key.avsc",
    "curated.kappa_painel-value.avsc",
]

FORBIDDEN_FIELDS = {
    "total_amount",
    "unit_price",
    "price",
    "delivery_fee",
    "fee",
    "customer_id",
    "dropoff_address",
    "dropoff_latitude",
    "dropoff_longitude",
    "latitude",
    "longitude",
    "cnpj",
    "phone_number",
    "address",
    "postal_code",
}


def _load_schema(filename: str) -> dict[str, Any]:
    return json.loads((SCHEMAS_DIR / filename).read_text(encoding="utf-8"))


def _check_backward_compatible(writer: dict[str, Any], reader: dict[str, Any]) -> list[str]:
    """Verifica regras essenciais de compatibilidade BACKWARD (reader lê dados escritos pelo writer)."""
    errors: list[str] = []
    writer_fields = {f["name"]: f for f in writer["fields"]}
    for rfield in reader["fields"]:
        name = rfield["name"]
        if name not in writer_fields:
            if "default" not in rfield:
                errors.append(f"campo novo '{name}' sem default quebra BACKWARD")
        else:
            wtype = writer_fields[name]["type"]
            rtype = rfield["type"]
            if wtype != rtype:
                errors.append(f"campo '{name}' mudou tipo de {wtype!r} para {rtype!r}")
    return errors


@pytest.mark.parametrize("filename", SCHEMA_FILES)
def test_schema_is_valid_avro_record(filename: str) -> None:
    schema = _load_schema(filename)
    assert schema["type"] == "record"
    assert schema["namespace"] == "com.ubereats.kappa.curated"
    assert isinstance(schema["fields"], list) and len(schema["fields"]) >= 1
    names = [f["name"] for f in schema["fields"]]
    assert len(names) == len(set(names)), f"campos duplicados em {filename}"


@pytest.mark.parametrize("filename", SCHEMA_FILES)
def test_no_forbidden_monetary_or_pii_fields(filename: str) -> None:
    schema = _load_schema(filename)
    field_names = {f["name"] for f in schema["fields"]}
    overlap = field_names & FORBIDDEN_FIELDS
    assert not overlap, f"campos proibidos em {filename}: {sorted(overlap)}"


def test_alertas_schema_covers_4_alerts_and_latency_fields() -> None:
    schema = _load_schema("curated.kappa_alertas-value.avsc")
    by_name = {f["name"]: f for f in schema["fields"]}
    alert_symbols = set(by_name["alert_type"]["type"]["symbols"])
    assert {
        "RESTAURANT_UNRESPONSIVE",
        "CITY_NO_DRIVERS",
        "RESTAURANT_PREP_DELAY_SERIES",
        "DRIVER_STALE_SHIFT",
        "SYSTEM_HEALTH",
    } <= alert_symbols
    event_symbols = set(by_name["event_type"]["type"]["symbols"])
    assert {
        "ALERT_OPENED",
        "ALERT_CLOSED",
        "AVOIDABLE_LOSS_RECORDED",
        "LATE_EVENT_DETECTED",
        "SOURCE_STALLED",
    } <= event_symbols
    assert {"event_time", "emitted_at", "avoidable_lost_orders"} <= set(by_name)


def test_painel_schema_covers_entities_and_a8_fields() -> None:
    schema = _load_schema("curated.kappa_painel-value.avsc")
    by_name = {f["name"]: f for f in schema["fields"]}
    entity_symbols = set(by_name["entity_type"]["type"]["symbols"])
    assert {"city_snapshot", "delivery_state", "restaurant_order_state"} == entity_symbols
    assert {"event_time", "data_up_to_ts", "emitted_at", "late_events_count", "symptom_flags"} <= set(
        by_name
    )


def test_backward_compatibility_checker_accepts_optional_field_and_rejects_breaking() -> None:
    base = _load_schema("curated.kappa_alertas-value.avsc")
    evolved_ok = copy.deepcopy(base)
    evolved_ok["fields"].append({"name": "severity", "type": ["null", "string"], "default": None})
    assert _check_backward_compatible(base, evolved_ok) == []

    evolved_bad = copy.deepcopy(base)
    evolved_bad["fields"].append({"name": "mandatory_new_col", "type": "string"})
    assert _check_backward_compatible(base, evolved_bad) != []
