"""Testes da Task 03 (azure-lakehouse): relatório da prova do MinIO e do Airbyte (gate 1).

Cobre ac1, ac2, ac3, ac5 e ac7 sobre `azure/docs/PROVA_MINIO_AIRBYTE_LAKEHOUSE.md` e as
configurações do Lakehouse. Os critérios ac1/2/3/5 permanecem em vermelho até que o usuário
execute os passos manuais (MinIO, Airbyte local e Databricks DEV) e preencha o relatório;
ac7 valida a ausência de segredos desde o modelo inicial.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
REPORT_PATH = REPO_ROOT / "azure" / "docs" / "PROVA_MINIO_AIRBYTE_LAKEHOUSE.md"
RUNBOOK_PATH = REPO_ROOT / "azure" / "docs" / "ROTEIRO_PROVA_MINIO_AIRBYTE.md"
LAKEHOUSE_DIR = REPO_ROOT / "azure" / "lakehouse"

BLOCK_RE = re.compile(
    r"<!-- prova-minio-airbyte:inicio -->\s*```json\s*(.*?)\s*```\s*<!-- prova-minio-airbyte:fim -->",
    re.DOTALL,
)

# Padrões de segredos reais que nunca podem aparecer em docs ou configs versionadas.
SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("AWS Access Key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("Databricks PAT", re.compile(r"\bdapi[0-9a-f]{20,}\b")),
    ("Private Key PEM", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    (
        "Credential assignment",
        re.compile(
            r"""(?i)\b(?:secret_access_key|access_key_id|minio_root_password|databricks_token)\b"""
            r"""\s*[:=]\s*["']?(?!<|seu-|sua-|placeholder|redacted|none|null|\$\{)([A-Za-z0-9/+=_-]{16,})"""
        ),
    ),
)


def _load_report() -> tuple[str, dict]:
    assert REPORT_PATH.is_file(), f"relatório ausente: {REPORT_PATH}"
    text = REPORT_PATH.read_text(encoding="utf-8")
    match = BLOCK_RE.search(text)
    assert match is not None, "bloco JSON prova-minio-airbyte ausente no relatório"
    return text, json.loads(match.group(1))


def test_report_records_bucket_and_keys_without_secrets() -> None:
    """ac1: bucket novo no MinIO, chave só escrita (Airbyte) e só leitura (Databricks), sem segredo."""
    _, ev = _load_report()
    minio = ev["minio"]
    assert minio["status"] == "concluido", "ac1 pendente de execução manual no MinIO"
    assert minio["bucket"] and minio["bucket"] != "uber-eats"
    assert minio["write_only_user"]
    assert minio["read_only_user"]
    assert minio["write_only_user"] != minio["read_only_user"]
    assert minio["policy_scoped_to_bucket"] is True
    assert minio["legacy_bucket_untouched"] is True
    assert minio["container_and_volume_untouched"] is True
    for forbidden_key in ("secret", "password", "secret_access_key", "access_key_secret"):
        assert forbidden_key not in minio


def test_report_documents_jsonl_envelope() -> None:
    """ac2: JSONL de `cities` (CDC) conferido — envelope, `_ab_cdc_*`, snapshot e formato real."""
    _, ev = _load_report()
    pg = ev["postgres_cities"]
    assert pg["status"] == "concluido", "ac2 pendente de execução manual no Airbyte (Postgres)"
    assert pg["stream"] == "cities"
    assert isinstance(pg["envelope_keys"], list) and len(pg["envelope_keys"]) >= 2
    assert isinstance(pg["ab_cdc_fields"], list) and len(pg["ab_cdc_fields"]) >= 2
    assert isinstance(pg["snapshot_behavior"], str) and pg["snapshot_behavior"].strip()
    assert isinstance(pg["real_format"], str) and pg["real_format"].strip()


def test_report_documents_mongodb_findings() -> None:
    """ac3: MongoDB (`restaurant_profiles`) conferido — CDC, data BSON, array, oplog e retomada."""
    _, ev = _load_report()
    mongo = ev["mongodb_restaurant_profiles"]
    assert mongo["status"] == "concluido", "ac3 pendente de execução manual no Airbyte (MongoDB)"
    assert mongo["stream"] == "restaurant_profiles"
    assert isinstance(mongo["cdc_fields"], list) and len(mongo["cdc_fields"]) >= 1
    for field in ("bson_date_parsing", "array_update", "oplog_retention", "resume_after_interruption"):
        assert isinstance(mongo[field], str) and mongo[field].strip(), f"campo {field} vazio"


def test_report_documents_delete_and_snapshot() -> None:
    """ac5: relatório registra comportamento de DELETE no Airbyte e tempo do snapshot."""
    _, ev = _load_report()
    ds = ev["delete_and_snapshot"]
    assert ds["status"] == "concluido", "ac5 pendente de medição manual de DELETE e snapshot"
    assert isinstance(ds["delete_behavior"], str) and ds["delete_behavior"].strip()
    assert isinstance(ds["snapshot_duration_seconds"], (int, float))
    assert ds["snapshot_duration_seconds"] > 0


def test_no_secrets_in_report_and_config() -> None:
    """ac7: nenhum segredo no relatório, roteiro ou arquivos de configuração do Lakehouse."""
    assert REPORT_PATH.is_file(), f"relatório ausente: {REPORT_PATH}"
    assert RUNBOOK_PATH.is_file(), f"roteiro ausente: {RUNBOOK_PATH}"
    self_path = Path(__file__).resolve()

    targets = [REPORT_PATH, RUNBOOK_PATH]
    for path in LAKEHOUSE_DIR.rglob("*"):
        if not path.is_file() or path.resolve() == self_path:
            continue
        if path.suffix in {".md", ".yml", ".yaml", ".json", ".toml", ".py", ".sql", ".env"}:
            targets.append(path)

    findings: list[str] = []
    for path in targets:
        content = path.read_text(encoding="utf-8", errors="replace")
        for label, pattern in SECRET_PATTERNS:
            if pattern.search(content):
                findings.append(f"{path.relative_to(REPO_ROOT)}: {label}")
    assert not findings, f"possíveis segredos encontrados: {findings}"
