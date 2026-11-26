"""Task 15 / ac2: pedido antigo não muda de valor depois de mudança de produto ou restaurante (SCD2, RN-32).

O item guarda nome e preço da compra; a dimensão ganha uma versão nova; o fato continua apontando para a versão que valia
quando o pedido foi feito. Gate pesado (`pytest -m sqlserver`).
"""

from __future__ import annotations

from decimal import Decimal

import pymssql
import pytest
from dw_support import Scenario, estado_limpo, rows, scalar, world  # noqa: F401

pytestmark = [pytest.mark.sqlserver, pytest.mark.usefixtures("estado_limpo")]

DEPOIS = "2026-11-15T10:00:00.000000000Z"


def _montar(conn: pymssql.Connection) -> None:
    origin: dict = {}
    s1 = Scenario(conn, origin)
    world(s1)  # pedido de 2026-11-10, produto a 10,00
    s1.load_and_run()
    s2 = Scenario(conn, origin)
    s2.change("products", {"product_id": 21}, cdc_ts=DEPOIS, price=12.0, name="PRODUTO-NOVO")
    s2.change("restaurants", {"restaurant_id": 11}, cdc_ts=DEPOIS, name="RESTAURANTE-NOVO")
    s2.load_and_run()


def test_item_do_pedido_antigo_guarda_nome_e_preco_da_compra(ctl_conn: pymssql.Connection) -> None:
    _montar(ctl_conn)

    # a mudança do produto realmente entrou (senão o teste passaria sem provar nada)
    atual = scalar(ctl_conn, "SELECT price FROM dw.dim_product WHERE is_current = 1")
    assert atual == Decimal("12.00")

    itens = rows(
        ctl_conn,
        "SELECT line_number, product_name, unit_price, quantity, total_amount FROM dw.fact_order_item "
        "ORDER BY line_number",
    )
    assert itens == [
        (1, "PRODUTO-SENTINELA", Decimal("10.00"), 2, Decimal("20.00")),
        (2, "PRODUTO-SENTINELA", Decimal("5.00"), 1, Decimal("5.00")),
    ]
    assert scalar(ctl_conn, "SELECT total_amount FROM dw.fact_payment") == Decimal("35.00")


def test_dimensao_de_produto_ganha_versao_e_o_fato_aponta_para_a_antiga(
    ctl_conn: pymssql.Connection,
) -> None:
    _montar(ctl_conn)

    versoes = rows(
        ctl_conn,
        "SELECT product_key, price, name, is_current FROM dw.dim_product ORDER BY valid_from",
    )
    assert [(v[1], v[2], v[3]) for v in versoes] == [
        (Decimal("10.00"), "PRODUTO-SENTINELA", False),
        (Decimal("12.00"), "PRODUTO-NOVO", True),
    ]
    chave_antiga = versoes[0][0]
    chaves_do_fato = {r[0] for r in rows(ctl_conn, "SELECT product_key FROM dw.fact_order_item")}
    assert chaves_do_fato == {chave_antiga}


def test_dimensao_de_restaurante_ganha_versao_e_o_atendimento_aponta_para_a_antiga(
    ctl_conn: pymssql.Connection,
) -> None:
    _montar(ctl_conn)

    versoes = rows(
        ctl_conn, "SELECT restaurant_key, name FROM dw.dim_restaurant ORDER BY valid_from"
    )
    assert [v[1] for v in versoes] == ["RESTAURANTE-SENTINELA", "RESTAURANTE-NOVO"]
    assert scalar(ctl_conn, "SELECT restaurant_key FROM dw.fact_restaurant_order") == versoes[0][0]
    assert scalar(ctl_conn, "SELECT restaurant_key FROM dw.fact_restaurant_payout") == versoes[0][0]


def test_primeira_versao_vale_desde_sempre_e_a_corrente_nao_tem_fim(
    ctl_conn: pymssql.Connection,
) -> None:
    _montar(ctl_conn)

    antiga, atual = rows(
        ctl_conn, "SELECT valid_from, valid_to FROM dw.dim_product ORDER BY valid_from"
    )
    assert antiga[0].year == 1900  # o instante do snapshot do CDC não é o da vigência no negócio
    assert antiga[1] == atual[0]  # a antiga termina onde a nova começa
    assert atual[1] is None
