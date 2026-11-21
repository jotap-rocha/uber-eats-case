"""Tasks 02 e 03: fmt, validate e `terraform test` dos módulos de infra, sem conta e sem backend.

Falha (não pula) quando o Terraform não está instalado: um gate que passa em silêncio sem rodar nada é pior
que nenhum. Instruções em warehouse_tools.terraform_cli.INSTALL_HINT.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from warehouse_tools.terraform_cli import INSTALL_HINT, find_terraform, run_terraform

REPO_ROOT = Path(__file__).resolve().parents[2]
INFRA = REPO_ROOT / "azure" / "infra"
MIN_TEST_RUNS = {"base": 14, "warehouse": 18}  # execuções mínimas do `terraform test` por módulo
MODULES = [name for name in ("base", "warehouse") if (INFRA / name).is_dir()]


@pytest.fixture(scope="session")
def terraform_available() -> None:
    assert find_terraform() is not None, INSTALL_HINT


@pytest.fixture(scope="module", params=MODULES)
def module_dir(request: pytest.FixtureRequest, terraform_available: None) -> Path:
    path = INFRA / request.param
    result = run_terraform(path, "init", "-backend=false", "-input=false", "-no-color")
    assert result.returncode == 0, result.output
    return path


def test_base_module_exists() -> None:
    assert "base" in MODULES, "azure/infra/base ainda não foi criado"


def test_fmt_is_clean(module_dir: Path) -> None:
    result = run_terraform(module_dir, "fmt", "-check", "-recursive", "-no-color")
    assert result.returncode == 0, f"terraform fmt -check falhou:\n{result.output}"


def test_validate_is_green(module_dir: Path) -> None:
    result = run_terraform(module_dir, "validate", "-no-color")
    assert result.returncode == 0, result.output


def test_terraform_test_suite_passes(module_dir: Path) -> None:
    """Convenções de nome por env, budget 50/80/100, landing privada e `plan` com env=prd (provider simulado)."""
    result = run_terraform(module_dir, "test", "-no-color")
    assert result.returncode == 0, result.output
    match = re.search(r"Success! (\d+) passed, 0 failed", result.output)
    assert match, result.output
    assert int(match.group(1)) >= MIN_TEST_RUNS[module_dir.name], (
        "a suíte rodou menos execuções que o esperado"
    )
