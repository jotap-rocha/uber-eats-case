"""Gate de abertura da conta Azure (task 17): checklist e orçamento lidos de `azure/gate/*.yaml`.

Só leitura e cálculo: nada aqui fala com a Azure nem abre a conta. A abertura é decisão do usuário (ac4).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]
GATE_DIR = REPO_ROOT / "azure" / "gate"

# Cada tipo de linha usa um preço unitário e um fator para o consumo mensal (GB -> TB).
_TB = Decimal(1024)
_PRICE_OF = {
    "pool_hours": ("dw100c_hour", Decimal(1)),
    "synapse_storage_gb_month": ("synapse_storage_tb_month", Decimal(1) / _TB),
    "adls_gb_month": ("adls_hot_gb_month", Decimal(1)),
    "adf_runs_1k": ("adf_orchestration_1k_runs", Decimal(1)),
    "adf_external_hours": ("adf_external_activity_hour", Decimal(1)),
    "adf_inactive_months": ("adf_inactive_pipeline_month", Decimal(1)),
}
REQUIRED_COVERAGE = {
    "teste_do_synapse",
    "depuracao",
    "cargas",
    "armazenamento_pool",
    "restore_points",
    "adls",
    "adf_runs",
}


@dataclass(frozen=True)
class BudgetLine:
    id: str
    label: str
    cost_usd: Decimal


def _money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def load_yaml(name: str) -> dict[str, Any]:
    return yaml.safe_load((GATE_DIR / name).read_text(encoding="utf-8"))


def budget_lines(budget: dict[str, Any]) -> list[BudgetLine]:
    prices = {k: Decimal(str(v)) for k, v in budget["unit_prices"].items()}
    out: list[BudgetLine] = []
    for line in budget["lines"]:
        price_key, factor = _PRICE_OF[line["kind"]]
        cost = Decimal(str(line["quantity"])) * factor * prices[price_key]
        out.append(BudgetLine(line["id"], line["label"], _money(cost)))
    return out


def budget_total(budget: dict[str, Any]) -> Decimal:
    return sum((ln.cost_usd for ln in budget_lines(budget)), Decimal("0.00"))


def reserve_usd(budget: dict[str, Any]) -> Decimal:
    return _money(Decimal(str(budget["credit_usd"])) * Decimal(str(budget["reserve_fraction"])))


def open_items(checklist: dict[str, Any]) -> list[str]:
    return [i["id"] for i in checklist["items"] if not i["checked"]]
