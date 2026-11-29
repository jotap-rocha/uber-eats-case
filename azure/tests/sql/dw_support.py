"""Apoio dos testes do `dw` (task 15): cenário de compra sintético, carga pela `ctl.sp_run_batch` e limpeza do banco.

Responde: "como monto uma compra consistente (pedido, itens, pagamento, repasses) e a levo da landing ao `dw`?".
O contrato de colunas vem dos scripts de semente (006 e 009), então os arquivos sintéticos sempre têm as colunas e os
tipos JSON que a `stg` exige. Só valores-sentinela: nada vem de dado real.
"""

from __future__ import annotations

import itertools
import re
from decimal import Decimal
from pathlib import Path
from typing import Any

import pymssql
import pytest
from stg_support import dump, envelope, load, new_batch

SQL_DIR = Path(__file__).resolve().parents[3] / "azure" / "sql"
PG = "postgres-ubereats"
ORA = "oracle-ubereats"
TS = "2026-11-10T12:00:00.000000"
CDC_TS = "2026-11-20T10:00:00.000000000Z"

_ROW = re.compile(
    r"'((?:postgres|oracle)-ubereats\.\w+)'(?: AS table_name)?, '(\w+)'(?: AS column_name)?, "
    r"'(string|number|bool)'(?: AS json_type)?, (NULL|\d)"
)
_TIME_NAME = re.compile(r"(_at|_AT|DATE|LAST_LOGIN|DATE_OF_BIRTH)$")


def _contract() -> dict[str, list[tuple[str, str, bool]]]:
    """`tabela qualificada -> [(coluna, tipo JSON, é_pk)]`, lido dos scripts de semente do contrato."""
    out: dict[str, list[tuple[str, str, bool]]] = {}
    for name in ("006_stg_contract_seed.sql", "009_contract_money_seed.sql"):
        for table, col, ty, pk in _ROW.findall((SQL_DIR / name).read_text(encoding="utf-8")):
            out.setdefault(table, []).append((col, ty, pk != "NULL"))
    return out


CONTRACT = _contract()
WIPE = (
    "stg.event",
    "stg.rejected",
    "stg.raw_line",
    "ctl.load_file",
    "ctl.load_file_log",
    "ctl.source_sum",
    "ctl.batch_expected_table",
    "dw.event_ledger",
    "dw.period_close",
    "dw.fact_order",
    "dw.fact_restaurant_order",
    "dw.fact_order_item",
    "dw.fact_payment",
    "dw.fact_payment_component",
    "dw.fact_refund",
    "dw.fact_refund_component",
    "dw.fact_restaurant_payout",
    "dw.fact_driver_payout",
    "dw.fact_tip",
    "dw.dim_city",
    "dw.dim_restaurant",
    "dw.dim_product",
    "dw.dim_driver",
    "dw.dim_customer",
)

# Coluna monetária principal de cada tabela (a mesma de ctl.table_contract.amount_column).
AMOUNT = {
    "products": "price",
    "order_items": "total_amount",
    "payments": "total_amount",
    "payment_components": "gross_amount",
    "refunds": "total_amount",
    "refund_components": "gross_amount",
    "restaurant_payouts": "payout_amount",
    "driver_payouts": "payout_amount",
    "tips": "amount",
}


def wipe(conn: pymssql.Connection) -> None:
    """Banco do módulo vazio: o modelo é reconstruído do ledger inteiro, então cada teste começa do zero."""
    cur = conn.cursor()
    for table in WIPE:
        cur.execute(f"DELETE FROM {table}")


def qualified(table: str) -> str:
    return f"{ORA}.{table}" if table in {"DRIVERS", "CUSTOMERS", "CITIES"} else f"{PG}.{table}"


def _default(col: str, ty: str) -> Any:
    if ty == "number":
        return 1
    if ty == "bool":
        return False
    if _TIME_NAME.search(col):
        return TS
    return f"{col.upper()}-SENTINELA"


class Scenario:
    """Uma carga: acumula eventos por tabela, carrega os arquivos, registra a soma da origem e roda o lote."""

    _lsn = itertools.count(1_000_000)  # LSN sintético crescente, único entre cenários

    def __init__(
        self,
        conn: pymssql.Connection,
        origin: dict[str, dict[tuple[Any, ...], dict[str, Any]]] | None = None,
    ) -> None:
        """`origin` é o banco de origem (estado final de cada tabela); passe o mesmo entre lotes do mesmo teste."""
        self.conn = conn
        self.batch = new_batch()
        self.state = origin if origin is not None else {}
        self.events: dict[str, list[str]] = {}
        self._files = itertools.count(1)

    # -- montagem -------------------------------------------------------------------------------
    def add(
        self,
        table: str,
        *,
        cdc_ts: str = CDC_TS,
        deleted: bool = False,
        **fields: Any,
    ) -> None:
        """Um evento (insert/update/delete) da tabela; `fields` sobrescreve os padrões."""
        full = qualified(table)
        cols = CONTRACT[full]
        data: dict[str, Any] = {}
        for col, ty, _ in cols:
            if col.startswith("_ab_cdc_"):
                continue
            data[col] = _default(col, ty)
        unknown = set(fields) - set(data)
        assert not unknown, f"{table}: colunas fora do contrato {unknown}"
        data.update(fields)
        if full.startswith(PG):
            data["_ab_cdc_updated_at"] = cdc_ts
            data["_ab_cdc_lsn"] = next(Scenario._lsn)
            data["_ab_cdc_deleted_at"] = "2026-11-21T16:00:00Z" if deleted else None
        pk = tuple(data[c] for c, _, is_pk in cols if is_pk)
        if deleted:
            self.state.setdefault(table, {}).pop(pk, None)
        else:
            self.state.setdefault(table, {})[pk] = data
        self.events.setdefault(table, []).append(dump(envelope(data)))

    def change(
        self, table: str, where: dict[str, Any], *, cdc_ts: str = CDC_TS, **changes: Any
    ) -> None:
        """Novo evento (update) da linha da origem que casa com `where`, com `changes` sobre o estado anterior."""
        found = [
            row
            for row in self.state.get(table, {}).values()
            if all(row.get(k) == v for k, v in where.items())
        ]
        assert len(found) == 1, f"{table}: {len(found)} linhas casam com {where}"
        fields = {k: v for k, v in found[0].items() if not k.startswith("_ab_cdc_")}
        fields.update(changes)
        self.add(table, cdc_ts=cdc_ts, **fields)

    # -- carga ----------------------------------------------------------------------------------
    def expected_sums(self) -> dict[str, Decimal]:
        """Soma da origem congelada = soma do estado final (linhas vivas) de cada tabela monetária carregada."""
        sums: dict[str, Decimal] = {}
        for table in self.events:
            col = AMOUNT.get(table)
            if col is None:
                continue
            total = Decimal(0)
            for row in self.state.get(table, {}).values():
                if row[col] is not None:
                    total += Decimal(str(row[col]))
            sums[table] = total
        return sums

    def load(self, *, register_sums: bool = True) -> None:
        """Pousa os eventos acumulados (um arquivo por tabela) e registra a soma da origem de cada tabela monetária."""
        cur = self.conn.cursor()
        for table, lines in self.events.items():
            file = f"prova/{table}/arquivo-{next(self._files)}.jsonl.gz"
            result = load(self.conn, self.batch, qualified(table), lines, file=file)
            assert result["state"] == "carregado", (table, result)
        if register_sums:
            for table, total in self.expected_sums().items():
                cur.execute(
                    "EXEC ctl.sp_register_source_sum %s, %s, %s",
                    (self.batch, qualified(table), str(total)),
                )
        self.events = {}

    def run(self) -> None:
        self.conn.cursor().execute("EXEC ctl.sp_run_batch %s", (self.batch,))

    def load_and_run(self) -> None:
        self.load()
        self.run()


def scalar(conn: pymssql.Connection, sql: str, *params: object) -> Any:
    cur = conn.cursor()
    cur.execute(sql, params)
    row = cur.fetchone()
    return None if row is None else row[0]


def rows(conn: pymssql.Connection, sql: str, *params: object) -> list[tuple[Any, ...]]:
    cur = conn.cursor()
    cur.execute(sql, params)
    return [tuple(r) for r in cur.fetchall()]


def world(
    s: Scenario, *, placed: str = "2026-11-10T12:00:00.000000", with_driver: bool = True
) -> dict[str, int]:
    """Uma compra consistente: 1 cliente, 1 restaurante, 1 produto, 1 pedido de 2 itens, pagamento e repasses.

    Valores: itens 20,00 + 5,00 = 25,00; taxa de serviço 2,50; entrega 7,50; total pago 35,00 (a soma dos componentes).
    """
    ids = {
        "order": 7001,
        "ro": 8001,
        "restaurant": 11,
        "product": 21,
        "customer": 31,
        "driver": 41,
        "delivery": 51,
        "payment": 9001,
    }
    s.add("CUSTOMERS", CUSTOMER_ID=ids["customer"], CITY_ID=1, STATUS="active")
    s.add(
        "restaurants",
        restaurant_id=ids["restaurant"],
        name="RESTAURANTE-SENTINELA",
        cuisine_type="pizza",
        status="active",
        city_id=1,
    )
    s.add(
        "products",
        product_id=ids["product"],
        restaurant_id=ids["restaurant"],
        name="PRODUTO-SENTINELA",
        product_type="main",
        price=10.0,
        is_active=True,
    )
    if with_driver:
        s.add("DRIVERS", DRIVER_ID=ids["driver"], CITY_ID=1, STATUS="active", VEHICLE_TYPE="moto")
    s.add(
        "orders",
        order_id=ids["order"],
        customer_id=ids["customer"],
        city_id=1,
        status="delivered",
        placed_at=placed,
    )
    s.add(
        "restaurant_orders",
        restaurant_order_id=ids["ro"],
        order_id=ids["order"],
        restaurant_id=ids["restaurant"],
        status="picked_up",
        end_reason=None,
    )
    s.add(
        "order_items",
        restaurant_order_id=ids["ro"],
        line_number=1,
        product_id=ids["product"],
        product_name="PRODUTO-SENTINELA",
        unit_price=10.0,
        quantity=2,
        total_amount=20.0,
    )
    s.add(
        "order_items",
        restaurant_order_id=ids["ro"],
        line_number=2,
        product_id=ids["product"],
        product_name="PRODUTO-SENTINELA",
        unit_price=5.0,
        quantity=1,
        total_amount=5.0,
    )
    # pagamento: itens 25,00 + taxa de serviço 2,50 + entrega 7,50 = 35,00
    s.add(
        "payments",
        payment_id=ids["payment"],
        order_id=ids["order"],
        total_amount=35.0,
        tax_rate=0.1,
        service_fee_rate=0.1,
        payment_fee_rate=0.02,
        payment_fee_amount=0.7,
        paid_at=placed,
    )
    for n, (kind, ro, line, gross, tax) in enumerate(
        [
            ("item", ids["ro"], 1, 20.0, 2.0),
            ("item", ids["ro"], 2, 5.0, 0.5),
            ("service_fee", None, None, 2.5, 0.25),
            ("delivery_fee", None, None, 7.5, 0.75),
        ],
        start=1,
    ):
        s.add(
            "payment_components",
            payment_id=ids["payment"],
            component_number=n,
            component_type=kind,
            restaurant_order_id=ro,
            line_number=line,
            gross_amount=gross,
            tax_amount=tax,
        )
    # repasses: restaurante 25,00 - comissão 5,00 = 20,00; motorista 60% da entrega (4,50); gorjeta 3,00
    s.add(
        "restaurant_payouts",
        restaurant_order_id=ids["ro"],
        restaurant_id=ids["restaurant"],
        items_amount=25.0,
        commission_rate=0.2,
        commission_amount=5.0,
        payout_amount=20.0,
        due_at=placed,
    )
    s.add(
        "deliveries",
        delivery_id=ids["delivery"],
        order_id=ids["order"],
        status="delivered",
    )
    if with_driver:
        s.add(
            "driver_payouts",
            delivery_id=ids["delivery"],
            driver_id=ids["driver"],
            shift_id=1,
            delivery_fee_amount=7.5,
            driver_share_rate=0.6,
            payout_amount=4.5,
            due_at=placed,
        )
        s.add(
            "tips", delivery_id=ids["delivery"], driver_id=ids["driver"], amount=3.0, paid_at=placed
        )
    return ids


@pytest.fixture
def estado_limpo(ctl_conn: pymssql.Connection) -> None:
    """Use `pytestmark = pytest.mark.usefixtures("estado_limpo")` no módulo: cada teste começa com o banco vazio."""
    wipe(ctl_conn)
