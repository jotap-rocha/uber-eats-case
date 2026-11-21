"""Task 05: estado do pool do Synapse (somente leitura) e pausa de emergência documentada (US 71).

Tudo com saída simulada do `az`: nenhuma chamada real à Azure (a leitura real só existe com a conta, task 18).
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest
from warehouse_tools import pool_state
from warehouse_tools.pool_state import (
    PoolState,
    build_evidence,
    build_show_command,
    parse_pool_state,
    read_pool_state,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
EMERGENCY_DOC = REPO_ROOT / "azure" / "docs" / "PAUSA_DE_EMERGENCIA.md"
SKILL = REPO_ROOT / ".claude" / "skills" / "azure-warehouse-encerrar-sessao" / "SKILL.md"
FAKE_SUBSCRIPTION = "11111111-2222-3333-4444-555555555555"
GUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")


def _az_show(status: str) -> str:
    """Saída parecida com a do `az synapse sql pool show`, com IDs que NÃO podem vazar para a evidência."""
    return json.dumps(
        {
            "name": "poolreal",
            "status": status,
            "id": f"/subscriptions/{FAKE_SUBSCRIPTION}/resourceGroups/rg-real/providers/x/pool/poolreal",
            "sku": {"name": "DW100c"},
        }
    )


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("Online", PoolState.ONLINE),
        ("Paused", PoolState.PAUSED),
        ("Pausing", PoolState.PAUSING),
        ("Resuming", PoolState.RESUMING),
        ("ONLINE", PoolState.ONLINE),
        ("paused", PoolState.PAUSED),
    ],
)
def test_parses_states(status: str, expected: PoolState) -> None:
    assert parse_pool_state(_az_show(status)) is expected


@pytest.mark.parametrize(
    "output",
    ["", "não é json", "[]", json.dumps({"name": "x"}), json.dumps({"status": "Dormindo"}), "null"],
)
def test_unexpected_output_is_unknown_never_assumed_paused(output: str) -> None:
    assert parse_pool_state(output) is PoolState.UNKNOWN


def test_never_mutates() -> None:
    """O utilitário só lê: o único comando enviado ao `az` é `show`."""
    sent: list[list[str]] = []

    def runner(command: list[str]) -> str:
        sent.append(command)
        return _az_show("Online")

    read_pool_state(workspace="ws", pool="pool", resource_group="rg", runner=runner)
    assert len(sent) == 1
    command = sent[0]
    assert command[:5] == ["az", "synapse", "sql", "pool", "show"]
    for verb in ("pause", "resume", "delete", "update", "scale"):
        assert verb not in command


def test_show_command_has_only_the_expected_verb() -> None:
    command = build_show_command(workspace="ws", pool="pool", resource_group="rg")
    assert command[:5] == ["az", "synapse", "sql", "pool", "show"]
    assert "--output" in command and "json" in command


@pytest.mark.parametrize(
    "error",
    [
        subprocess.CalledProcessError(
            2, ["az", "synapse", "sql", "pool", "show", "--name", "poolreal"]
        ),
        FileNotFoundError("az"),
        subprocess.TimeoutExpired(["az", "--name", "poolreal"], 120),
    ],
)
def test_runner_failure_is_unknown_and_leaks_no_names(
    error: Exception, capsys: pytest.CaptureFixture[str]
) -> None:
    def runner(command: list[str]) -> str:
        raise error

    code = pool_state.main(
        [
            "--env",
            "dsv",
            "--workspace",
            "wsreal",
            "--pool",
            "poolreal",
            "--resource-group",
            "rg-real",
        ],
        runner=runner,
    )
    captured = capsys.readouterr()
    assert json.loads(captured.out)["state"] == "Unknown"
    assert code == 1
    for secret in ("wsreal", "poolreal", "rg-real"):
        assert secret not in captured.out + captured.err


@pytest.mark.parametrize("state", [PoolState.RESUMING, PoolState.PAUSING, PoolState.UNKNOWN])
@pytest.mark.parametrize("in_load", [True, False])
def test_transitional_or_unknown_states_always_need_attention(
    state: PoolState, in_load: bool
) -> None:
    """Decisão: pool subindo, descendo ou incerto sempre avisa o usuário, mesmo durante uma carga."""
    assert build_evidence(state, env="dsv", in_load=in_load, at="t")["needs_attention"] is True


def test_module_never_builds_a_mutating_command() -> None:
    source = (REPO_ROOT / "azure" / "src" / "warehouse_tools" / "pool_state.py").read_text(
        encoding="utf-8"
    )
    code_only = "\n".join(
        line for line in source.splitlines() if not line.strip().startswith(("#", '"""'))
    )
    assert not re.search(r'"(pause|resume|delete)"', code_only)


def test_evidence_has_no_ids() -> None:
    evidence = build_evidence(
        parse_pool_state(_az_show("Online")), env="dsv", in_load=False, at="2026-11-21T10:00:00Z"
    )
    text = json.dumps(evidence)
    assert FAKE_SUBSCRIPTION not in text
    assert "rg-real" not in text and "poolreal" not in text
    assert not GUID.search(text)
    assert evidence["state"] == "Online"
    assert evidence["env"] == "dsv"


@pytest.mark.parametrize(
    ("state", "in_load", "needs_attention"),
    [
        (PoolState.PAUSED, False, False),
        (PoolState.ONLINE, False, True),  # ligado fora de uma carga: custo continua
        (PoolState.ONLINE, True, False),
        (PoolState.RESUMING, False, True),
        (PoolState.PAUSING, False, True),
        (PoolState.UNKNOWN, False, True),  # na dúvida, avisa o usuário
    ],
)
def test_needs_attention_flag(state: PoolState, in_load: bool, needs_attention: bool) -> None:
    evidence = build_evidence(state, env="dsv", in_load=in_load, at="2026-11-21T10:00:00Z")
    assert evidence["needs_attention"] is needs_attention


def test_cli_prints_evidence_and_exit_code_signals_attention(
    capsys: pytest.CaptureFixture[str],
) -> None:
    runner = lambda command: _az_show("Online")
    code = pool_state.main(
        ["--env", "dsv", "--workspace", "ws", "--pool", "pool", "--resource-group", "rg"],
        runner=runner,
    )
    out = json.loads(capsys.readouterr().out)
    assert out["state"] == "Online" and out["needs_attention"] is True
    assert code == 1, "pool ligado fora de carga deve sair com código 1 (checagem de fim de sessão)"


def test_emergency_doc_has_the_pause_command_with_placeholders_only() -> None:
    text = EMERGENCY_DOC.read_text(encoding="utf-8")
    assert "az synapse sql pool pause" in text
    assert "<pool>" in text and "<workspace>" in text and "<resource-group>" in text
    assert not GUID.search(text), "a doc não pode conter ID real de assinatura/tenant"
    assert "az synapse sql pool show" in text, "a doc também ensina a confirmar o estado"
    assert "usuário" in text.lower(), "a doc deixa claro que quem executa é o usuário"


def test_skill_points_to_the_emergency_doc() -> None:
    skill = SKILL.read_text(encoding="utf-8")
    assert "PAUSA_DE_EMERGENCIA.md" in skill
