"""Task 03 (azure-kappa): validação estática do módulo Terraform Confluent Cloud (ADR 025)."""

from __future__ import annotations

from pathlib import Path

INFRA_DIR = Path(__file__).resolve().parents[1] / "infra"

EXPECTED_COMPACTED = {
    "ref.mongo.restaurant_profiles",
    "raw.pg.ubereats.restaurants",
    "raw.pg.ubereats.cities",
    "curated.kappa_painel",
}

EXPECTED_DELETE_7D = {
    "raw.pg.ubereats.orders",
    "raw.pg.ubereats.restaurant_orders",
    "raw.pg.ubereats.restaurant_order_status_transitions",
    "raw.pg.ubereats.deliveries",
    "raw.pg.ubereats.driver_assignments",
    "raw.pg.ubereats.shifts",
    "raw.pg.heartbeat",
    "curated.kappa_alertas",
    "curated.kappa_alertas_v2",
}

FORBIDDEN_RESOURCES = (
    "azurerm_eventhub",
    "azurerm_stream_analytics",
    "azurerm_mssql",
    "azurerm_cosmosdb",
    "azurerm_databricks",
    "confluent_connector",
)


def _all_tf_text() -> str:
    return "\n".join(
        p.read_text(encoding="utf-8") for p in sorted(INFRA_DIR.glob("*.tf"))
    )


def test_required_tf_files_exist() -> None:
    for name in ("versions.tf", "variables.tf", "main.tf", "outputs.tf", "dsv.tfvars.example"):
        assert (INFRA_DIR / name).is_file(), f"arquivo ausente: {name}"


def test_all_12_topics_and_replay_v2_declared() -> None:
    main_tf = (INFRA_DIR / "main.tf").read_text(encoding="utf-8")
    for topic in EXPECTED_COMPACTED | EXPECTED_DELETE_7D:
        assert f'"{topic}"' in main_tf, f"tópico ausente em main.tf: {topic}"
    assert '"cleanup.policy"        = "compact"' in main_tf
    assert '"cleanup.policy" = "delete"' in main_tf
    assert 'compatibility_level = "BACKWARD"' in main_tf


def test_no_forbidden_resources_or_managed_connectors() -> None:
    text = _all_tf_text()
    for forbidden in FORBIDDEN_RESOURCES:
        assert forbidden not in text, f"recurso proibido pela ADR 025 encontrado: {forbidden}"


def test_flink_max_cfu_guard_and_azure_cloud() -> None:
    variables_tf = (INFRA_DIR / "variables.tf").read_text(encoding="utf-8")
    main_tf = (INFRA_DIR / "main.tf").read_text(encoding="utf-8")
    assert "var.flink_max_cfu <= 10" in variables_tf
    assert 'cloud        = "AZURE"' in main_tf
    assert 'package = "ESSENTIALS"' in main_tf
