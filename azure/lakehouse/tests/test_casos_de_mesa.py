"""Testes da Task 06 (azure-lakehouse): casos de mesa independentes da referência.

Cobre ac1 (10 a 20 casos com todas as categorias obrigatórias), ac2 (eventos brutos e esperado
escrito à mão, marcado como `manual`, sem derivação do SQL do pipeline) e ac3 (nenhum
`customer_id` nem dado de pessoa).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]
CASES_PATH = REPO_ROOT / "azure" / "lakehouse" / "cases" / "casos_de_mesa.yaml"

REQUIRED_CATEGORIES: frozenset[str] = frozenset(
    {
        "cascata_rn34",
        "ruptura_com_comprometido",
        "borda_janela_inicio",
        "borda_janela_fim",
        "entrega_falhada",
        "causa_sorteada",
        "instante_borda_status",
    }
)

FORBIDDEN_KEYS: frozenset[str] = frozenset(
    {
        "customer_id",
        "driver_id",
        "email",
        "first_name",
        "last_name",
        "phone_number",
        "dropoff_address",
        "dropoff_latitude",
        "dropoff_longitude",
        "cnpj",
        "license_plate",
        "license_number",
    }
)

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def _load_cases() -> dict[str, Any]:
    assert CASES_PATH.is_file(), f"arquivo de casos de mesa ausente: {CASES_PATH}"
    data = yaml.safe_load(CASES_PATH.read_text(encoding="utf-8"))
    assert isinstance(data, dict), "casos_de_mesa.yaml deve ser um mapeamento YAML"
    assert isinstance(data.get("casos"), list), "chave `casos` deve ser uma lista"
    return data


def _walk_keys_and_values(obj: Any, keys: set[str], strings: list[str]) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            keys.add(str(k).strip().lower())
            _walk_keys_and_values(v, keys, strings)
    elif isinstance(obj, list):
        for item in obj:
            _walk_keys_and_values(item, keys, strings)
    elif isinstance(obj, str):
        strings.append(obj)


def test_required_categories_present() -> None:
    """ac1: 10 a 20 casos e todas as categorias obrigatórias presentes."""
    data = _load_cases()
    casos = data["casos"]
    assert 10 <= len(casos) <= 20, f"esperado entre 10 e 20 casos, obteve {len(casos)}"

    case_ids = [c["case_id"] for c in casos]
    assert len(case_ids) == len(set(case_ids)), "case_id duplicado nos casos de mesa"

    ro_ids = [c["restaurant_order_id"] for c in casos]
    assert len(ro_ids) == len(set(ro_ids)), "restaurant_order_id duplicado nos casos de mesa"

    present: set[str] = set()
    for caso in casos:
        cats = caso.get("categorias")
        assert isinstance(cats, list) and cats, f"caso {caso['case_id']} sem categorias"
        present.update(str(c) for c in cats)

    missing = REQUIRED_CATEGORIES - present
    assert not missing, f"categorias obrigatórias ausentes: {sorted(missing)}"


def test_expected_is_manual_not_derived() -> None:
    """ac2: cada caso traz eventos brutos e esperado escrito à mão (`manual`), não derivado do SQL."""
    data = _load_cases()
    assert data.get("origem_esperado") == "manual"
    assert data.get("derivado_do_sql") is False

    for caso in data["casos"]:
        cid = caso["case_id"]
        assert caso.get("origem_esperado") == "manual", f"{cid}: origem_esperado != 'manual'"
        assert caso.get("derivado_do_sql") is False, f"{cid}: derivado_do_sql deve ser false"

        eventos = caso.get("eventos_brutos")
        assert isinstance(eventos, dict), f"{cid}: eventos_brutos ausente"
        assert isinstance(eventos.get("transicoes"), list) and eventos["transicoes"], (
            f"{cid}: eventos_brutos.transicoes vazio"
        )
        assert isinstance(eventos.get("itens"), list) and eventos["itens"], (
            f"{cid}: eventos_brutos.itens vazio"
        )

        esperado = caso.get("esperado")
        assert isinstance(esperado, dict), f"{cid}: esperado ausente"
        for field in (
            "encerrado",
            "perdido",
            "valor_itens",
            "causa",
            "responsavel",
            "controlavel",
            "posicao_janela",
        ):
            assert field in esperado, f"{cid}: campo esperado.{field} ausente"

        justificativa = caso.get("justificativa_manual")
        assert isinstance(justificativa, str) and len(justificativa.strip()) >= 20, (
            f"{cid}: justificativa_manual ausente ou curta demais"
        )


def test_no_personal_data() -> None:
    """ac3: nenhum caso contém customer_id nem dado de pessoa."""
    assert CASES_PATH.is_file(), f"arquivo de casos de mesa ausente: {CASES_PATH}"
    raw_text = CASES_PATH.read_text(encoding="utf-8")
    assert "customer_id" not in raw_text.lower(), "customer_id encontrado em casos_de_mesa.yaml"
    assert not EMAIL_RE.search(raw_text), "e-mail encontrado em casos_de_mesa.yaml"

    data = yaml.safe_load(raw_text)
    keys: set[str] = set()
    strings: list[str] = []
    _walk_keys_and_values(data, keys, strings)
    leaked = FORBIDDEN_KEYS.intersection(keys)
    assert not leaked, f"chaves proibidas encontradas em casos_de_mesa.yaml: {sorted(leaked)}"
