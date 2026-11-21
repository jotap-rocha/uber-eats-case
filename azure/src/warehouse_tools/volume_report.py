"""Medição de volume dos bancos locais e estimativa de horas de DW100c da carga inicial (somente leitura).

Responde: "quanto dado vai para o Synapse e quantas horas de pool a carga inicial consome?". O histórico de 1 ano
já existe (regeracao-f5). A coleta:
- só roda com o simulador e o gerador desligados e recusa rodar se não conseguir ler os processos do host
  e os containers em execução;
- só emite consultas de leitura (Postgres em sessão `default_transaction_read_only`, Oracle com `SET TRANSACTION
  READ ONLY`); as credenciais vêm das variáveis do próprio container, nunca do argv;
- devolve só contagens, tamanhos e médias de tamanho do registro em JSON: nenhum registro cru é lido para fora.

As taxas de carga e o envelope do Airbyte são PREMISSAS (o teste do Synapse, D19, e a prova do Airbyte, task 09,
as substituem por medidas). O envelope do Airbyte é o acréscimo de metadados por registro no JSONL.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from warehouse_tools.sqlserver_fixture import _SIMULATOR_PROCESS, read_host_processes

Runner = Callable[[list[str], str], str]

PG_TABLES = (
    "payment_components", "stock_movements", "order_status_transitions",
    "restaurant_order_status_transitions", "order_items", "payments", "deliveries",
    "restaurant_orders", "orders", "driver_assignments", "payment_attempts", "restaurant_payouts",
    "driver_payouts", "checkouts", "receipts", "refund_components", "driver_ratings",
    "restaurant_ratings", "shifts", "refunds", "tips", "incidents", "incident_items", "stock_items",
    "product_recipes", "products", "restaurants", "cities",
)  # fmt: skip
ORACLE_TABLES = ("CITIES", "CUSTOMERS", "DRIVERS")
PG_SCHEMA = "ubereats"
SAMPLE_ROWS = 2000

BUDGET_USD = 20
DW_HOURLY_PRICE_USD = 1.2  # a reconfirmar antes do apply
LOADS = 3  # 1 a 3 cargas no projeto inteiro (PRD)
ENVELOPE_BYTES = (
    250  # premissa: metadados do Airbyte por registro (id, extração, meta e campos CDC)
)
SCENARIOS = {
    # premissa: GB/h de COPY INTO no DW100c e horas fixas por carga (ligar, procedures, pausar)
    "otimista": {"gb_per_hour": 20.0, "fixed_hours": 0.25},
    "conservador": {"gb_per_hour": 5.0, "fixed_hours": 0.5},
}

_PG_COMMAND = [
    "docker", "exec", "-i", "-e", "PGOPTIONS=-c default_transaction_read_only=on -c statement_timeout=600000",
    "postgres-ubereats", "sh", "-c", 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At -F "|"',
]  # fmt: skip
_ORACLE_COMMAND = [
    "docker", "exec", "-i", "oracle-ubereats", "sh", "-c",
    # a credencial vai pelo stdin do sqlplus (printf é builtin): não aparece no argv de nenhum processo
    r'''{ printf 'CONNECT %s/%s@//localhost/%s
' "$ORACLE_APP_USERNAME" "$ORACLE_APP_PASSWORD" "$ORACLE_SERVICE"; cat; } | sqlplus -s /nolog''',
]  # fmt: skip
_GENERATION_MARKERS = ("gen-unified", "shadowtraffic", "simulator")
_SQLPLUS_NOISE = {"Transaction set.", "Connected."}
_EMPTY_VALUE_LINE = re.compile(r"[A-Za-z_]+\|")
_PAIR_LINE = re.compile(r"[A-Za-z_]+\|-?\d+(\.\d+)?")
_ERROR_CODE = re.compile(r"(ORA-\d+|SP2-\d+|ERROR:)")
_ORACLE_HEADER = "SET PAGESIZE 0 FEEDBACK OFF HEADING OFF LINESIZE 400 TRIMSPOOL ON\nSET TRANSACTION READ ONLY;\n"


@dataclass(frozen=True)
class TableVolume:
    name: str
    rows: int
    db_bytes: int
    json_bytes_avg: float


@dataclass(frozen=True)
class VolumeResult:
    postgres: list[TableVolume]
    oracle: list[TableVolume]


@dataclass(frozen=True)
class Scenario:
    hours: float
    cost_usd: float
    fits_budget: bool


@dataclass(frozen=True)
class HoursEstimate:
    otimista: Scenario
    conservador: Scenario
    hourly_price_usd: float = DW_HOURLY_PRICE_USD
    budget_usd: float = BUDGET_USD


def estimate_hours(*, total_jsonl_bytes: int) -> HoursEstimate:
    """Horas de pool da carga inicial (volume / taxa) mais as horas fixas das (até) 3 cargas."""
    gb = total_jsonl_bytes / 1024**3
    built: dict[str, Scenario] = {}
    for name, params in SCENARIOS.items():
        hours = gb / params["gb_per_hour"] + LOADS * params["fixed_hours"]
        cost = round(hours * DW_HOURLY_PRICE_USD, 2)
        built[name] = Scenario(round(hours, 2), cost, cost <= BUDGET_USD)
    return HoursEstimate(otimista=built["otimista"], conservador=built["conservador"])


def parse_pairs(output: str) -> dict[str, float]:
    """Linhas `nome|numero`; ignora ruído (linhas vazias, avisos, valores não numéricos)."""
    pairs: dict[str, float] = {}
    for line in output.splitlines():
        parts = line.strip().split("|")
        if len(parts) != 2:
            continue
        try:
            pairs[parts[0].strip()] = float(parts[1])
        except ValueError:
            continue
    return pairs


def _parse_pg_sizes(output: str) -> dict[str, int]:
    sizes: dict[str, int] = {}
    for line in output.splitlines():
        parts = line.strip().split("|")
        if len(parts) == 4 and parts[0] == PG_SCHEMA:
            sizes[parts[1]] = int(parts[3])
    return sizes


def _check_clean(
    output: str, label: str, *, four_fields: bool = False, allow_empty_value: bool = False
) -> None:
    """Falha se a saída tiver erro do banco ou qualquer linha que não seja `nome|numero`.

    A mensagem NUNCA repete o conteúdo da linha (poderia ser um registro cru): só o código do erro.
    """
    for line in output.splitlines():
        text = line.strip()
        if not text or text in _SQLPLUS_NOISE:
            continue
        error = _ERROR_CODE.search(text)
        if error:
            raise RuntimeError(f"a consulta {label} devolveu erro do banco ({error.group(1)})")
        if four_fields and re.fullmatch(rf"{PG_SCHEMA}\|[A-Za-z_]+\|-?\d+\|\d+", text):
            continue
        if not four_fields and _PAIR_LINE.fullmatch(text):
            continue
        if allow_empty_value and _EMPTY_VALUE_LINE.fullmatch(text):
            continue  # média NULL de tabela vazia
        raise RuntimeError(f"a consulta {label} devolveu uma linha fora do formato nome|numero")


def _require(found: dict[str, float] | dict[str, int], expected: Iterable[str], label: str) -> None:
    missing = [name for name in expected if name not in found]
    if missing:
        raise RuntimeError(
            f"a consulta {label} não devolveu {len(missing)} tabela(s): {', '.join(missing)}"
        )


def _union(parts: Iterable[str]) -> str:
    return "\nUNION ALL\n".join(parts) + ";\n"


def _pg_sizes_sql() -> str:
    return (
        "SELECT n.nspname, c.relname, c.reltuples::bigint, pg_total_relation_size(c.oid)\n"
        "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace\n"
        f"WHERE c.relkind IN ('r','p') AND n.nspname = '{PG_SCHEMA}';\n"
    )


def _pg_counts_sql() -> str:
    return _union(f"SELECT '{t}', count(*) FROM {PG_SCHEMA}.{t}" for t in PG_TABLES)


def _pg_json_sql() -> str:
    return _union(
        f"SELECT '{t}', avg(length(row_to_json(s)::text)) FROM (SELECT * FROM {PG_SCHEMA}.{t} LIMIT {SAMPLE_ROWS}) s"
        for t in PG_TABLES
    )


def _oracle_counts_sql() -> str:
    return (
        _ORACLE_HEADER
        + _union(f"SELECT '{t}'||'|'||COUNT(*) FROM {t}" for t in ORACLE_TABLES)
        + "EXIT\n"
    )


def _oracle_json_sql() -> str:
    return (
        _ORACLE_HEADER
        + _union(
            f"SELECT '{t}'||'|'||ROUND(AVG(LENGTH(JSON_OBJECT(*)))) "
            f"FROM (SELECT * FROM {t} FETCH FIRST {SAMPLE_ROWS} ROWS ONLY)"
            for t in ORACLE_TABLES
        )
        + "EXIT\n"
    )


def _oracle_sizes_sql() -> str:
    return (
        _ORACLE_HEADER
        + "SELECT segment_name||'|'||SUM(bytes) FROM user_segments WHERE segment_type LIKE 'TABLE%' "
        + f"AND segment_name IN ({', '.join(repr(t) for t in ORACLE_TABLES)}) GROUP BY segment_name;\n"
        + "EXIT\n"
    )


def collect(*, runner: Runner, host_processes: str | None, docker_ps: str | None) -> VolumeResult:
    """Mede os dois bancos. Recusa se o simulador/gerador estiver ligado ou se não der para verificar isso.

    Falha (em vez de assumir zero) se uma tabela esperada faltar, se aparecer tabela nova no schema do Postgres
    ou se qualquer consulta devolver erro ou linha fora do formato `nome|numero`.
    """
    if host_processes is None or docker_ps is None:
        raise RuntimeError(
            "não foi possível ler os processos do host e os containers: simulador não verificado"
        )
    if _SIMULATOR_PROCESS.search(host_processes):
        raise RuntimeError(
            "o simulador está ligado: desligue-o antes de medir (bancos locais são tratados como produção)"
        )
    if any(marker in docker_ps.lower() for marker in _GENERATION_MARKERS):
        raise RuntimeError(
            "há um gerador de dados em container: desligue-o antes de medir (bancos locais são produção)"
        )

    sizes_out = runner(_PG_COMMAND, _pg_sizes_sql())
    counts_out = runner(_PG_COMMAND, _pg_counts_sql())
    json_out = runner(_PG_COMMAND, _pg_json_sql())
    _check_clean(sizes_out, "de tamanhos do Postgres", four_fields=True)
    _check_clean(counts_out, "de contagem do Postgres")
    _check_clean(json_out, "de tamanho médio do Postgres", allow_empty_value=True)
    pg_sizes = _parse_pg_sizes(sizes_out)
    extra = sorted(set(pg_sizes) - set(PG_TABLES))
    if extra:
        raise RuntimeError(
            f"tabela(s) nova(s) no schema {PG_SCHEMA} fora do relatório: {', '.join(extra)}"
        )
    pg_counts, pg_json = parse_pairs(counts_out), parse_pairs(json_out)
    _require(pg_sizes, PG_TABLES, "de tamanhos do Postgres")
    _require(pg_counts, PG_TABLES, "de contagem do Postgres")
    postgres = _volumes(PG_TABLES, pg_counts, pg_sizes, pg_json, "Postgres")

    ora_counts_out = runner(_ORACLE_COMMAND, _oracle_counts_sql())
    ora_json_out = runner(_ORACLE_COMMAND, _oracle_json_sql())
    ora_sizes_out = runner(_ORACLE_COMMAND, _oracle_sizes_sql())
    for out, label in (
        (ora_counts_out, "de contagem do Oracle"),
        (ora_json_out, "de tamanho médio do Oracle"),
        (ora_sizes_out, "de tamanhos do Oracle"),
    ):
        _check_clean(out, label, allow_empty_value="médio" in label)
    ora_counts, ora_json, ora_sizes = (
        parse_pairs(ora_counts_out),
        parse_pairs(ora_json_out),
        parse_pairs(ora_sizes_out),
    )
    _require(ora_counts, ORACLE_TABLES, "de contagem do Oracle")
    _require(ora_sizes, ORACLE_TABLES, "de tamanhos do Oracle")
    oracle = _volumes(
        ORACLE_TABLES, ora_counts, {k: int(v) for k, v in ora_sizes.items()}, ora_json, "Oracle"
    )
    return VolumeResult(postgres, oracle)


def _volumes(
    tables: Iterable[str],
    counts: dict[str, float],
    sizes: dict[str, int] | dict[str, float],
    json_avg: dict[str, float],
    label: str,
) -> list[TableVolume]:
    volumes = []
    for name in tables:
        rows = int(counts[name])
        if rows > 0 and not json_avg.get(name):
            raise RuntimeError(
                f"{label}: tabela {name} tem linhas, mas o tamanho médio do JSON não foi medido"
            )
        volumes.append(TableVolume(name, rows, int(sizes[name]), float(json_avg.get(name, 0.0))))
    return volumes


def total_jsonl_bytes(result: VolumeResult) -> int:
    return round(
        sum(t.rows * (t.json_bytes_avg + ENVELOPE_BYTES) for t in result.postgres + result.oracle)
    )


def _mb(value: float) -> str:
    return f"{value / 1024**2:,.1f}"


def _budget_notes(result: VolumeResult, est: HoursEstimate) -> str:
    """Ponto de equilíbrio e, se alguma estimativa estourar o teto, a proposta de amostra ou recorte."""
    gb = total_jsonl_bytes(result) / 1024**3
    price = est.hourly_price_usd
    notes = []
    for name, params in SCENARIOS.items():
        hours_left = BUDGET_USD / price - LOADS * params["fixed_hours"]
        if hours_left > 0:
            notes.append(
                f"- Cenário {name}: o teto de US$ {BUDGET_USD} estoura se a taxa real de carga ficar abaixo de "
                f"**{gb / hours_left:,.2f} GB/h** (as premissas acima são chutes; o teste do Synapse mede a taxa real)."
            )
    overflow = not (est.otimista.fits_budget and est.conservador.fits_budget)
    if not notes:
        notes.append(
            "- Sem folga: só as horas fixas das cargas já consomem o teto de US$ "
            + str(BUDGET_USD)
            + "."
        )
    text = "**Ponto de equilíbrio:**\n" + "\n".join(notes)
    if overflow:
        conservative = SCENARIOS["conservador"]
        max_gb = max(
            0.0,
            (BUDGET_USD / price - LOADS * conservative["fixed_hours"])
            * conservative["gb_per_hour"],
        )
        fraction = min(1.0, max_gb / gb) if gb else 1.0
        biggest = sorted(
            result.postgres + result.oracle,
            key=lambda t: -t.rows * (t.json_bytes_avg + ENVELOPE_BYTES),
        )[:5]
        names = ", ".join(f"`{t.name}`" for t in biggest)
        text += (
            "\n\n## Proposta de amostra ou recorte (a estimativa estourou o teto)\n\n"
            f"- Carregar no máximo ~{max_gb:,.1f} GB no cenário conservador (cerca de {fraction:.0%} do volume).\n"
            f"- Recorte por data: só os últimos ~{max(1, round(365 * fraction))} dias das tabelas de movimento (as maiores são {names}).\n"
            "- Ou amostra: uma fração das tabelas de transição e de componentes, mantendo as dimensões inteiras.\n"
            "- Decisão do usuário: o recorte muda o fechamento financeiro que o cliente-financeiro vai avaliar."
        )
    return text


def render_markdown(result: VolumeResult, *, generated_at: str) -> str:
    total = total_jsonl_bytes(result)
    est = estimate_hours(total_jsonl_bytes=total)
    payload = {
        "generated_at": generated_at,
        "postgres": [asdict(t) for t in result.postgres],
        "oracle": [asdict(t) for t in result.oracle],
        "estimate": {
            "total_jsonl_bytes": total,
            "hourly_price_usd": est.hourly_price_usd,
            "budget_usd": est.budget_usd,
            "otimista": asdict(est.otimista),
            "conservador": asdict(est.conservador),
        },
    }
    rows = []
    for source, tables in (("Postgres", result.postgres), ("Oracle", result.oracle)):
        for t in sorted(tables, key=lambda x: -x.rows):
            jsonl = t.rows * (t.json_bytes_avg + ENVELOPE_BYTES)
            rows.append(
                f"| {source} | `{t.name}` | {t.rows:,} | {_mb(t.db_bytes)} | {t.json_bytes_avg:,.0f} | {_mb(jsonl)} |"
            )
    table = "\n".join(rows)
    return f"""# Medição de volume do histórico (azure-warehouse, task 08)

**Gerado em {generated_at}**, só por leitura, com o **simulador desligado** (bancos locais são tratados como produção).
O relatório traz apenas contagens, tamanhos e médias: nenhum registro cru. Para regerar:
`PYTHONPATH=azure/src python -m warehouse_tools.volume_report --write azure/docs/MEDICAO_DE_VOLUME.md`.

## Por tabela

| Banco | Tabela | Linhas | Tamanho no banco (MB) | JSON médio (bytes) | JSONL estimado (MB, com envelope) |
|---|---|---:|---:|---:|---:|
{table}

Tamanho no banco: Postgres = tabela + índices + TOAST (`pg_total_relation_size`); Oracle = só o segmento da tabela (sem índices nem LOB).

**Total estimado do JSONL da carga inicial:** {_mb(total)} MB ({total / 1024**3:,.2f} GB).

## Horas de DW100c da carga inicial (estimativa)

| Cenário | Horas de pool | Custo (US$) | Cabe no teto de US$ {BUDGET_USD}? |
|---|---:|---:|---|
| Otimista | {est.otimista.hours} | {est.otimista.cost_usd} | {"sim, sob as premissas" if est.otimista.fits_budget else "NÃO"} |
| Conservador | {est.conservador.hours} | {est.conservador.cost_usd} | {"sim, sob as premissas" if est.conservador.fits_budget else "NÃO"} |

Horas = volume / taxa de carga + {LOADS} cargas x horas fixas (ligar, procedures, pausar). Preço: US$ {est.hourly_price_usd}/h
(a reconfirmar antes do `apply`; o pool cobra por hora ativa).

{_budget_notes(result, est)}

## Premissas (a substituir por medidas)

- **Taxa de carga (premissa):** otimista {SCENARIOS["otimista"]["gb_per_hour"]:.0f} GB/h e conservador {SCENARIOS["conservador"]["gb_per_hour"]:.0f} GB/h de `COPY INTO`
  no DW100c. Não há medida disponível sem a conta: o **teste do Synapse** (D19, task 18) mede a taxa real e este relatório deve ser recalculado.
- **Horas fixas por carga (premissa):** {SCENARIOS["otimista"]["fixed_hours"]} h (otimista) e {SCENARIOS["conservador"]["fixed_hours"]} h (conservador).
- **Envelope do Airbyte (premissa):** +{ENVELOPE_BYTES} bytes por registro (metadados e campos CDC). A prova local do
  Airbyte (task 09) mede o tamanho real.
- **JSON médio:** média do tamanho do registro serializado em JSON sobre as primeiras {SAMPLE_ROWS} linhas físicas de cada tabela (`LIMIT` sem `ORDER BY`: tende ao início do histórico, viés conhecido).
- A coleta tem `statement_timeout` de 10 min no Postgres; no Oracle, interromper o `docker exec` não garante parar o `sqlplus` dentro do container.
- Só a carga **inicial** pesa; as cargas seguintes são incrementais (CDC) e entram como horas fixas.
- O tamanho na `stg` pode diferir do JSONL (tipo `NVARCHAR` ocupa 2 bytes por caractere): conferir no teste do Synapse.

<!-- volume:inicio -->
```json
{json.dumps(payload, indent=2)}
```
<!-- volume:fim -->
"""


def _docker_ps() -> str | None:
    """Nomes e imagens dos containers em execução (somente leitura); `None` se o Docker não responder."""
    try:
        return subprocess.run(
            ["docker", "ps", "--format", "{{.Names}} {{.Image}}"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
            timeout=60,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None


def docker_runner(command: list[str], stdin: str) -> str:
    return subprocess.run(
        command,
        input=stdin,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
        timeout=900,
    ).stdout


def main(argv: list[str] | None = None, runner: Runner = docker_runner) -> int:
    parser = argparse.ArgumentParser(description="Mede o volume do histórico (somente leitura)")
    parser.add_argument("--write", type=Path, help="grava o relatório em markdown neste caminho")
    args = parser.parse_args(argv)
    result = collect(runner=runner, host_processes=read_host_processes(), docker_ps=_docker_ps())
    report = render_markdown(result, generated_at=datetime.now(UTC).strftime("%Y-%m-%d"))
    if args.write:
        args.write.write_text(report, encoding="utf-8", newline="\n")
        print(f"relatório gravado em {args.write}")
    else:
        print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
