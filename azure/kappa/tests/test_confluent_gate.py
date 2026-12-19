"""Task 07 (azure-kappa): validação do gate de abertura da conta Confluent Cloud."""

from __future__ import annotations

from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]
CHECKLIST_PATH = REPO_ROOT / "azure/kappa/gate/checklist.yaml"
GATE_DOC_PATH = REPO_ROOT / "azure/docs/GATE_CONTA_CONFLUENT.md"


def test_checklist_structure_and_finops_bounds() -> None:
    data = yaml.safe_load(CHECKLIST_PATH.read_text(encoding="utf-8"))
    assert data["trial_credit_usd"] == 400.0
    assert data["estimated_cost_usd"] < data["trial_credit_usd"] * 0.25
    assert 5 <= data["flink_max_cfu"] <= 10
    assert data["teardown_day_limit"] <= 25

    items = data["items"]
    etapa_a = [i for i in items if i["category"] == "codigo_sem_conta"]
    assert len(etapa_a) == 6
    assert all(i["checked"] is True for i in etapa_a)

    user_items = [i for i in items if i["category"] == "decisao_usuario"]
    assert len(user_items) >= 3
    assert all(i["checked"] is False for i in user_items), "decisões do usuário devem permanecer abertas até a Etapa B"


def test_gate_doc_mentions_independent_trial_and_day_25() -> None:
    text = GATE_DOC_PATH.read_text(encoding="utf-8")
    assert "confluent.io" in text
    assert "Azure Marketplace" in text
    assert "Dia 25" in text
