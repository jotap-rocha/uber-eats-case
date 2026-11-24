"""Task 10 / ac5: a `stg` é HEAP com ROUND_ROBIN e tudo está em UTC (lint de DDL + teste no SQL Server local)."""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

import pymssql
import pytest
from stg_support import ORA_CITIES, PG_CITIES, dump, load, new_batch, ora_city, pg_city, scalar

SQL_DIR = Path(__file__).resolve().parents[3] / "azure" / "sql"
STG_TABLES = ("stg.raw_line", "stg.event", "stg.rejected")


def _script() -> str:
    return (SQL_DIR / "004_stg_tables.sql").read_text(encoding="utf-8")


def _create_statement(table: str) -> str:
    match = re.search(rf"CREATE TABLE {re.escape(table)}\b.*?;", _script(), re.DOTALL)
    assert match, f"CREATE TABLE {table} não encontrado"
    return match.group(0)


@pytest.mark.parametrize("table", STG_TABLES)
def test_stg_e_heap_round_robin_no_script(table: str) -> None:
    ddl = _create_statement(table)
    assert "DISTRIBUTION = ROUND_ROBIN" in ddl
    assert "HEAP" in ddl
    assert "CLUSTERED COLUMNSTORE" not in ddl.upper()


def test_stg_sem_tipo_com_fuso_nem_float() -> None:
    texto = _script().upper()
    assert "DATETIMEOFFSET" not in texto
    assert "FLOAT" not in texto
    assert "REAL" not in re.findall(r"\b\w+\b", texto)


pytestmark_sql = pytest.mark.sqlserver


@pytestmark_sql
@pytest.mark.parametrize("table", STG_TABLES)
def test_stg_e_heap_no_banco(ctl_conn: pymssql.Connection, table: str) -> None:
    schema, name = table.split(".")
    index_type = scalar(
        ctl_conn,
        "SELECT TOP 1 i.type FROM sys.indexes AS i JOIN sys.tables AS t ON t.object_id = i.object_id "
        "JOIN sys.schemas AS s ON s.schema_id = t.schema_id WHERE s.name = %s AND t.name = %s",
        schema,
        name,
    )
    assert index_type == 0  # 0 = HEAP


@pytestmark_sql
def test_postgres_guarda_o_instante_em_utc_como_veio(ctl_conn: pymssql.Connection) -> None:
    batch = new_batch()
    load(ctl_conn, batch, PG_CITIES, [dump(pg_city(1, updated="2026-11-21T15:50:16.355554067Z"))])

    ts = scalar(ctl_conn, "SELECT cdc_commit_ts FROM stg.event WHERE batch_id = %s", batch)
    assert ts == datetime(
        2026, 11, 21, 15, 50, 16, 355554
    )  # 9 casas truncadas para 6; sem somar fuso


@pytestmark_sql
def test_oracle_hora_de_brasilia_vira_utc(ctl_conn: pymssql.Connection) -> None:
    batch = new_batch()
    load(ctl_conn, batch, ORA_CITIES, [dump(ora_city(1, updated="2026-11-10T22:30:00.000000"))])

    ts = scalar(ctl_conn, "SELECT cdc_commit_ts FROM stg.event WHERE batch_id = %s", batch)
    assert ts == datetime(2026, 11, 11, 1, 30, 0)  # 22h30 de Brasília = 01h30 UTC do dia seguinte


@pytestmark_sql
def test_oracle_sempre_upsert_e_sequencia_cresce_com_o_instante(
    ctl_conn: pymssql.Connection,
) -> None:
    batch = new_batch()
    load(
        ctl_conn,
        batch,
        ORA_CITIES,
        [
            dump(ora_city(1, updated="2026-11-10T10:00:00.000000")),
            dump(ora_city(2, updated="2026-11-10T10:00:00.000001")),
        ],
    )
    cur = ctl_conn.cursor()
    cur.execute(
        "SELECT cdc_operation, cdc_sequence FROM stg.event WHERE batch_id = %s ORDER BY pk_value",
        (batch,),
    )
    (op1, seq1), (op2, seq2) = cur.fetchall()
    assert (op1, op2) == ("u", "u")
    assert seq2 - seq1 == 1  # 1 microssegundo de diferença
