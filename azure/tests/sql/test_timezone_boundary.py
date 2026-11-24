"""Task 15 / ac5: fronteira de fuso: o dia de negócio é o de Brasília (`E. South America Standard Time`).

Um pedido às 01:30 UTC cai no dia anterior em Brasília; perto da meia-noite de Brasília o dia vira no horário certo.
Os `timestamp` da origem chegam sem fuso e são hora de Brasília (premissa da task 10); o `dw` guarda o instante em UTC e o
`date_key` do dia de Brasília. Gate pesado (`pytest -m sqlserver`).
"""

from __future__ import annotations

from datetime import datetime

import pymssql
import pytest
from dw_support import Scenario, estado_limpo, rows, world  # noqa: F401

pytestmark = [pytest.mark.sqlserver, pytest.mark.usefixtures("estado_limpo")]

CASOS = [
    # (hora local de Brasília na origem, instante UTC esperado, dia de Brasília esperado)
    (
        "2026-11-10T22:30:00.000000",
        datetime(2026, 11, 11, 1, 30, 0),
        20261110,
    ),  # 01:30 UTC = 22:30 do dia anterior
    (
        "2026-11-10T23:59:59.000000",
        datetime(2026, 11, 11, 2, 59, 59),
        20261110,
    ),  # último segundo do dia
    (
        "2026-11-11T00:00:00.000000",
        datetime(2026, 11, 11, 3, 0, 0),
        20261111,
    ),  # meia-noite de Brasília
    ("2026-11-10T00:00:00.000000", datetime(2026, 11, 10, 3, 0, 0), 20261110),
]


@pytest.mark.parametrize(("local", "utc", "dia"), CASOS)
def test_dia_de_brasilia_na_fronteira(
    ctl_conn: pymssql.Connection, local: str, utc: datetime, dia: int
) -> None:
    s = Scenario(ctl_conn)
    world(s, placed=local)
    s.load_and_run()

    (paid_utc, date_key) = rows(ctl_conn, "SELECT paid_at_utc, date_key FROM dw.fact_payment")[0]
    assert paid_utc == utc
    assert date_key == dia
    # o pedido, os repasses e a gorjeta usam o mesmo dia
    outros = rows(
        ctl_conn,
        "SELECT date_key FROM dw.fact_order UNION SELECT date_key FROM dw.fact_restaurant_payout "
        "UNION SELECT date_key FROM dw.fact_tip",
    )
    assert {r[0] for r in outros} == {dia}


def test_o_dia_do_utc_e_o_de_brasilia_diferem_na_madrugada(ctl_conn: pymssql.Connection) -> None:
    """Guarda contra o erro clássico: agrupar pelo dia do UTC (11) em vez do de Brasília (10)."""
    s = Scenario(ctl_conn)
    world(s, placed="2026-11-10T22:30:00.000000")
    s.load_and_run()

    dia_utc = rows(
        ctl_conn,
        "SELECT CONVERT(INT, CONVERT(CHAR(8), CAST(paid_at_utc AS DATE), 112)) FROM dw.fact_payment",
    )[0][0]
    dia_br = rows(ctl_conn, "SELECT date_key FROM dw.fact_payment")[0][0]
    assert (dia_utc, dia_br) == (20261111, 20261110)
