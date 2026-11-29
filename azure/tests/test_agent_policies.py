"""Task 01 / ac4: teste permanente das políticas do `agent-policies` para o Warehouse Azure.

Nasceu como bateria descartável na fase do harness. Os comandos ficam aqui, em arquivo, e nunca em comando
de shell do agente (o hook bloquearia o próprio texto).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from config.agent_policies.contract import AgentPoliciesContract
from config.agent_policies.matcher import match_command

CONTRACT_PATH = Path(__file__).resolve().parents[2] / "agent-policies.yaml"

# (comando, ação esperada, id do padrão esperado ou None quando allow)
CASES: list[tuple[str, str, str | None]] = [
    ("terraform apply", "ask", "apply"),
    ("terraform -chdir=azure/infra/warehouse apply -var-file=dsv.tfvars", "ask", "apply"),
    ("terraform apply -var-file=prd.tfvars", "deny", "apply-prd"),
    ("terraform apply -var=env=prd", "deny", "apply-prd"),
    ("terraform plan -var=env=prd", "allow", None),
    ("terraform validate", "allow", None),
    ("terraform destroy", "deny", "destroy"),
    ("terraform apply -destroy", "deny", "apply-destroy"),
    ("az synapse sql pool resume --name x", "deny", "synapse-pool-resume"),
    ("az synapse sql pool pause --name x", "ask", "synapse-pool-pause"),
    ("az synapse sql pool show --name x", "allow", None),
    ("az synapse sql pool delete -n x", "deny", "synapse-pool-delete"),
    ("az synapse workspace delete -n x", "deny", "synapse-pool-delete"),
    ("az datafactory pipeline create-run --name p", "deny", "adf-create-run"),
    ("az datafactory trigger start -n t", "deny", "adf-create-run"),
    ("az datafactory pipeline show -n p", "allow", None),
    (
        "az rest --method post --url https://m/x/sqlPools/p/resume?api-version=1",
        "deny",
        "rest-pool-control",
    ),
    ("az rest --method get --url https://m/x/sqlPools/p", "allow", None),
    ("databricks bundle deploy -p PRD", "deny", "prd-write"),
    ("databricks bundle validate -p PRD", "allow", None),
    ("databricks jobs list --profile PRD", "allow", None),
    ("databricks bundle deploy -p DEV", "allow", None),
    ("cd x && databricks jobs run-now --profile PRD", "deny", "prd-write"),
    ("az storage blob delete-batch -s landing", "ask", "storage-blob-delete"),
    ("az storage container delete -n landing", "deny", "storage-container-delete"),
    ("az group delete -n rg", "deny", "group-delete"),
    ("az storage blob list -c landing", "allow", None),
]

AZURE_WAREHOUSE_PATTERNS = {
    "apply",
    "apply-prd",
    "prd-write",
    "synapse-pool-resume",
    "synapse-pool-delete",
    "synapse-pool-pause",
    "adf-create-run",
    "group-delete",
    "storage-container-delete",
    "storage-blob-delete",
    "rest-pool-control",
}


@pytest.fixture(scope="module")
def contract() -> AgentPoliciesContract:
    return AgentPoliciesContract.load(CONTRACT_PATH)


@pytest.mark.parametrize(("command", "action", "pattern_id"), CASES)
def test_policy_matrix(
    contract: AgentPoliciesContract, command: str, action: str, pattern_id: str | None
) -> None:
    decision = match_command(command, contract)
    assert decision.action == action, decision.message
    assert decision.pattern_id == pattern_id


def test_every_azure_warehouse_pattern_is_exercised(contract: AgentPoliciesContract) -> None:
    exercised = {pid for _, _, pid in CASES if pid}
    missing = AZURE_WAREHOUSE_PATTERNS - exercised
    assert not missing, f"padrões sem caso de teste: {sorted(missing)}"


def test_contract_loads_and_azure_family_is_core(contract: AgentPoliciesContract) -> None:
    family_ids = {f.id for f in contract.active_families(None)}
    assert "azure-cli" in family_ids
