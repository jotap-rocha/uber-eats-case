"""Testes da Task 04 (azure-lakehouse): documento de mapeamento Azure e inventário.

Cobre ac1 (todas as linhas da tabela de mapeamento da ADR 023 + revisão da ADR 024),
ac2 (inventário separando o que é próprio do Lakehouse do que é compartilhado / produção local,
com a regra 'nunca apagar sem confirmação') e ac3 (o que não é exercitado).
"""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DOC_PATH = REPO_ROOT / "azure" / "docs" / "MAPEAMENTO_AZURE_E_INVENTARIO_LAKEHOUSE.md"


def _doc_text() -> str:
    assert DOC_PATH.is_file(), f"documento de mapeamento ausente: {DOC_PATH}"
    return DOC_PATH.read_text(encoding="utf-8")


def test_mapping_covers_adr023_rows() -> None:
    """ac1: cobre todas as linhas da tabela de mapeamento da ADR 023 e a revisão da ADR 024."""
    text = _doc_text()
    lower = text.lower()
    for term in (
        "adls gen2",
        "azure databricks serverless",
        "databricks free edition",
        "external location",
        "identidade gerenciada",
        "terraform",
        "budget do azure",
        "adr 023",
        "adr 024",
        "destination-databricks",
        "airbyte_internal",
    ):
        assert term in lower, f"termo obrigatório de mapeamento ausente: {term}"


def test_inventory_separates_owned_from_shared() -> None:
    """ac2: separa ativos próprios do Lakehouse dos compartilhados/produção local ('nunca apagar sem confirmação')."""
    text = _doc_text()
    lower = text.lower()

    assert "próprio do lakehouse" in lower or "ativos do lakehouse" in lower
    assert "compartilhado" in lower and "produção local" in lower
    assert "nunca apagar sem confirmação" in lower

    # Ativos do Lakehouse
    for owned in (
        "uber_eats_tst",
        "uber_eats",
        "dst-databricks-lakehouse",
        "lakehouse-landing",
        "lakehouse_run",
    ):
        assert owned in lower, f"ativo próprio do Lakehouse ausente no inventário: {owned}"

    # Ativos compartilhados / produção local
    for shared in (
        "minio-ubereats",
        "minio_data",
        "uber-eats",
        "postgres-ubereats",
        "mongo-ubereats",
    ):
        assert shared in lower, f"ativo de produção local ausente no inventário: {shared}"


def test_documents_what_is_not_exercised() -> None:
    """ac3: declara explicitamente o que não é exercitado na execução do portfólio."""
    lower = _doc_text().lower()
    assert "não é exercitado" in lower or "nao e exercitado" in lower
    for not_exercised in (
        "identidade gerenciada",
        "terraform do workspace",
        "cota de vcpu",
        "budget do azure",
    ):
        assert not_exercised in lower, f"item não exercitado ausente: {not_exercised}"
