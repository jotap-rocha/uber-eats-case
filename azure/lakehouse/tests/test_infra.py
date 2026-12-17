"""Task 01 do azure-lakehouse: infra de teste do Lakehouse.

Responde: o gate pega o código do Lakehouse, o que só roda no Databricks fica fora do `pytest -q`
com motivo escrito, e o código novo não depende da pasta congelada `shared/pipeline/`.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
LAKEHOUSE = REPO_ROOT / "azure" / "lakehouse"
PROBE = """\
import pytest


@pytest.mark.databricks
def test_heavy():
    assert 1 + 1 == 2


def test_light():
    assert 2 + 2 == 4
"""


def _pyproject() -> dict:
    return tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def _collect(tmp_path: Path, *extra: str) -> str:
    shutil.copy(REPO_ROOT / "pyproject.toml", tmp_path / "pyproject.toml")
    (tmp_path / "test_probe.py").write_text(PROBE, encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", *extra],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    return result.stdout


def test_marker_databricks_outside_addopts(tmp_path: Path) -> None:
    cfg = _pyproject()["tool"]["pytest"]["ini_options"]
    entry = next((m for m in cfg["markers"] if m.startswith("databricks")), None)
    assert entry is not None, "marker `databricks` não registrado"
    reason = entry.split(":", 1)[1].strip() if ":" in entry else ""
    assert len(reason) >= 30, "o marker precisa do motivo escrito (sem skip silencioso)"
    assert "databricks" in cfg["addopts"], "o marker deve estar excluído no addopts"

    out = _collect(tmp_path)
    assert "test_light" in out
    assert "test_heavy" not in out
    out_explicit = _collect(tmp_path, "-m", "databricks")
    assert "test_heavy" in out_explicit
    assert "test_light" not in out_explicit


def test_collects_lakehouse_tests_dir() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "pytest", str(LAKEHOUSE / "tests"), "--collect-only", "-q"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert "test_infra.py" in result.stdout, result.stdout + result.stderr


def test_ruff_config_covers_lakehouse() -> None:
    cfg = _pyproject()["tool"]["ruff"]
    assert cfg["line-length"] == 100
    excluded = cfg.get("extend-exclude", []) + cfg.get("exclude", [])
    for entry in excluded:
        assert not str(entry).startswith("azure"), f"ruff exclui o Lakehouse: {entry}"
    result = subprocess.run(
        [sys.executable, "-m", "ruff", "check", str(LAKEHOUSE)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_no_import_of_frozen_pipeline() -> None:
    pattern = re.compile(r"shared[./\\]pipeline|from\s+shared\.pipeline|import\s+shared\.pipeline")
    self_path = Path(__file__).resolve()
    offenders = []
    for path in LAKEHOUSE.rglob("*.py"):
        if path.resolve() == self_path:
            continue
        if pattern.search(path.read_text(encoding="utf-8")):
            offenders.append(str(path.relative_to(REPO_ROOT)))
    assert not offenders, f"referências à pasta congelada shared/pipeline/: {offenders}"
