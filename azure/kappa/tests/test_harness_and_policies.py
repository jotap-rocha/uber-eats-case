"""Task 01 (azure-kappa): validação do harness, rule, cliente-operacao e freios confluent-cli."""

from __future__ import annotations

from pathlib import Path

import pytest

from config.agent_policies.contract import AgentPoliciesContract
from config.agent_policies.matcher import match_command

REPO_ROOT = Path(__file__).resolve().parents[3]
CONTRACT_PATH = REPO_ROOT / "agent-policies.yaml"

CONFLUENT_CASES: list[tuple[str, str, str | None]] = [
    ("confluent flink statement create --sql 'SELECT 1'", "ask", "flink-statement-dispatch"),
    ("confluent flink statement start stmt-1", "ask", "flink-statement-dispatch"),
    ("confluent flink statement stop stmt-1", "allow", None),
    ("confluent flink statement list", "allow", None),
    ("confluent kafka cluster create kappa-basic --cloud azure", "ask", "kafka-cluster-lifecycle"),
    ("confluent kafka cluster delete lkc-123", "ask", "kafka-cluster-lifecycle"),
    ("confluent kafka cluster list", "allow", None),
    ("confluent flink compute-pool create pool-1 --cloud azure", "ask", "flink-compute-pool-lifecycle"),
    ("confluent flink compute-pool delete lfcp-1", "ask", "flink-compute-pool-lifecycle"),
    ("confluent flink compute-pool list", "allow", None),
]


@pytest.fixture(scope="module")
def contract() -> AgentPoliciesContract:
    return AgentPoliciesContract.load(CONTRACT_PATH)


@pytest.mark.parametrize(("command", "action", "pattern_id"), CONFLUENT_CASES)
def test_confluent_policy_matrix(
    contract: AgentPoliciesContract, command: str, action: str, pattern_id: str | None
) -> None:
    decision = match_command(command, contract)
    assert decision.action == action, decision.message
    assert decision.pattern_id == pattern_id


def test_confluent_family_is_core(contract: AgentPoliciesContract) -> None:
    family_ids = {f.id for f in contract.active_families(None)}
    assert "confluent-cli" in family_ids


def test_azure_kappa_rules_exist_both_sides() -> None:
    claude_rule = (REPO_ROOT / ".claude/rules/azure-kappa.md").read_text(encoding="utf-8")
    cursor_rule = (REPO_ROOT / ".cursor/rules/azure-kappa.mdc").read_text(encoding="utf-8")
    for text in (claude_rule, cursor_rule):
        assert "ubereats" in text
        assert "30" in text
        assert "STOP" in text
        assert "Azure Marketplace" in text


def test_cliente_operacao_updated_both_sides() -> None:
    for rel in (
        ".claude/agents/domain/cliente-operacao.md",
        ".cursor/agents/domain/cliente-operacao.md",
    ):
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "Confluent Cloud" in text
        assert "ADR 025" in text
        assert "pedidos perdidos" in text
