"""Task 05 (azure-kappa): validação estática dos scripts Flink SQL (ADR 021 + ADR 025)."""

from __future__ import annotations

from pathlib import Path

FLINK_DIR = Path(__file__).resolve().parents[1] / "flink"
EXPECTED_SCRIPTS = [
    "01_sources_and_watermarks.sql",
    "02_curated_tables.sql",
    "03_alerts_and_loss.sql",
    "04_panel_projection.sql",
    "05_replay_v2.sql",
]


def _all_sql() -> str:
    return "\n".join((FLINK_DIR / name).read_text(encoding="utf-8") for name in EXPECTED_SCRIPTS)


def test_all_5_flink_scripts_exist_and_have_finops_header() -> None:
    for name in EXPECTED_SCRIPTS:
        text = (FLINK_DIR / name).read_text(encoding="utf-8")
        assert "STOP" in text, f"lembrete FinOps STOP ausente em {name}"


def test_timezone_and_30s_watermark_declared() -> None:
    s1 = (FLINK_DIR / "01_sources_and_watermarks.sql").read_text(encoding="utf-8")
    assert "America/Sao_Paulo" in s1
    assert "INTERVAL '30' SECOND" in s1
    assert "INTERVAL '10' SECOND" not in s1
    assert "'changelog.mode' = 'upsert'" in s1


def test_four_alerts_and_temporal_join_present() -> None:
    s3 = (FLINK_DIR / "03_alerts_and_loss.sql").read_text(encoding="utf-8")
    for alert in (
        "RESTAURANT_UNRESPONSIVE",
        "CITY_NO_DRIVERS",
        "RESTAURANT_PREP_DELAY_SERIES",
        "DRIVER_STALE_SHIFT",
    ):
        assert alert in s3, f"alerta ausente em 03_alerts_and_loss.sql: {alert}"
    assert "FOR SYSTEM_TIME AS OF" in s3


def test_replay_v2_uses_earliest_offset_and_separate_topic() -> None:
    s5 = (FLINK_DIR / "05_replay_v2.sql").read_text(encoding="utf-8")
    assert "earliest-offset" in s5
    assert "curated.kappa_alertas_v2" in s5
    assert "'v2-replay'" in s5


def test_no_monetary_fields_no_public_schema_and_no_adls_reads() -> None:
    text = _all_sql()
    assert "total_amount" not in text
    assert "raw.pg.public." not in text
    assert "abfss://" not in text
    assert "adls" not in text.lower()
