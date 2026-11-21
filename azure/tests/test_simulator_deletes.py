"""Task 06 / ac1: os DELETE do simulador e do gerador batem com a decisão registrada.

A decisão (full refresh periódico das tabelas pequenas, US 33) vive em azure/docs/PROVA_LOCAL_AIRBYTE.md,
num bloco JSON. Se alguém introduzir um DELETE, o teste falha até a decisão ser revista.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from warehouse_tools.delete_scan import SMALL_TABLES, scan_deletes, scan_repo, scanned_files

REPO_ROOT = Path(__file__).resolve().parents[2]
DECISION_DOC = REPO_ROOT / "azure" / "docs" / "PROVA_LOCAL_AIRBYTE.md"
_DECISION_BLOCK = re.compile(
    r"<!-- decisao-delete:inicio -->\s*```json\s*(?P<body>.*?)\s*```\s*<!-- decisao-delete:fim -->",
    re.DOTALL,
)


def _recorded_decision() -> dict[str, Any]:  # Any: o bloco JSON da decisão tem tipos mistos
    match = _DECISION_BLOCK.search(DECISION_DOC.read_text(encoding="utf-8"))
    assert match, "bloco da decisão não encontrado em PROVA_LOCAL_AIRBYTE.md"
    return json.loads(match.group("body"))


def test_deletes_match_recorded_decision() -> None:
    found = scan_repo(REPO_ROOT)
    recorded = _recorded_decision()
    assert set(found) == set(recorded["deletes_observados"]), (
        "DELETE novo (ou removido) no simulador/gerador: reveja a decisão do full refresh "
        f"periódico. Encontrado: {found}"
    )


def test_recorded_decision_covers_the_three_small_tables() -> None:
    recorded = _recorded_decision()
    assert set(recorded["tabelas_pequenas"]) == SMALL_TABLES == {"cities", "customers", "drivers"}
    assert isinstance(recorded["full_refresh_periodico"], bool)
    assert recorded["motivo"].strip(), "a decisão precisa do motivo escrito"


def test_full_refresh_is_required_when_a_small_table_has_deletes() -> None:
    """Coerência: se há DELETE numa tabela pequena, a decisão não pode dizer `false`."""
    recorded = _recorded_decision()
    small_with_deletes = SMALL_TABLES & set(recorded["deletes_observados"])
    if small_with_deletes:
        assert recorded["full_refresh_periodico"] is True


def test_scanner_finds_delete_and_truncate_per_table(tmp_path: Path) -> None:
    sample = tmp_path / "sample.py"
    sample.write_text(
        'cur.execute("DELETE FROM customers WHERE customer_id = %s")\n'
        'cur.execute("truncate table drivers")\n'
        'cur.execute("DELETE FROM \\"cities\\"")\n',
        encoding="utf-8",
    )
    found = scan_deletes([sample])
    assert set(found) == {"customers", "drivers", "cities"}


def test_scanner_flags_a_shadowtraffic_delete_operation(tmp_path: Path) -> None:
    template = tmp_path / "uber-eats.json.template"
    template.write_text('{"generators": [{"table": "drivers", "op": "delete"}]}', encoding="utf-8")
    assert "<shadowtraffic:uber-eats.json.template>" in scan_deletes([template])


def test_scanner_ignores_files_without_deletes(tmp_path: Path) -> None:
    clean = tmp_path / "clean.py"
    clean.write_text(
        "cur.execute(\"SELECT * FROM customers WHERE status = 'active'\")\n", encoding="utf-8"
    )
    assert scan_deletes([clean]) == {}


def test_scan_scope_is_not_empty_and_includes_the_known_writers() -> None:
    """Sem isto o teste principal passaria vazio se as pastas mudassem de lugar."""
    names = {p.relative_to(REPO_ROOT).as_posix() for p in scanned_files(REPO_ROOT)}
    assert "shared/gen/simulator/seed/writers.py" in names
    assert "shared/gen/unified/uber-eats.json.template" in names
    assert len(names) >= 10


def test_scanner_handles_delete_without_from(tmp_path: Path) -> None:
    sample = tmp_path / "s.py"
    sample.write_text('cur.execute("DELETE customers WHERE status = 1")\n', encoding="utf-8")
    assert set(scan_deletes([sample])) == {"customers"}


def test_scanner_flags_dynamic_table_names(tmp_path: Path) -> None:
    sample = tmp_path / "dyn.py"
    sample.write_text('cur.execute(f"DELETE FROM {table} WHERE id = 1")\n', encoding="utf-8")
    assert set(scan_deletes([sample])) == {"<dinamico:dyn.py>"}


def test_scanner_joins_concatenated_literals(tmp_path: Path) -> None:
    sample = tmp_path / "cat.py"
    sample.write_text('cur.execute("DELETE FROM " "customers")\n', encoding="utf-8")
    assert set(scan_deletes([sample])) == {"customers"}


def test_scanner_finds_drop_table_and_driver_delete(tmp_path: Path) -> None:
    sample = tmp_path / "drop.py"
    sample.write_text(
        'cur.execute("DROP TABLE IF EXISTS drivers")\nsession.delete(row)\n', encoding="utf-8"
    )
    assert set(scan_deletes([sample])) == {"drivers", "<driver-delete:drop.py>"}
