"""Apoio dos testes da `stg` (task 10): linhas JSONL sintéticas no formato do Airbyte e carga de um arquivo.

Responde: "como monto um arquivo de landing e passo pelo `stg.sp_load_file` no SQL Server local?".
Só valores-sentinela: nada aqui vem de dado real.
"""

from __future__ import annotations

import copy
import json
import uuid
from decimal import Decimal
from typing import Any

import pymssql

PG_CITIES = "postgres-ubereats.cities"
PG_PRODUCTS = "postgres-ubereats.products"
ORA_CITIES = "oracle-ubereats.CITIES"
FILE = "prova/cities/arquivo-sentinela.jsonl.gz"


def new_batch() -> str:
    return f"airbyte-run-{uuid.uuid4().hex[:8]}"


def envelope(data: dict[str, Any]) -> dict[str, Any]:
    """Envelope real do `destination-s3` do Airbyte (JSONL, sem achatamento)."""
    return {
        "_airbyte_raw_id": str(uuid.uuid4()),
        "_airbyte_extracted_at": 1795276216355,
        "_airbyte_generation_id": 0,
        "_airbyte_meta": {"changes": [], "sync_id": 1},
        "_airbyte_data": data,
    }


def pg_city(
    city_id: int | None,
    *,
    lsn: int = 16790000000,
    updated: str = "2026-11-21T15:50:16.355554067Z",
    deleted: str | None = None,
) -> dict[str, Any]:
    return envelope(
        {
            "city_id": city_id,
            "name": f"CIDADE-SENTINELA-{city_id}",
            "state_code": "SP",
            "created_at": "2026-11-10T12:39:11.654357",
            "updated_at": "2026-11-10T12:39:11.654357",
            "_ab_cdc_updated_at": updated,
            "_ab_cdc_lsn": lsn,
            "_ab_cdc_deleted_at": deleted,
        }
    )


def pg_product(product_id: int, price: str, *, lsn: int = 16790000000) -> dict[str, Any]:
    """`price` entra como texto decimal e vai para o JSON como número, igual ao Airbyte."""
    return envelope(
        {
            "product_id": product_id,
            "restaurant_id": 1,
            "name": f"PRODUTO-SENTINELA-{product_id}",
            "product_type": "main",
            "price": json.loads(price, parse_float=Decimal),
            "unit_cost": 5.5,
            "calories": 300,
            "prep_time_min": 10,
            "is_vegetarian": False,
            "is_gluten_free": False,
            "is_active": True,
            "created_at": "2026-11-10T12:39:11.654357",
            "updated_at": "2026-11-10T12:39:11.654357",
            "_ab_cdc_updated_at": "2026-11-21T15:50:16.355554067Z",
            "_ab_cdc_lsn": lsn,
            "_ab_cdc_deleted_at": None,
        }
    )


def ora_city(
    city_id: int, *, updated: str = "2026-11-10T12:39:44.158462", name: str | None = None
) -> dict[str, Any]:
    return envelope(
        {
            "CITY_ID": city_id,
            "NAME": name or f"CIDADE-SENTINELA-{city_id}",
            "STATE_CODE": "SP",
            "CREATED_AT": "2026-11-10T12:39:44.158462",
            "UPDATED_AT": updated,
        }
    )


def clone(record: dict[str, Any]) -> dict[str, Any]:
    return copy.deepcopy(record)


def dump(record: dict[str, Any]) -> str:
    """Serializa como o Airbyte: um JSON por linha; Decimal vira número sem passar por float."""
    return json.dumps(record, default=lambda o: float(o) if isinstance(o, Decimal) else str(o))


def scalar(conn: pymssql.Connection, sql: str, *params: object) -> Any:
    cur = conn.cursor()
    cur.execute(sql, params)
    row = cur.fetchone()
    return None if row is None else row[0]


def discover(conn: pymssql.Connection, batch: str, table: str, file: str = FILE) -> None:
    conn.cursor().execute("EXEC ctl.sp_discover_file %s, %s, %s", (batch, table, file))


def insert_lines(conn: pymssql.Connection, lines: list[str]) -> None:
    """O que o COPY INTO faria: troca o conteúdo da `stg.raw_line` pelas linhas do arquivo."""
    cur = conn.cursor()
    cur.execute("DELETE FROM stg.raw_line")
    if lines:
        cur.executemany("INSERT INTO stg.raw_line (raw_json) VALUES (%s)", [(x,) for x in lines])


def load(
    conn: pymssql.Connection,
    batch: str,
    table: str,
    lines: list[str],
    *,
    file: str = FILE,
) -> dict[str, Any]:
    """Descobre o arquivo no ctl, põe as linhas na `stg.raw_line` e carrega com `stg.sp_load_file`."""
    discover(conn, batch, table, file)
    insert_lines(conn, lines)
    conn.cursor().execute("EXEC stg.sp_load_file %s, %s, %s", (batch, table, file))
    return status(conn, batch, table, file)


def status(conn: pymssql.Connection, batch: str, table: str, file: str = FILE) -> dict[str, Any]:
    cur = conn.cursor(as_dict=True)
    cur.execute(
        "SELECT state, rows_loaded, rows_rejected, amount_sum, error_message FROM ctl.load_file "
        "WHERE batch_id = %s AND table_name = %s AND file_name = %s",
        (batch, table, file),
    )
    row = cur.fetchone()
    assert row is not None
    return dict(row)


def count_events(conn: pymssql.Connection, batch: str) -> int:
    return int(scalar(conn, "SELECT COUNT(*) FROM stg.event WHERE batch_id = %s", batch))


def count_rejected(conn: pymssql.Connection, batch: str) -> int:
    return int(scalar(conn, "SELECT COUNT(*) FROM stg.rejected WHERE batch_id = %s", batch))


def apply_batch(conn: pymssql.Connection, batch: str) -> None:
    conn.cursor().execute("EXEC dw.sp_apply_batch %s", (batch,))


def expect(conn: pymssql.Connection, batch: str, table: str, has_records: bool) -> None:
    conn.cursor().execute("EXEC ctl.sp_expect_table %s, %s, %s", (batch, table, int(has_records)))


def ledger_count(conn: pymssql.Connection, table: str, pk: str | None = None) -> int:
    if pk is None:
        return int(
            scalar(conn, "SELECT COUNT(*) FROM dw.event_ledger WHERE table_name = %s", table)
        )
    return int(
        scalar(
            conn,
            "SELECT COUNT(*) FROM dw.event_ledger WHERE table_name = %s AND pk_value = %s",
            table,
            pk,
        )
    )
