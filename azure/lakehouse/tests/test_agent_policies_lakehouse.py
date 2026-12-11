"""Task 02 do azure-lakehouse: o freio mecânico não deixa o agente disparar a carga sozinho.

Os comandos ficam aqui, em arquivo, e nunca em comando de shell do agente (o hook bloquearia o
próprio texto: o matcher faz busca no comando inteiro).
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from config.agent_policies.contract import AgentPoliciesContract
from config.agent_policies.matcher import match_command

REPO_ROOT = Path(__file__).resolve().parents[3]
CONTRACT_PATH = REPO_ROOT / "agent-policies.yaml"

DISPATCH = [
    "databricks bundle run lakehouse_run -t dsv",
    "databricks bundle run -t dsv lakehouse_run --profile DEV",
    "databricks jobs run-now 123 --profile DEV",
    "databricks pipelines start-update abc-123 --profile DEV",
    "cd azure/lakehouse && databricks bundle run lakehouse_run",
]
READ = [
    "databricks bundle validate -t dsv",
    "databricks bundle validate -t prd --profile PRD",
    "databricks jobs list --profile DEV",
    "databricks jobs get 123 --profile PRD",
    "databricks pipelines get abc-123 --profile DEV",
    "databricks pipelines list-updates abc-123",
]
PRD_WRITE = [
    "databricks bundle deploy -p PRD",
    "databricks bundle run lakehouse_run --profile PRD",
    "databricks jobs run-now 123 --profile PRD",
    "databricks pipelines start-update abc --profile PRD",
]


@pytest.fixture(scope="module")
def contract() -> AgentPoliciesContract:
    return AgentPoliciesContract.load(CONTRACT_PATH)


@pytest.mark.parametrize("command", DISPATCH)
def test_dispatch_commands_ask(contract: AgentPoliciesContract, command: str) -> None:
    decision = match_command(command, contract)
    assert decision.action == "ask", f"{command!r} -> {decision.action} ({decision.message})"
    assert decision.pattern_id == "job-dispatch"


@pytest.mark.parametrize("command", READ)
def test_read_commands_are_free(contract: AgentPoliciesContract, command: str) -> None:
    decision = match_command(command, contract)
    assert decision.action == "allow", f"{command!r} -> {decision.action} ({decision.message})"


@pytest.mark.parametrize("command", PRD_WRITE)
def test_prd_write_still_denied(contract: AgentPoliciesContract, command: str) -> None:
    decision = match_command(command, contract)
    assert decision.action == "deny", f"{command!r} -> {decision.action}"
    assert decision.pattern_id == "prd-write"


def test_policies_check_green() -> None:
    check = subprocess.run(
        [sys.executable, "-m", "config.agent_policies", "check"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert check.returncode == 0, check.stdout + check.stderr

    gen = subprocess.run(
        [sys.executable, "-m", "config.agent_policies", "generate", "--dry-run"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert gen.returncode == 0, gen.stderr
    generated = set(json.loads(gen.stdout)["claude_deny"])
    settings = json.loads((REPO_ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    existing = set(settings["permissions"]["deny"])
    assert existing <= generated, f"entradas do settings.json que o generate perderia: {existing - generated}"
