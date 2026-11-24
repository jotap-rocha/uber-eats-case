"""`LAST_LOGIN` de DRIVERS e CUSTOMERS fica fora do hash do ledger (decisão do usuário, 2026-11-24).

O gerador atualiza `last_login` de propósito e a coluna segue nos bancos; só que ela não é atributo de
negócio do dw. Um login a mais não pode abrir versão nova no ledger.
"""

from __future__ import annotations

import random
from typing import Any

import pymssql
import pytest
from stg_support import apply_batch, dump, envelope, load, new_batch

pytestmark = pytest.mark.sqlserver

ORA_DRIVERS = "oracle-ubereats.DRIVERS"


def _driver(
    driver_id: int, *, last_login: str, updated: str, status: str = "ACTIVE"
) -> dict[str, Any]:
    return envelope(
        {
            "DRIVER_ID": driver_id,
            "FIRST_NAME": "Fulano",
            "LAST_NAME": "de Teste",
            "EMAIL": f"driver{driver_id}@exemplo.invalid",
            "PHONE_NUMBER": "11900000000",
            "VEHICLE_TYPE": "MOTORCYCLE",
            "VEHICLE_MAKE": "Honda",
            "VEHICLE_MODEL": "CG",
            "VEHICLE_YEAR": 2020,
            "LICENSE_PLATE": "ABC1D23",
            "LICENSE_NUMBER": "12345678901",
            "CITY_ID": 1,
            "STATUS": status,
            "REGISTRATION_DATE": "2026-01-01T10:00:00.000000",
            "LAST_LOGIN": last_login,
            "CREATED_AT": "2026-01-01T10:00:00.000000",
            "UPDATED_AT": updated,
        }
    )


def _versions(conn: pymssql.Connection, pk: int) -> list[int]:
    cur = conn.cursor()
    cur.execute(
        "SELECT is_new_version FROM dw.v_event_version WHERE table_name = %s AND pk_value = %s "
        "ORDER BY cdc_sequence",
        (ORA_DRIVERS, str(pk)),
    )
    return [int(r[0]) for r in cur.fetchall()]


def test_login_a_mais_nao_abre_versao_mas_mudar_o_status_abre(ctl_conn: pymssql.Connection) -> None:
    pk = random.randint(1_000_000, 5_999_999)
    batch = new_batch()
    load(
        ctl_conn,
        batch,
        ORA_DRIVERS,
        [
            dump(
                _driver(
                    pk,
                    last_login="2026-11-10T10:00:00.000000",
                    updated="2026-11-10T10:00:00.000000",
                )
            ),
            dump(
                _driver(
                    pk,
                    last_login="2026-11-11T10:00:00.000000",
                    updated="2026-11-11T10:00:00.000000",
                )
            ),
            dump(
                _driver(
                    pk,
                    last_login="2026-11-12T10:00:00.000000",
                    updated="2026-11-12T10:00:00.000000",
                )
            ),
            dump(
                _driver(
                    pk,
                    last_login="2026-11-13T10:00:00.000000",
                    updated="2026-11-13T10:00:00.000000",
                    status="INACTIVE",
                )
            ),
        ],
    )
    apply_batch(ctl_conn, batch)

    assert _versions(ctl_conn, pk) == [1, 0, 0, 1]


def test_exclusao_cobre_drivers_e_customers(ctl_conn: pymssql.Connection) -> None:
    cur = ctl_conn.cursor()
    cur.execute(
        "SELECT table_name FROM ctl.table_hash_exclusion WHERE column_name = 'LAST_LOGIN' "
        "ORDER BY table_name"
    )
    assert [r[0] for r in cur.fetchall()] == [
        "oracle-ubereats.CUSTOMERS",
        "oracle-ubereats.DRIVERS",
    ]
