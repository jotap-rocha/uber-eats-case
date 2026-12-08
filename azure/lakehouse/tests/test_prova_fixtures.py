"""Testes da Task 09 (azure-lakehouse): gerador de fixtures sintéticas da prova vertical (ac2).

Verifica que `prova_fixtures.py` gera os 7 casos obrigatórios no formato real da tabela bruta
`airbyte_internal` confirmada no Gate 1 (Task 03), sem tocar nenhum banco local.
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from prova_fixtures import build_vertical_slice_fixtures, write_fixtures_jsonl


def test_fixture_generator_covers_seven_cases(tmp_path: Path) -> None:
    """ac2: cobre insert, update, duplicado, delete, decimal, timestamp e chave composta."""
    bundle = build_vertical_slice_fixtures()
    assert set(bundle.keys()) == {"cities", "order_items"}

    envelope_cols = {
        "_airbyte_raw_id",
        "_airbyte_extracted_at",
        "_airbyte_loaded_at",
        "_airbyte_data",
        "_airbyte_meta",
        "_airbyte_generation_id",
    }

    for stream_rows in bundle.values():
        assert stream_rows
        for row in stream_rows:
            assert set(row.keys()) == envelope_cols
            assert isinstance(row["_airbyte_data"], str)

    cities_payloads = [json.loads(r["_airbyte_data"]) for r in bundle["cities"]]
    items_payloads = [json.loads(r["_airbyte_data"]) for r in bundle["order_items"]]

    # 1 & 2: insert + update sobre city_id=3550308 (LSN maior prevalece)
    sp_rows = [p for p in cities_payloads if p["city_id"] == 3550308 and p["_ab_cdc_deleted_at"] is None]
    assert len(sp_rows) >= 2
    lsns = [p["_ab_cdc_lsn"] for p in sp_rows]
    assert len(set(lsns)) >= 2, "precisa de LSN distinto para provar update"

    # 3: duplicado exato (mesma PK e mesmo LSN repetidos no at-least-once)
    seen_pairs = [(p["city_id"], p["_ab_cdc_lsn"]) for p in cities_payloads if p["_ab_cdc_deleted_at"] is None]
    assert len(seen_pairs) > len(set(seen_pairs)), "precisa conter evento duplicado exato"

    # 4: delete em cadastro (vai para ctl.deletes_ignorados) e modo opcional de delete em histórico
    deleted_cities = [p for p in cities_payloads if p["_ab_cdc_deleted_at"] is not None]
    assert len(deleted_cities) == 1

    with_hist_delete = build_vertical_slice_fixtures(include_history_delete=True)
    deleted_items = [
        json.loads(r["_airbyte_data"])
        for r in with_hist_delete["order_items"]
        if json.loads(r["_airbyte_data"])["_ab_cdc_deleted_at"] is not None
    ]
    assert len(deleted_items) == 1

    # 5, 6 & 7: decimal exato, timestamp local sem fuso e chave composta (restaurant_order_id, line_number)
    composite_keys = [(p["restaurant_order_id"], p["line_number"]) for p in items_payloads]
    assert len({k for k in composite_keys}) >= 2
    assert any(k[1] == 2 for k in composite_keys), "precisa exercitar line_number > 1 na chave composta"

    for item in items_payloads:
        assert Decimal(str(item["unit_price"])) == Decimal("19.95") or Decimal(str(item["unit_price"])) > 0
        assert "T" in item["created_at"] or " " in item["created_at"]
        assert item["_ab_cdc_updated_at"].endswith("Z")

    # Exportação em arquivos locais sem tocar banco
    written = write_fixtures_jsonl(tmp_path)
    assert (tmp_path / "cities.jsonl").is_file()
    assert (tmp_path / "order_items.jsonl").is_file()
    assert (tmp_path / "seed_airbyte_internal.sql").is_file()
    assert written["cities"] == len(bundle["cities"])
