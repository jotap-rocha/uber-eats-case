"""Task 16: executa a matriz do veredito no banco local e grava a evidência (só agregados).

Cenário sintético com números conhecidos (`world` + um estorno de incidente + um estorno de atendimento). Cada consulta de
`azure/matrix/queries.sql` roda com tolerância 0 centavos; o resultado vai para
`.claude/projetos/azure-warehouse/evidencias/tasks/16/matriz.json` (nunca linha de customers/drivers). Gate pesado.
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pymssql
import pytest
from dw_support import Scenario, estado_limpo, rows, world  # noqa: F401

pytestmark = [pytest.mark.sqlserver, pytest.mark.usefixtures("estado_limpo")]

ROOT = Path(__file__).resolve().parents[3]
QUERIES = ROOT / "azure" / "matrix" / "queries.sql"
EVIDENCE = ROOT / ".claude/projetos/azure-warehouse/evidencias/tasks/16/matriz.json"
PARAMS = "DECLARE @date_key INT = 20261110, @month INT = 202611, @restaurant_id BIGINT = 11, @driver_id BIGINT = 41;\n"
D = Decimal

# (consulta -> linhas esperadas). Margem do pedido: comissão 5,00 + taxa de serviço 2,50 + (entrega 7,50 - motorista 4,50)
# - custo de pagamento 0,70 - estorno assumido 10,00 = -0,20. O estorno de atendimento (5,00) não é assumido.
EXPECTED: dict[str, list[tuple[Any, ...]]] = {
    "P1": [("dia", 1, D("-0.20")), ("mes", 1, D("-0.20"))],
    "P2": [("incident", 1, D("10.00"), D("10.00")), ("restaurant_order", 1, D("5.00"), D("0.00"))],
    "P3": [(11, D("25.00"), D("5.00"), D("20.00"))],
    "P4": [(41, D("4.50"), D("3.00"), D("7.50"))],
    "P5": [("margem", 11, D("5.00")), ("estorno", 11, D("5.00"))],
    "P6": [(0,)],
    "C1": [(0,)],
    "C2": [(D("25.00"),)],
    "C3": [(D("0.00"), D("0.00"))],
    "C4": [(20261110, 1, D("35.00"), D("15.00"), D("3.00"), D("20.00"))],
}


def _sections() -> dict[str, str]:
    out: dict[str, str] = {}
    current = ""
    for line in QUERIES.read_text(encoding="utf-8").splitlines():
        if line.startswith("-- @id "):
            current = line.split()[-1]
            out[current] = ""
        elif current:
            out[current] += line + "\n"
    return out


def _run(conn: pymssql.Connection, qid: str, sql: dict[str, str]) -> list[tuple[Any, ...]]:
    return [tuple(r) for r in rows(conn, PARAMS + sql[qid])]


def _refund(s: Scenario, refund_id: int, origin: str, total: float) -> None:
    s.add(
        "refunds",
        refund_id=refund_id,
        payment_id=9001,
        origin_type=origin,
        restaurant_order_id=8001 if origin == "restaurant_order" else None,
        incident_id=refund_id if origin == "incident" else None,
        delivery_id=None,
        total_amount=total,
        refunded_at="2026-11-10T13:00:00.000000",
    )


def _jsonable(value: Any) -> Any:
    return str(value) if isinstance(value, Decimal) else value


def test_matriz_do_veredito_confere_com_tolerancia_zero(ctl_conn: pymssql.Connection) -> None:
    sql = _sections()
    assert set(sql) == set(EXPECTED)

    origin: dict = {}
    s = Scenario(ctl_conn, origin)
    world(s)
    _refund(s, 1, "incident", 10.0)
    _refund(s, 2, "restaurant_order", 5.0)
    s.load_and_run()
    ctl_conn.cursor().execute("EXEC dw.sp_close_period 20261110")

    obtido = {qid: _run(ctl_conn, qid, sql) for qid in EXPECTED}

    # C4: o mesmo período, consultado e fechado de novo, devolve o mesmo número
    ctl_conn.cursor().execute("EXEC dw.sp_close_period 20261110")
    segunda = {qid: _run(ctl_conn, qid, sql) for qid in ("P1", "C4")}
    assert segunda["P1"] == obtido["P1"]
    assert segunda["C4"] == obtido["C4"]

    # C2: pedido antigo não muda de valor quando o produto muda depois (RN-32)
    s2 = Scenario(ctl_conn, origin)
    s2.change(
        "products",
        {"product_id": 21},
        cdc_ts="2026-11-15T10:00:00.000000000Z",
        price=12.0,
        name="PRODUTO-NOVO",
    )
    s2.load_and_run()
    depois_c2 = _run(ctl_conn, "C2", sql)

    EVIDENCE.parent.mkdir(parents=True, exist_ok=True)
    EVIDENCE.write_text(
        json.dumps(
            {
                "task": 16,
                "tolerancia": "0 centavos",
                "linhas": {
                    qid: {
                        "esperado": [[_jsonable(v) for v in r] for r in EXPECTED[qid]],
                        "obtido": [[_jsonable(v) for v in r] for r in obtido[qid]],
                        "ok": obtido[qid] == EXPECTED[qid],
                    }
                    for qid in EXPECTED
                }
                | {
                    "C2_depois_da_mudanca": {
                        "esperado": [["25.00"]],
                        "obtido": [[_jsonable(v) for v in r] for r in depois_c2[0:1]],
                        "ok": depois_c2 == EXPECTED["C2"],
                    }
                },
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    for qid, esperado in EXPECTED.items():
        assert obtido[qid] == esperado, qid
    assert depois_c2 == EXPECTED["C2"]
