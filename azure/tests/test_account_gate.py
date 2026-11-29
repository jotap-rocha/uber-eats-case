"""Task 17: gate de abertura da conta Azure.

Os testes leves provam que o checklist é verificável e que o orçamento fecha dentro do teto, com a reserva intocada.
`test_checklist_all_checked` é o portão em si: marker `account_gate`, fora do `pytest -q` padrão porque só passa
quando o usuário concluir os itens dele e os projetos azure-lakehouse e azure-kappa estiverem prontos.
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from warehouse_tools.account_gate import (
    GATE_DIR,
    REPO_ROOT,
    REQUIRED_COVERAGE,
    budget_lines,
    budget_total,
    load_yaml,
    open_items,
    reserve_usd,
)

KINDS = {"decisao_usuario", "conta", "codigo_sem_conta", "outros_projetos"}
DOC = REPO_ROOT / "azure" / "docs" / "GATE_DE_ABERTURA_DA_CONTA.md"


def test_checklist_is_verifiable() -> None:
    items = load_yaml("checklist.yaml")["items"]
    ids = [i["id"] for i in items]
    assert len(ids) == len(set(ids)), "ids repetidos"
    for item in items:
        assert item["kind"] in KINDS, item["id"]
        assert item["text"].strip(), item["id"]
        if item["checked"]:
            ref = item.get("evidence")
            assert ref and (REPO_ROOT / ref).exists(), (
                f"{item['id']}: marcado sem evidência existente"
            )
        if item["kind"] in {"decisao_usuario", "conta", "outros_projetos"} and item["checked"]:
            assert item.get("evidence") or item.get("decided_at"), item["id"]
    assert {"azure_lakehouse_pronto", "azure_kappa_pronto"} <= set(ids)


def test_account_is_not_opened_by_the_checklist() -> None:
    header = (GATE_DIR / "checklist.yaml").read_text(encoding="utf-8")
    assert "Nada aqui abre a conta" in header


def test_budget_table() -> None:
    budget = load_yaml("orcamento.yaml")
    lines = {ln.id: ln for ln in budget_lines(budget)}
    assert REQUIRED_COVERAGE <= set(lines), "faltam itens obrigatórios no orçamento"
    assert all(ln.cost_usd > 0 for ln in lines.values())
    total = budget_total(budget)
    cap = Decimal(str(budget["cap_usd"]))
    assert total <= cap, f"orçamento {total} acima do teto {cap}"
    assert budget["region"] == "eastus2"


def test_reserve_is_untouched() -> None:
    budget = load_yaml("orcamento.yaml")
    credit = Decimal(str(budget["credit_usd"]))
    cap = Decimal(str(budget["cap_usd"]))
    # O teto do Warehouse (e, com folga, o gasto previsto) cabe no que sobra depois da reserva de 25%.
    assert cap <= credit - reserve_usd(budget)
    assert budget_total(budget) <= cap


def test_budget_doc_matches_the_data() -> None:
    budget = load_yaml("orcamento.yaml")
    text = DOC.read_text(encoding="utf-8")
    total = f"{budget_total(budget):.2f}".replace(".", ",")
    assert f"US$ {total}" in text, "o total do documento diverge do orcamento.yaml"
    for ln in budget_lines(budget):
        assert ln.label in text, ln.id


@pytest.mark.account_gate
def test_checklist_all_checked() -> None:
    pendentes = open_items(load_yaml("checklist.yaml"))
    assert not pendentes, f"itens abertos: {', '.join(pendentes)}"
