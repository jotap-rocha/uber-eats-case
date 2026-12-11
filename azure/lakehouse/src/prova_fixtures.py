"""Gerador de fixtures sintéticas da prova vertical (Task 09 — Gate 2, ac2).

Gera os 7 casos obrigatórios no formato real de `airbyte_internal` (confirmado na Task 03),
sem tocar nenhum banco de dados local:
  1. insert
  2. update (LSN maior prevalece)
  3. duplicado (at-least-once: mesma chave + mesmo LSN não duplica)
  4. delete (em cadastro vai para ctl.deletes_ignorados; em histórico derruba com expect_or_fail)
  5. decimal (lido como STRING e convertido para DECIMAL(12,2) sem passar por DOUBLE)
  6. timestamp (hora local de Brasília sem fuso -> TIMESTAMP_NTZ; _ab_cdc_updated_at -> UTC)
  7. chave composta (order_items: restaurant_order_id + line_number)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _wrap_raw(
    raw_id: str,
    extracted_at: str,
    payload: dict[str, Any],
    generation_id: int = 1,
) -> dict[str, Any]:
    return {
        "_airbyte_raw_id": raw_id,
        "_airbyte_extracted_at": extracted_at,
        "_airbyte_loaded_at": extracted_at,
        "_airbyte_data": json.dumps(payload, ensure_ascii=False),
        "_airbyte_meta": json.dumps({"changes": [], "sync_id": 9001}),
        "_airbyte_generation_id": generation_id,
    }


def build_vertical_slice_fixtures(*, include_history_delete: bool = False) -> dict[str, list[dict[str, Any]]]:
    """Constrói os registros sintéticos de `cities` e `order_items` para a prova vertical."""
    cities = [
        # Caso 1 (insert inicial de 3550308)
        _wrap_raw(
            "raw-city-1-v1",
            "2026-12-06T12:00:01Z",
            {
                "city_id": 3550308,
                "name": "Sao Paulo Original",
                "state_code": "SP",
                "created_at": "2026-10-01T08:00:00",
                "updated_at": "2026-10-01T08:00:00",
                "_ab_cdc_lsn": 100,
                "_ab_cdc_updated_at": "2026-12-06T12:00:00Z",
                "_ab_cdc_deleted_at": None,
            },
        ),
        # Caso 2 (update de 3550308 com LSN=200 -> deve prevalecer na Silver)
        _wrap_raw(
            "raw-city-1-v2",
            "2026-12-06T12:01:01Z",
            {
                "city_id": 3550308,
                "name": "São Paulo Atualizada",
                "state_code": "SP",
                "created_at": "2026-10-01T08:00:00",
                "updated_at": "2026-10-01T09:15:00",
                "_ab_cdc_lsn": 200,
                "_ab_cdc_updated_at": "2026-12-06T12:01:00Z",
                "_ab_cdc_deleted_at": None,
            },
        ),
        # Caso 3 (duplicado exato do evento LSN=200 -> não pode duplicar na Silver)
        _wrap_raw(
            "raw-city-1-v2-dup",
            "2026-12-06T12:01:05Z",
            {
                "city_id": 3550308,
                "name": "São Paulo Atualizada",
                "state_code": "SP",
                "created_at": "2026-10-01T08:00:00",
                "updated_at": "2026-10-01T09:15:00",
                "_ab_cdc_lsn": 200,
                "_ab_cdc_updated_at": "2026-12-06T12:01:00Z",
                "_ab_cdc_deleted_at": None,
            },
        ),
        # Segunda cidade que depois recebe um DELETE lógico (Caso 4 em cadastro: quarentena)
        _wrap_raw(
            "raw-city-2-v1",
            "2026-12-06T12:00:02Z",
            {
                "city_id": 3304557,
                "name": "Rio de Janeiro",
                "state_code": "RJ",
                "created_at": "2026-10-01T08:05:00",
                "updated_at": "2026-10-01T08:05:00",
                "_ab_cdc_lsn": 150,
                "_ab_cdc_updated_at": "2026-12-06T12:00:02Z",
                "_ab_cdc_deleted_at": None,
            },
        ),
        _wrap_raw(
            "raw-city-2-del",
            "2026-12-06T12:02:00Z",
            {
                "city_id": 3304557,
                "name": "Rio de Janeiro",
                "state_code": "RJ",
                "created_at": "2026-10-01T08:05:00",
                "updated_at": "2026-10-01T08:05:00",
                "_ab_cdc_lsn": 250,
                "_ab_cdc_updated_at": "2026-12-06T12:02:00Z",
                "_ab_cdc_deleted_at": "2026-12-06T12:02:00Z",
            },
        ),
    ]

    # Casos 5 (decimal STRING -> DECIMAL(12,2)), 6 (timestamp local) e 7 (chave composta)
    order_items = [
        _wrap_raw(
            "raw-item-1001-1",
            "2026-12-06T12:00:10Z",
            {
                "restaurant_order_id": 1001,
                "line_number": 1,
                "product_id": 501,
                "product_name": "Combo Sintetico A",
                "unit_price": "19.95",
                "quantity": 2,
                "total_amount": "39.90",
                "created_at": "2026-10-01T12:30:00",
                "_ab_cdc_lsn": 301,
                "_ab_cdc_updated_at": "2026-12-06T12:00:10Z",
                "_ab_cdc_deleted_at": None,
            },
        ),
        _wrap_raw(
            "raw-item-1001-2",
            "2026-12-06T12:00:11Z",
            {
                "restaurant_order_id": 1001,
                "line_number": 2,
                "product_id": 502,
                "product_name": "Bebida Sintetica B",
                "unit_price": "19.95",
                "quantity": 1,
                "total_amount": "19.95",
                "created_at": "2026-10-01T12:30:00",
                "_ab_cdc_lsn": 302,
                "_ab_cdc_updated_at": "2026-12-06T12:00:11Z",
                "_ab_cdc_deleted_at": None,
            },
        ),
    ]

    if include_history_delete:
        order_items.append(
            _wrap_raw(
                "raw-item-1001-2-del",
                "2026-12-06T12:05:00Z",
                {
                    "restaurant_order_id": 1001,
                    "line_number": 2,
                    "product_id": 502,
                    "product_name": "Bebida Sintetica B",
                    "unit_price": "19.95",
                    "quantity": 1,
                    "total_amount": "19.95",
                    "created_at": "2026-10-01T12:30:00",
                    "_ab_cdc_lsn": 400,
                    "_ab_cdc_updated_at": "2026-12-06T12:05:00Z",
                    "_ab_cdc_deleted_at": "2026-12-06T12:05:00Z",
                },
            )
        )

    return {"cities": cities, "order_items": order_items}


def _sql_literal(val: str) -> str:
    return "'" + val.replace("'", "''") + "'"


def render_seed_sql(
    fixtures: dict[str, list[dict[str, Any]]],
    catalog: str = "uber_eats_tst",
    raw_schema: str = "airbyte_internal",
) -> str:
    """Gera DDL/INSERT idempotente para popular as tabelas de prova em `airbyte_internal`."""
    stmts: list[str] = [f"CREATE SCHEMA IF NOT EXISTS {catalog}.{raw_schema};"]
    for stream, rows in fixtures.items():
        tbl = f"{catalog}.{raw_schema}.prova_raw__stream_{stream}"
        stmts.append(
            f"CREATE OR REPLACE TABLE {tbl} ("
            "_airbyte_raw_id STRING, "
            "_airbyte_extracted_at TIMESTAMP, "
            "_airbyte_loaded_at TIMESTAMP, "
            "_airbyte_data STRING, "
            "_airbyte_meta STRING, "
            "_airbyte_generation_id BIGINT"
            ");"
        )
        values = []
        for r in rows:
            values.append(
                "("
                f"{_sql_literal(r['_airbyte_raw_id'])}, "
                f"CAST({_sql_literal(r['_airbyte_extracted_at'])} AS TIMESTAMP), "
                f"CAST({_sql_literal(r['_airbyte_loaded_at'])} AS TIMESTAMP), "
                f"{_sql_literal(r['_airbyte_data'])}, "
                f"{_sql_literal(r['_airbyte_meta'])}, "
                f"{int(r['_airbyte_generation_id'])}"
                ")"
            )
        stmts.append(f"INSERT INTO {tbl} VALUES\n  " + ",\n  ".join(values) + ";")
    return "\n\n".join(stmts) + "\n"


def write_fixtures_jsonl(
    output_dir: Path,
    *,
    include_history_delete: bool = False,
    catalog: str = "uber_eats_tst",
) -> dict[str, int]:
    """Grava `cities.jsonl`, `order_items.jsonl` e `seed_airbyte_internal.sql` em disco."""
    output_dir.mkdir(parents=True, exist_ok=True)
    fixtures = build_vertical_slice_fixtures(include_history_delete=include_history_delete)
    counts: dict[str, int] = {}
    for stream, rows in fixtures.items():
        out_file = output_dir / f"{stream}.jsonl"
        out_file.write_text(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
            encoding="utf-8",
        )
        counts[stream] = len(rows)
    (output_dir / "seed_airbyte_internal.sql").write_text(
        render_seed_sql(fixtures, catalog=catalog),
        encoding="utf-8",
    )
    return counts
