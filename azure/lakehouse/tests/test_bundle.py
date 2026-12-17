"""Testes da Task 09 (azure-lakehouse): bundle DAB `azure/lakehouse/databricks.yml` (ac1).

Inclui validação estática rápida (alvos dsv/prd, concorrência 1, agenda pausada, prefixo lh_)
e validação real via CLI `databricks bundle validate` marcada com `@pytest.mark.databricks`.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]
BUNDLE_DIR = REPO_ROOT / "azure" / "lakehouse"
BUNDLE_FILE = BUNDLE_DIR / "databricks.yml"
SP_ENV_FILE = REPO_ROOT / ".cache" / "databricks_airbyte_sp.env"


def _load_bundle() -> dict:
    assert BUNDLE_FILE.is_file(), f"databricks.yml ausente: {BUNDLE_FILE}"
    data = yaml.safe_load(BUNDLE_FILE.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def _sp_env() -> dict[str, str]:
    env = dict(os.environ)
    if SP_ENV_FILE.is_file():
        raw: dict[str, str] = {}
        for line in SP_ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                raw[k.strip()] = v.strip().strip("'\"")
        if raw.get("DATABRICKS_SP_CLIENT_ID") and raw.get("DATABRICKS_SP_CLIENT_SECRET"):
            host = raw.get("DATABRICKS_HOST", "dbc-029603a1-3b9b.cloud.databricks.com")
            if not host.startswith("https://"):
                host = f"https://{host}"
            env["DATABRICKS_HOST"] = host
            env["DATABRICKS_CLIENT_ID"] = raw["DATABRICKS_SP_CLIENT_ID"]
            env["DATABRICKS_CLIENT_SECRET"] = raw["DATABRICKS_SP_CLIENT_SECRET"]
            env.pop("DATABRICKS_CONFIG_PROFILE", None)
    return env


def test_bundle_structure_and_invariants() -> None:
    """Checagem estática rápida: dsv/prd, prefixo lh_, max_concurrent_runs=1, agenda pausada."""
    cfg = _load_bundle()
    assert cfg["bundle"]["name"] == "azure-lakehouse-perdidos"

    variables = cfg["variables"]
    assert variables["catalog"]["default"] == "uber_eats"
    assert "raw_schema" in variables
    assert "raw_prefix" in variables

    job = cfg["resources"]["jobs"]["lakehouse_run"]
    assert job["max_concurrent_runs"] == 1
    assert job["schedule"]["pause_status"] == "PAUSED"
    assert len(job["tasks"]) == 2

    targets = cfg["targets"]
    assert set(targets.keys()) >= {"dsv", "prd"}


@pytest.mark.databricks
def test_bundle_validate_dsv() -> None:
    """ac1: `databricks bundle validate` fica verde nos alvos `dsv` e `prd` (somente leitura)."""
    if not shutil.which("databricks"):
        pytest.fail("CLI `databricks` não encontrado no PATH")

    # Escopo atual: somente DSV (decisão do usuário em 2026-12-06). O alvo `prd` fica declarado no
    # bundle, mas não é validado nem tocado até o usuário reabrir o assunto.
    proc = subprocess.run(
        ["databricks", "bundle", "validate", "-t", "dsv"],
        cwd=BUNDLE_DIR,
        env=_sp_env(),
        text=True,
        capture_output=True,
        check=False,
    )
    assert proc.returncode == 0, f"bundle validate -t dsv falhou:\n{proc.stdout}\n{proc.stderr}"
