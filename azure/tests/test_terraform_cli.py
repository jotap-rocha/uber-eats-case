"""Guarda do helper do Terraform: só comandos offline, sem credencial, sem backend e sem provider real.

O helper nunca planeja nem aplica contra uma assinatura. O workaround do mTLS local dos plugins só entra como
fallback, depois de uma falha real de handshake (problema de ambiente desta máquina).
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
from warehouse_tools import terraform_cli
from warehouse_tools.terraform_cli import OFFLINE_SUBCOMMANDS, run_terraform

PLUGIN_SILENT_ERROR = "Error: Failed to load plugin schemas\n\nPlugin did not respond:\nThe plugin encountered an error"
X509_ERROR = (
    'rpc error: code = Unavailable desc = connection error: desc = "transport: authentication '
    'handshake failed: tls: failed to verify certificate: x509: certificate signed by unknown authority"'
)


class _Spy:
    """Registra as chamadas ao subprocess (comando, ambiente, estado do AZURE_CONFIG_DIR) sem executar nada."""

    def __init__(self) -> None:
        self.calls: list[tuple[list[str], dict[str, str]]] = []
        self.azure_dir_listing: list[list[str]] = []
        self.results: list[subprocess.CompletedProcess[str]] = []

    def queue(self, returncode: int, output: str = "") -> None:
        self.results.append(subprocess.CompletedProcess([], returncode, stdout=output, stderr=""))

    def __call__(self, command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        env = dict(kwargs["env"])  # type: ignore[call-overload]
        self.calls.append((command, env))
        azure_dir = Path(env["AZURE_CONFIG_DIR"])
        self.azure_dir_listing.append(
            sorted(p.name for p in azure_dir.iterdir()) if azure_dir.is_dir() else ["<ausente>"]
        )
        if self.results:
            return self.results.pop(0)
        return subprocess.CompletedProcess(command, 0, stdout="ok", stderr="")


@pytest.fixture
def spy(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> _Spy:
    fake_bin = tmp_path / "terraform"
    fake_bin.write_text("", encoding="utf-8")
    monkeypatch.setenv("TERRAFORM_BIN", str(fake_bin))
    recorder = _Spy()
    monkeypatch.setattr(terraform_cli.subprocess, "run", recorder)
    return recorder


@pytest.mark.parametrize(
    "subcommand",
    ["plan", "apply", "destroy", "import", "state", "workspace", "force-unlock", "refresh"],
)
def test_refuses_subcommands_that_can_reach_the_cloud(
    subcommand: str, spy: _Spy, tmp_path: Path
) -> None:
    with pytest.raises(ValueError, match="offline"):
        run_terraform(tmp_path, subcommand)
    assert spy.calls == [], "não pode executar nada com subcomando proibido"


def test_allowed_subcommands_are_exactly_the_offline_ones() -> None:
    assert OFFLINE_SUBCOMMANDS == {"init", "fmt", "validate", "test"}


def test_init_must_disable_the_backend(spy: _Spy, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="backend"):
        run_terraform(tmp_path, "init")
    assert spy.calls == []
    run_terraform(tmp_path, "init", "-backend=false", "-input=false")
    assert len(spy.calls) == 1


@pytest.mark.parametrize(
    "extra",
    [
        "-backend=true",
        "-backend-config=backend.hcl",
        "-migrate-state",
        "-reconfigure",
        "-from-module=x",
    ],
)
def test_init_rejects_flags_that_undo_backend_false(extra: str, spy: _Spy, tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        run_terraform(tmp_path, "init", "-backend=false", extra)
    assert spy.calls == []


@pytest.mark.parametrize("subcommand", ["validate", "fmt"])
def test_offline_subcommands_run_without_the_tls_workaround_by_default(
    subcommand: str, spy: _Spy, tmp_path: Path
) -> None:
    run_terraform(tmp_path, subcommand)
    command, env = spy.calls[0]
    assert command[1] == f"-chdir={tmp_path}" and command[2] == subcommand
    assert "TF_DISABLE_PLUGIN_TLS" not in env
    assert env["TF_IN_AUTOMATION"] == "1"


def test_tls_workaround_is_a_fallback_after_a_real_handshake_failure(
    spy: _Spy, tmp_path: Path
) -> None:
    spy.queue(1, X509_ERROR)
    spy.queue(0, "Success!")
    result = run_terraform(tmp_path, "validate")
    assert result.returncode == 0
    assert len(spy.calls) == 2
    assert "TF_DISABLE_PLUGIN_TLS" not in spy.calls[0][1]
    assert spy.calls[1][1]["TF_DISABLE_PLUGIN_TLS"] == "1"


def test_no_retry_for_unrelated_failures(spy: _Spy, tmp_path: Path) -> None:
    spy.queue(1, "Error: Invalid reference")
    result = run_terraform(tmp_path, "validate")
    assert result.returncode == 1
    assert len(spy.calls) == 1


def test_no_credentials_or_cli_args_are_forwarded(
    spy: _Spy, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for key in (
        "ARM_CLIENT_SECRET",
        "ARM_SUBSCRIPTION_ID",
        "AZURE_CLIENT_ID",
        "AZURE_TENANT_ID",
        "ACTIONS_ID_TOKEN_REQUEST_URL",
        "ACTIONS_ID_TOKEN_REQUEST_TOKEN",
        "TF_CLI_ARGS",
        "TF_CLI_ARGS_init",
        "TF_VAR_subscription_id",
    ):
        monkeypatch.setenv(key, "nao-pode-vazar")
    run_terraform(tmp_path, "validate")
    env = spy.calls[0][1]
    leaked = [
        k
        for k in env
        if k.upper().startswith(("ARM_", "AZURE_", "ACTIONS_ID_TOKEN", "TF_CLI_ARGS", "TF_VAR_"))
    ]
    assert leaked == ["AZURE_CONFIG_DIR"], leaked


def test_azure_cli_session_is_not_reachable(
    spy: _Spy, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AZURE_CONFIG_DIR", str(Path.home() / ".azure"))
    run_terraform(tmp_path, "validate")
    env = spy.calls[0][1]
    assert Path(env["AZURE_CONFIG_DIR"]) != Path.home() / ".azure"
    assert spy.azure_dir_listing[0] == [], (
        "o diretório de configuração do az deve estar vazio (sem sessão az login)"
    )
    assert not Path(env["AZURE_CONFIG_DIR"]).exists(), "o diretório temporário é removido ao final"


def test_test_subcommand_refuses_modules_with_tests_that_do_not_mock_the_provider(
    spy: _Spy, tmp_path: Path
) -> None:
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "real.tftest.hcl").write_text(
        'run "x" {\n  command = apply\n}\n', encoding="utf-8"
    )
    with pytest.raises(ValueError, match="mock_provider"):
        run_terraform(tmp_path, "test")
    assert spy.calls == []


def test_test_subcommand_runs_when_every_test_file_mocks_the_provider(
    spy: _Spy, tmp_path: Path
) -> None:
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "ok.tftest.hcl").write_text(
        'mock_provider "azurerm" {}\nrun "x" {\n  command = plan\n}\n', encoding="utf-8"
    )
    run_terraform(tmp_path, "test")
    assert len(spy.calls) == 1


def test_latest_installed_version_wins_numerically(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    for version in ("1.9.0", "1.17.2", "1.10.5"):
        folder = tmp_path / "tools" / "terraform" / version
        folder.mkdir(parents=True)
        (folder / "terraform.exe").write_text("", encoding="utf-8")
    monkeypatch.delenv("TERRAFORM_BIN", raising=False)
    monkeypatch.setattr(terraform_cli.shutil, "which", lambda _name: None)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    assert (
        terraform_cli.find_terraform()
        == tmp_path / "tools" / "terraform" / "1.17.2" / "terraform.exe"
    )


def test_environment_helper_keeps_the_rest_of_the_environment(spy: _Spy, tmp_path: Path) -> None:
    run_terraform(tmp_path, "validate")
    env = spy.calls[0][1]
    assert env.get("PATH") == os.environ.get("PATH")
