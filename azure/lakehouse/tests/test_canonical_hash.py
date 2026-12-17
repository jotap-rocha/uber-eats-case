"""Teste da Task 17 (ac2): hash canônico independente de ordem de linhas e colunas voláteis."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from azure.lakehouse.src.canonical_hash import canonical_table_hash


def test_hash_independent_of_row_order_and_volatile_columns() -> None:
    """ac2: mesma tabela em ordens diferentes e com timestamps voláteis distintos gera o mesmo hash."""
    run1 = [
        {
            "restaurant_order_id": 10,
            "valor_itens": Decimal("45.50"),
            "causa": "falta_de_estoque",
            "terminal_at": datetime(2026, 6, 1, 12, 30, 0),
            "_processed_at": datetime(2026, 12, 8, 10, 0, 0),
            "_ingested_at": datetime(2026, 12, 8, 9, 0, 0),
        },
        {
            "restaurant_order_id": 20,
            "valor_itens": Decimal("100.00"),
            "causa": None,
            "terminal_at": datetime(2026, 6, 1, 13, 0, 0),
            "_processed_at": datetime(2026, 12, 8, 10, 0, 1),
            "_ingested_at": datetime(2026, 12, 8, 9, 0, 1),
        },
    ]
    run2 = [
        {
            "restaurant_order_id": 20,
            "valor_itens": Decimal("100.0"),
            "causa": None,
            "terminal_at": datetime(2026, 6, 1, 13, 0, 0),
            "_processed_at": datetime(2026, 12, 9, 18, 45, 0),
            "_ingested_at": datetime(2026, 12, 9, 18, 0, 0),
        },
        {
            "restaurant_order_id": 10,
            "valor_itens": Decimal("45.500"),
            "causa": "falta_de_estoque",
            "terminal_at": datetime(2026, 6, 1, 12, 30, 0),
            "_processed_at": datetime(2026, 12, 9, 18, 45, 5),
            "_ingested_at": datetime(2026, 12, 9, 18, 0, 5),
        },
    ]

    h1 = canonical_table_hash(run1)
    h2 = canonical_table_hash(run2)
    assert h1 == h2 and len(h1) == 64

    # Alterar um valor de negócio deve mudar o hash
    run3 = [dict(r) for r in run2]
    run3[0]["valor_itens"] = Decimal("100.01")
    assert canonical_table_hash(run3) != h1
