"""Exportador da referência congelada do Lakehouse (azure-lakehouse, Task 05).

Executa todas as consultas de `azure/matrix/lakehouse_reference.sql` em uma ÚNICA transação
`REPEATABLE READ, READ ONLY` no Postgres e lê somente `service_windows` do MongoDB
(`restaurant_profiles`), gerando CSVs pequenos de agregados e chaves (nunca `customer_id` nem
registros crus de pessoas) e um `manifest.json` com cutoff, hashes e versão do código.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import subprocess
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_SQL_PATH = REPO_ROOT / "azure" / "matrix" / "lakehouse_reference.sql"
TX_BEGIN_SQL = "BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"
TX_COMMIT_SQL = "COMMIT"
TX_ROLLBACK_SQL = "ROLLBACK"

_CUTOFF_RE = re.compile(r"^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:\.\d+)?$")
_QUERY_MARKER_RE = re.compile(r"^--\s*@id\s+(\w+)\s*$")
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_HHMM_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")

FORBIDDEN_COLUMNS: frozenset[str] = frozenset(
    {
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
)


@dataclass(frozen=True)
class QueryResult:
    columns: list[str]
    rows: list[tuple[Any, ...]]


class PostgresRunner(Protocol):
    def run_single_transaction(
        self,
        queries: dict[str, str],
        cutoff_ts: str,
    ) -> dict[str, QueryResult]:
        """Executa todas as consultas em uma única transação REPEATABLE READ, READ ONLY."""


class MongoWindowReader(Protocol):
    def read_service_windows(self) -> list[dict[str, Any]]:
        """Lê somente `_id` e `service_windows` de `restaurant_profiles` (somente leitura)."""


def validate_cutoff_ts(cutoff_ts: str) -> str:
    cleaned = cutoff_ts.strip().replace("T", " ")
    if not _CUTOFF_RE.match(cleaned):
        raise ValueError(
            f"cutoff_ts inválido (esperado 'YYYY-MM-DD HH:MM:SS'): {cutoff_ts!r}"
        )
    return cleaned


def parse_named_queries(sql_path: Path = DEFAULT_SQL_PATH) -> dict[str, str]:
    """Extrai blocos `-- @id <NOME>` do arquivo SQL preservando a ordem."""
    text = sql_path.read_text(encoding="utf-8")
    queries: dict[str, list[str]] = {}
    current_id: str | None = None
    for line in text.splitlines():
        match = _QUERY_MARKER_RE.match(line.strip())
        if match:
            current_id = match.group(1)
            if current_id in queries:
                raise ValueError(f"bloco SQL duplicado: {current_id}")
            queries[current_id] = [line]
        elif current_id is not None:
            queries[current_id].append(line)
    if not queries:
        raise ValueError(f"nenhum bloco -- @id encontrado em {sql_path}")
    return {qid: "\n".join(lines).strip() for qid, lines in queries.items()}


def _bind_cutoff_literal(sql: str, cutoff_ts: str) -> str:
    safe_ts = validate_cutoff_ts(cutoff_ts)
    return sql.replace(":cutoff_ts", f"'{safe_ts}'")


def _strip_trailing_semicolon(sql: str) -> str:
    return sql.rstrip().rstrip(";").rstrip()


class DBAPIPostgresRunner:
    """Executor para conexões DB-API 2.0 (ex.: psycopg) ou conexões de teste."""

    def __init__(self, conn: Any, search_path: str = "ubereats") -> None:
        self._conn = conn
        self._search_path = search_path

    def run_single_transaction(
        self,
        queries: dict[str, str],
        cutoff_ts: str,
    ) -> dict[str, QueryResult]:
        safe_ts = validate_cutoff_ts(cutoff_ts)
        results: dict[str, QueryResult] = {}
        with self._conn.cursor() as cur:
            cur.execute(TX_BEGIN_SQL)
            try:
                cur.execute(f"SET LOCAL search_path TO {self._search_path}")
                for qid, raw_sql in queries.items():
                    bound = raw_sql.replace(":cutoff_ts", "%s")
                    param_count = raw_sql.count(":cutoff_ts")
                    params = tuple([safe_ts] * param_count) if param_count else None
                    cur.execute(bound, params)
                    cols = [desc[0] for desc in (cur.description or [])]
                    rows = [tuple(row) for row in cur.fetchall()]
                    results[qid] = QueryResult(columns=cols, rows=rows)
            except Exception:
                cur.execute(TX_ROLLBACK_SQL)
                raise
            cur.execute(TX_COMMIT_SQL)
        return results


class DockerPsqlRunner:
    """Executor via `docker exec -i <container> psql` em uma única transação READ ONLY."""

    def __init__(
        self,
        container: str,
        dbname: str,
        user: str,
        search_path: str = "ubereats",
    ) -> None:
        self._container = container
        self._dbname = dbname
        self._user = user
        self._search_path = search_path

    def run_single_transaction(
        self,
        queries: dict[str, str],
        cutoff_ts: str,
    ) -> dict[str, QueryResult]:
        safe_ts = validate_cutoff_ts(cutoff_ts)
        script_lines = [
            f"{TX_BEGIN_SQL};",
            f"SET LOCAL search_path TO {self._search_path};",
        ]
        for qid, raw_sql in queries.items():
            bound = _strip_trailing_semicolon(_bind_cutoff_literal(raw_sql, safe_ts))
            # Remove comentários de linha antes do \copy para evitar quebra no meta-comando.
            body_lines = [ln for ln in bound.splitlines() if not ln.strip().startswith("--")]
            compact_sql = " ".join(ln.strip() for ln in body_lines if ln.strip())
            script_lines.append(f"\\echo __REF_START__{qid}__")
            script_lines.append(
                f"\\copy ({compact_sql}) TO STDOUT WITH (FORMAT csv, HEADER true, NULL '')"
            )
            script_lines.append(f"\\echo __REF_END__{qid}__")
        script_lines.append(f"{TX_COMMIT_SQL};")

        proc = subprocess.run(
            [
                "docker",
                "exec",
                "-i",
                self._container,
                "psql",
                "-v",
                "ON_ERROR_STOP=1",
                "-q",
                "-U",
                self._user,
                "-d",
                self._dbname,
            ],
            input="\n".join(script_lines) + "\n",
            text=True,
            encoding="utf-8",
            capture_output=True,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"psql falhou no contêiner {self._container} (rc={proc.returncode}): "
                f"{proc.stderr.strip()}"
            )

        return _parse_delimited_csv_output(proc.stdout, list(queries.keys()))


def _parse_delimited_csv_output(stdout: str, query_ids: list[str]) -> dict[str, QueryResult]:
    results: dict[str, QueryResult] = {}
    for qid in query_ids:
        start_tag = f"__REF_START__{qid}__"
        end_tag = f"__REF_END__{qid}__"
        start_idx = stdout.find(start_tag)
        end_idx = stdout.find(end_tag, start_idx + len(start_tag) if start_idx >= 0 else 0)
        if start_idx < 0 or end_idx < 0:
            raise RuntimeError(f"marcadores de saída ausentes para consulta {qid}")
        block = stdout[start_idx + len(start_tag) : end_idx].strip()
        reader = csv.reader(io.StringIO(block))
        try:
            header = next(reader)
        except StopIteration as exc:
            raise RuntimeError(f"cabeçalho CSV ausente para consulta {qid}") from exc
        rows = [tuple(row) for row in reader]
        results[qid] = QueryResult(columns=header, rows=rows)
    return results


class StaticMongoReader:
    """Leitor em memória para testes unitários e fixtures."""

    def __init__(self, docs: list[dict[str, Any]]) -> None:
        self._docs = list(docs)
        self.read_count = 0

    def read_service_windows(self) -> list[dict[str, Any]]:
        self.read_count += 1
        return [
            {"_id": doc["_id"], "service_windows": doc.get("service_windows", [])}
            for doc in self._docs
        ]


class DockerMongoshReader:
    """Leitor somente leitura do MongoDB via `docker exec <container> mongosh`."""

    def __init__(self, container: str, dbname: str = "ubereats") -> None:
        self._container = container
        self._dbname = dbname

    def read_service_windows(self) -> list[dict[str, Any]]:
        js = (
            "JSON.stringify("
            "db.restaurant_profiles.find({}, {_id: 1, service_windows: 1}).sort({_id: 1})"
            ".toArray().map(d => ({_id: Number(d._id), service_windows: d.service_windows}))"
            ")"
        )
        proc = subprocess.run(
            ["docker", "exec", self._container, "mongosh", "--quiet", self._dbname, "--eval", js],
            text=True,
            encoding="utf-8",
            capture_output=True,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"mongosh falhou no contêiner {self._container} (rc={proc.returncode}): "
                f"{proc.stderr.strip()}"
            )
        raw = proc.stdout.strip().splitlines()[-1]
        docs = json.loads(raw)
        if not isinstance(docs, list):
            raise TypeError("resposta inesperada do mongosh para restaurant_profiles")
        return docs


def validate_no_forbidden_columns_or_pii(
    filename: str,
    columns: list[str],
    rows: list[tuple[Any, ...]],
) -> None:
    """Garante que nenhum arquivo exportado tenha customer_id, colunas proibidas ou e-mail."""
    lowered = {col.strip().lower() for col in columns}
    leaked = FORBIDDEN_COLUMNS.intersection(lowered)
    if leaked:
        raise ValueError(f"{filename} contém colunas proibidas: {sorted(leaked)}")
    for row in rows:
        for cell in row:
            if cell is None:
                continue
            text = str(cell)
            if _EMAIL_RE.search(text):
                raise ValueError(f"{filename} contém padrão de e-mail em linha exportada")


def _hhmm_to_minutes(hhmm: str) -> int:
    match = _HHMM_RE.match(hhmm.strip())
    if not match:
        raise ValueError(f"horário HH:MM inválido: {hhmm!r}")
    return int(match.group(1)) * 60 + int(match.group(2))


def _timestamp_to_minute_of_day(ts_text: str) -> int:
    # Formato esperado: YYYY-MM-DD HH:MM:SS (hora local de Brasília).
    time_part = ts_text.strip().split(" ")[-1]
    parts = time_part.split(":")
    return int(parts[0]) * 60 + int(parts[1])


def _parse_restaurant_id(raw_id: Any) -> int:
    if isinstance(raw_id, dict):
        if "$numberLong" in raw_id:
            return int(raw_id["$numberLong"])
        if "high" in raw_id and "low" in raw_id:
            return (int(raw_id["high"]) << 32) | (int(raw_id["low"]) & 0xFFFFFFFF)
    return int(raw_id)


def compute_window_positions(
    g1: QueryResult,
    mongo_docs: list[dict[str, Any]],
) -> tuple[QueryResult, QueryResult]:
    """Calcula `mongo_service_windows` e `a5_posicao_janela` a partir de G1 e do MongoDB."""
    windows_by_rest: dict[int, list[tuple[int, int, str, str]]] = {}
    window_rows: list[tuple[Any, ...]] = []
    for doc in sorted(mongo_docs, key=lambda d: _parse_restaurant_id(d["_id"])):
        rid = _parse_restaurant_id(doc["_id"])
        raw_windows = doc.get("service_windows") or []
        parsed: list[tuple[int, int, str, str]] = []
        for win in raw_windows:
            s_str = str(win["start_time"])
            e_str = str(win["end_time"])
            parsed.append((_hhmm_to_minutes(s_str), _hhmm_to_minutes(e_str), s_str, e_str))
        parsed.sort(key=lambda item: item[0])
        windows_by_rest[rid] = parsed
        for idx, (_, _, s_str, e_str) in enumerate(parsed, start=1):
            window_rows.append((rid, idx, s_str, e_str))

    windows_result = QueryResult(
        columns=["restaurant_id", "window_number", "start_time", "end_time"],
        rows=window_rows,
    )

    col_idx = {name: i for i, name in enumerate(g1.columns)}
    ro_idx = col_idx["restaurant_order_id"]
    rest_idx = col_idx["restaurant_id"]
    term_idx = col_idx["terminal_at"]

    a5_rows: list[tuple[Any, ...]] = []
    for row in g1.rows:
        ro_id = int(row[ro_idx])
        rid = int(row[rest_idx])
        term_ts = str(row[term_idx])
        minute = _timestamp_to_minute_of_day(term_ts)
        wins = windows_by_rest.get(rid)
        if not wins:
            a5_rows.append((ro_id, rid, term_ts, "sem_janela", "", ""))
            continue
        inside = next(((s, e) for s, e, _, _ in wins if s <= minute < e), None)
        if inside is not None:
            _, end_min = inside
            a5_rows.append((ro_id, rid, term_ts, "dentro", end_min - minute, ""))
            continue
        future = [s - minute for s, _, _, _ in wins if s > minute]
        if future:
            mins_to_next = min(future)
        else:
            mins_to_next = (1440 - minute) + wins[0][0]
        a5_rows.append((ro_id, rid, term_ts, "fora", "", mins_to_next))

    a5_result = QueryResult(
        columns=[
            "restaurant_order_id",
            "restaurant_id",
            "terminal_at",
            "posicao_janela",
            "minutos_ate_fim_janela",
            "minutos_ate_proxima_janela",
        ],
        rows=a5_rows,
    )
    return windows_result, a5_result


def _write_csv(path: Path, result: QueryResult) -> dict[str, Any]:
    validate_no_forbidden_columns_or_pii(path.name, result.columns, result.rows)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(result.columns)
        for row in result.rows:
            writer.writerow(["" if cell is None else cell for cell in row])
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return {
        "sha256": digest,
        "rows": len(result.rows),
        "columns": list(result.columns),
    }


def _git_head_commit() -> str:
    proc = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=REPO_ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    if proc.returncode == 0 and proc.stdout.strip():
        return proc.stdout.strip()
    return "unknown"


def export_reference(
    *,
    cutoff_ts: str,
    output_dir: Path,
    pg_runner: PostgresRunner,
    mongo_reader: MongoWindowReader,
    sql_path: Path = DEFAULT_SQL_PATH,
) -> dict[str, Any]:
    """Exporta todos os CSVs da referência congelada e grava `manifest.json`."""
    safe_cutoff = validate_cutoff_ts(cutoff_ts)
    output_dir.mkdir(parents=True, exist_ok=True)
    queries = parse_named_queries(sql_path)

    pg_results = pg_runner.run_single_transaction(queries, safe_cutoff)
    mongo_docs = mongo_reader.read_service_windows()
    windows_result, a5_result = compute_window_positions(pg_results["G1_ATENDIMENTOS"], mongo_docs)

    all_exports: dict[str, QueryResult] = {
        f"{qid.lower()}.csv": res for qid, res in pg_results.items()
    }
    all_exports["mongo_service_windows.csv"] = windows_result
    all_exports["a5_posicao_janela.csv"] = a5_result

    files_meta: dict[str, dict[str, Any]] = {}
    for filename in sorted(all_exports.keys()):
        files_meta[filename] = _write_csv(output_dir / filename, all_exports[filename])

    resumo = pg_results["CONTAGENS_RESUMO"]
    summary_dict: dict[str, Any] = {}
    if resumo.rows:
        summary_dict = dict(zip(resumo.columns, resumo.rows[0], strict=True))

    a5_counts = {"dentro": 0, "fora": 0, "sem_janela": 0}
    for row in a5_result.rows:
        pos = str(row[3])
        if pos in a5_counts:
            a5_counts[pos] += 1
    summary_dict["a5_posicao_janela"] = a5_counts

    exporter_path = Path(__file__).resolve()
    manifest: dict[str, Any] = {
        "cutoff_ts": safe_cutoff,
        "generated_at_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "transaction_isolation": "REPEATABLE READ, READ ONLY",
        "sql_path": str(sql_path.relative_to(REPO_ROOT)).replace("\\", "/")
        if sql_path.is_relative_to(REPO_ROOT)
        else str(sql_path),
        "sql_sha256": hashlib.sha256(sql_path.read_bytes()).hexdigest(),
        "code_version": {
            "git_commit": _git_head_commit(),
            "exporter_sha256": hashlib.sha256(exporter_path.read_bytes()).hexdigest(),
        },
        "files": files_meta,
        "summary": summary_dict,
    }

    manifest_path = output_dir / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Exporta a referência congelada do Lakehouse (somente leitura)."
    )
    parser.add_argument("--cutoff-ts", required=True, help="Corte temporal 'YYYY-MM-DD HH:MM:SS'")
    parser.add_argument("--output-dir", required=True, type=Path, help="Diretório de saída")
    parser.add_argument("--pg-container", default="postgres-ubereats")
    parser.add_argument("--pg-db", default="ubereats")
    parser.add_argument("--pg-user", default="ubereats")
    parser.add_argument("--mongo-container", default="mongo-ubereats")
    parser.add_argument("--mongo-db", default="ubereats")
    parser.add_argument("--sql-path", type=Path, default=DEFAULT_SQL_PATH)
    args = parser.parse_args(argv)

    manifest = export_reference(
        cutoff_ts=args.cutoff_ts,
        output_dir=args.output_dir,
        pg_runner=DockerPsqlRunner(
            container=args.pg_container,
            dbname=args.pg_db,
            user=args.pg_user,
        ),
        mongo_reader=DockerMongoshReader(
            container=args.mongo_container,
            dbname=args.mongo_db,
        ),
        sql_path=args.sql_path,
    )
    print(json.dumps(manifest["summary"], indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
