"""Testes da Task 05 (azure-lakehouse): exportador da referência congelada.

Cobre ac1 (transação única REPEATABLE READ, READ ONLY), ac2 (sem customer_id nem registro cru)
e ac4 (manifesto com cutoff_ts, hashes das consultas e dos arquivos e versão do código).
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
from pathlib import Path
from typing import Any, Self

import pytest
from reference_export import (
    DEFAULT_SQL_PATH,
    DBAPIPostgresRunner,
    StaticMongoReader,
    export_reference,
    parse_named_queries,
    validate_no_forbidden_columns_or_pii,
)


class _SpyCursor:
    def __init__(self, conn: _SpyConnection) -> None:
        self._conn = conn
        self.description: list[tuple[str, ...]] = []
        self._rows: list[tuple[Any, ...]] = []

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def execute(self, sql: str, params: Any = None) -> None:
        self._conn.executed.append((sql.strip(), params))
        upper = sql.strip().upper()
        if upper.startswith(("BEGIN", "SET ")) or upper in {"COMMIT", "ROLLBACK"}:
            self.description = []
            self._rows = []
            return
        query_id = self._conn.current_query_id(sql)
        cols, rows = self._conn.fixtures[query_id]
        self.description = [(c,) for c in cols]
        self._rows = rows

    def fetchall(self) -> list[tuple[Any, ...]]:
        return list(self._rows)


class _SpyConnection:
    """Conexão DB-API falsa que registra todas as instruções SQL e simula os blocos da referência."""

    def __init__(self, fixtures: dict[str, tuple[list[str], list[tuple[Any, ...]]]]) -> None:
        self.fixtures = fixtures
        self.executed: list[tuple[str, Any]] = []
        self.autocommit = True

    def cursor(self) -> _SpyCursor:
        return _SpyCursor(self)

    def current_query_id(self, sql: str) -> str:
        match = re.search(r"--\s*@id\s+(\w+)", sql)
        if not match:
            raise AssertionError(f"SQL sem marcador -- @id: {sql[:80]}")
        return match.group(1)


def _sample_fixtures() -> dict[str, tuple[list[str], list[tuple[Any, ...]]]]:
    return {
        "G1_ATENDIMENTOS": (
            [
                "restaurant_order_id",
                "order_id",
                "restaurant_id",
                "city_id",
                "status",
                "delivery_status",
                "is_lost",
                "raw_reason",
                "effective_reason",
                "causa",
                "responsavel",
                "controlavel",
                "terminal_at",
                "ano_mes",
                "valor_itens",
                "qtd_itens",
            ],
            [
                (
                    10,
                    100,
                    1,
                    3550308,
                    "picked_up",
                    "delivered",
                    False,
                    None,
                    None,
                    None,
                    None,
                    None,
                    "2026-10-01 12:30:00",
                    "2026-10",
                    "45.00",
                    2,
                ),
                (
                    11,
                    101,
                    1,
                    3550308,
                    "rejected",
                    "cancelled",
                    True,
                    "out_of_stock",
                    "out_of_stock",
                    "falta_de_estoque",
                    "restaurante",
                    True,
                    "2026-10-01 13:05:00",
                    "2026-10",
                    "30.00",
                    1,
                ),
            ],
        ),
        "A2_RECEITA_MES_CIDADE_CAUSA": (
            [
                "ano_mes",
                "city_id",
                "causa",
                "qtd_atendimentos",
                "qtd_perdidos",
                "receita_pedida",
                "receita_perdida",
            ],
            [
                ("2026-10", 3550308, None, 1, 0, "45.00", "0.00"),
                ("2026-10", 3550308, "falta_de_estoque", 1, 1, "30.00", "30.00"),
            ],
        ),
        "A4_PERDA_CONTROLAVEL_MES": (
            ["ano_mes", "perda_controlavel", "perda_cliente", "perda_total", "diferenca"],
            [("2026-10", "30.00", "0.00", "30.00", "0.00")],
        ),
        "G2_RESTAURANTES_MES": (
            [
                "restaurant_id",
                "ano_mes",
                "qtd_atendimentos",
                "qtd_perdidos_total",
                "qtd_perdidos_restaurante",
                "receita_pedida",
                "receita_perdida_total",
                "receita_perdida_restaurante",
            ],
            [(1, "2026-10", 2, 1, 1, "75.00", "30.00", "30.00")],
        ),
        "G3_RUPTURAS": (
            [
                "restaurant_order_id",
                "restaurant_id",
                "stock_item_id",
                "rejected_at",
                "saldo_fisico",
                "comprometido",
                "saldo_disponivel",
                "necessario",
                "minutos_ate_reposicao",
            ],
            [(11, 1, 1001, "2026-10-01 13:05:00", "100.000", "0.000", "100.000", "200.000", 120)],
        ),
        "A8_STATUS_INTERVALOS_RESUMO": (
            ["qtd_transicoes", "qtd_atendimentos_com_transicao", "min_occurred_at", "max_occurred_at"],
            [(4, 2, "2026-10-01 12:00:00", "2026-10-01 13:05:00")],
        ),
        "CONTAGENS_RESUMO": (
            [
                "total_atendimentos",
                "encerrados_ate_corte",
                "excluidos_em_andamento_ou_pos_corte",
                "concretizados",
                "perdidos",
                "perdidos_cascata",
                "perdidos_entrega_falhada",
                "rupturas_out_of_stock",
                "receita_pedida_total",
                "receita_perdida_total",
                "perda_controlavel_total",
                "perda_cliente_total",
            ],
            [(3, 2, 1, 1, 1, 0, 0, 1, "75.00", "30.00", "30.00", "0.00")],
        ),
    }


def _sample_mongo_windows() -> list[dict[str, Any]]:
    return [
        {
            "_id": 1,
            "service_windows": [
                {"start_time": "11:00", "end_time": "15:00"},
                {"start_time": "18:00", "end_time": "23:00"},
            ],
        }
    ]


def test_single_readonly_repeatable_read_transaction(tmp_path: Path) -> None:
    """ac1: toda a geração usa exatamente uma transação REPEATABLE READ, READ ONLY."""
    conn = _SpyConnection(_sample_fixtures())
    runner = DBAPIPostgresRunner(conn)
    mongo = StaticMongoReader(_sample_mongo_windows())

    export_reference(
        cutoff_ts="2026-10-31 23:59:59",
        output_dir=tmp_path,
        pg_runner=runner,
        mongo_reader=mongo,
        sql_path=DEFAULT_SQL_PATH,
    )

    statements = [sql.upper() for sql, _ in conn.executed]
    begins = [s for s in statements if s.startswith("BEGIN")]
    commits = [s for s in statements if s == "COMMIT"]
    assert len(begins) == 1, f"esperava exatamente 1 BEGIN, obteve {begins}"
    assert "REPEATABLE READ" in begins[0]
    assert "READ ONLY" in begins[0]
    assert len(commits) == 1
    assert statements[0] == begins[0]
    assert statements[-1] == "COMMIT"

    # Nenhuma query executada fora da transação e todas as consultas do arquivo SQL rodaram.
    queries = parse_named_queries(DEFAULT_SQL_PATH)
    select_stmts = [s for s in statements if "-- @ID " in s]
    assert len(select_stmts) == len(queries)
    assert mongo.read_count == 1


def test_output_has_no_customer_id_or_raw_rows(tmp_path: Path) -> None:
    """ac2: nenhuma saída contém customer_id nem registro cru de pessoa; guarda rejeita violação."""
    conn = _SpyConnection(_sample_fixtures())
    export_reference(
        cutoff_ts="2026-10-31 23:59:59",
        output_dir=tmp_path,
        pg_runner=DBAPIPostgresRunner(conn),
        mongo_reader=StaticMongoReader(_sample_mongo_windows()),
        sql_path=DEFAULT_SQL_PATH,
    )

    forbidden_columns = {
        "customer_id",
        "driver_id",
        "email",
        "first_name",
        "last_name",
        "phone_number",
        "dropoff_address",
        "dropoff_latitude",
        "dropoff_longitude",
        "cnpj",
        "license_plate",
        "license_number",
    }
    email_re = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")

    csv_files = sorted(tmp_path.glob("*.csv"))
    assert csv_files, "nenhum CSV exportado"
    for csv_path in csv_files:
        text = csv_path.read_text(encoding="utf-8")
        assert "customer_id" not in text.lower(), f"customer_id encontrado em {csv_path.name}"
        assert not email_re.search(text), f"e-mail encontrado em {csv_path.name}"
        with csv_path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.reader(handle)
            header = [col.strip().lower() for col in next(reader)]
        leaked = forbidden_columns.intersection(header)
        assert not leaked, f"colunas proibidas em {csv_path.name}: {leaked}"

    # Também valida que o guarda falha explicitamente se alguém tentar exportar customer_id ou e-mail.
    with pytest.raises(ValueError, match="customer_id"):
        validate_no_forbidden_columns_or_pii("bad.csv", ["order_id", "customer_id"], [(1, 99)])
    with pytest.raises(ValueError, match="e-mail"):
        validate_no_forbidden_columns_or_pii("bad.csv", ["note"], [("alguem@exemplo.com",)])


def test_manifest_has_cutoff_hashes_and_version(tmp_path: Path) -> None:
    """ac4: manifesto guarda cutoff_ts, hash das consultas, hash dos arquivos e versão do código."""
    conn = _SpyConnection(_sample_fixtures())
    manifest = export_reference(
        cutoff_ts="2026-10-31 23:59:59",
        output_dir=tmp_path,
        pg_runner=DBAPIPostgresRunner(conn),
        mongo_reader=StaticMongoReader(_sample_mongo_windows()),
        sql_path=DEFAULT_SQL_PATH,
    )

    manifest_path = tmp_path / "manifest.json"
    assert manifest_path.is_file()
    saved = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert saved == manifest

    assert saved["cutoff_ts"] == "2026-10-31 23:59:59"
    assert saved["transaction_isolation"] == "REPEATABLE READ, READ ONLY"

    expected_sql_hash = hashlib.sha256(DEFAULT_SQL_PATH.read_bytes()).hexdigest()
    assert saved["sql_sha256"] == expected_sql_hash
    assert saved["code_version"]["exporter_sha256"]
    assert len(saved["code_version"]["exporter_sha256"]) == 64
    assert saved["code_version"]["git_commit"]

    csv_files = sorted(p.name for p in tmp_path.glob("*.csv"))
    assert set(saved["files"].keys()) == set(csv_files)
    for name in csv_files:
        file_meta = saved["files"][name]
        actual_hash = hashlib.sha256((tmp_path / name).read_bytes()).hexdigest()
        assert file_meta["sha256"] == actual_hash
        assert file_meta["rows"] >= 0
        assert file_meta["columns"]
