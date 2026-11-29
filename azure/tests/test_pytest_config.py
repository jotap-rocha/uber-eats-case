"""Task 01 / ac2: o marker `sqlserver` fica fora do `pytest -q` padrão.

O gate pesado (container SQL Server local) só roda com `pytest -m sqlserver`, de forma explícita.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PROBE = """\
import pytest


@pytest.mark.sqlserver
def test_heavy():
    assert 1 + 1 == 2


def test_light():
    assert 2 + 2 == 4
"""


def _pytest_config() -> dict:
    data = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return data["tool"]["pytest"]["ini_options"]


def test_sqlserver_marker_registered_with_reason() -> None:
    markers = _pytest_config()["markers"]
    entry = next((m for m in markers if m.startswith("sqlserver")), None)
    assert entry is not None, "marker `sqlserver` não registrado"
    reason = entry.split(":", 1)[1].strip() if ":" in entry else ""
    assert len(reason) >= 30, (
        "o marker precisa do motivo escrito (testes.md proíbe skip silencioso)"
    )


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


def test_sqlserver_marker_excluded_by_default(tmp_path: Path) -> None:
    out = _collect(tmp_path)
    assert "test_light" in out
    assert "test_heavy" not in out


def test_sqlserver_marker_runs_when_asked(tmp_path: Path) -> None:
    out = _collect(tmp_path, "-m", "sqlserver")
    assert "test_heavy" in out
    assert "test_light" not in out
