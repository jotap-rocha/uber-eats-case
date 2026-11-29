"""Task 08: medição de volume do histórico (somente leitura) e estimativa de horas de DW100c da carga inicial.

O relatório (azure/docs/MEDICAO_DE_VOLUME.md) traz só contagens, tamanhos e médias: nunca registro cru.
A coleta só roda com o simulador desligado e só emite consultas de leitura.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from warehouse_tools.volume_report import (
    BUDGET_USD,
    ENVELOPE_BYTES,
    ORACLE_TABLES,
    PG_TABLES,
    HoursEstimate,
    TableVolume,
    VolumeResult,
    collect,
    estimate_hours,
    parse_pairs,
    render_markdown,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
REPORT = REPO_ROOT / "azure" / "docs" / "MEDICAO_DE_VOLUME.md"
_BLOCK = re.compile(
    r"<!-- volume:inicio -->\s*```json\s*(?P<body>.*?)\s*```\s*<!-- volume:fim -->", re.DOTALL
)
WRITE_KEYWORDS = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|TRUNCATE|ALTER|CREATE|MERGE|GRANT|REVOKE|COMMIT)\b",
    re.IGNORECASE,
)


def _recorded() -> dict:
    match = _BLOCK.search(REPORT.read_text(encoding="utf-8"))
    assert match, "bloco JSON do relatório não encontrado"
    return json.loads(match.group("body"))


# ---------- o relatório gerado ----------


def test_report_has_all_tables() -> None:
    data = _recorded()
    pg = {t["name"] for t in data["postgres"]}
    ora = {t["name"] for t in data["oracle"]}
    assert len(pg) == 28 and pg == set(PG_TABLES), (
        "as 28 tabelas do domínio Pedido e catálogo no Postgres"
    )
    assert ora == set(ORACLE_TABLES) == {"CITIES", "CUSTOMERS", "DRIVERS"}
    for table in data["postgres"] + data["oracle"]:
        assert table["rows"] >= 0 and table["db_bytes"] >= 0 and table["json_bytes_avg"] > 0


def test_report_has_the_hours_estimate_and_the_budget_comparison() -> None:
    data = _recorded()
    est = data["estimate"]
    assert est["total_jsonl_bytes"] > 0
    for scenario in ("otimista", "conservador"):
        assert est[scenario]["hours"] > 0
        assert est[scenario]["cost_usd"] == pytest.approx(
            est[scenario]["hours"] * est["hourly_price_usd"], abs=0.01
        )
        assert isinstance(est[scenario]["fits_budget"], bool)
    assert est["budget_usd"] == BUDGET_USD == 20


def test_report_never_contains_raw_records() -> None:
    """Só nomes de tabela e números: nenhum e-mail, telefone, UUID ou texto livre."""
    text = REPORT.read_text(encoding="utf-8")
    assert "@" not in text
    assert not re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", text)
    data = _recorded()
    allowed = {"name", "rows", "db_bytes", "json_bytes_avg"}
    for table in data["postgres"] + data["oracle"]:
        assert set(table) == allowed, "o relatório só guarda agregados por tabela"
        assert isinstance(table["name"], str) and re.fullmatch(r"[A-Za-z_]+", table["name"])


def test_report_states_its_assumptions_and_how_to_correct_them() -> None:
    text = REPORT.read_text(encoding="utf-8")
    assert "premissa" in text.lower()
    assert "teste do Synapse" in text, "as taxas de carga são premissas a medir no D19"
    assert "simulador desligado" in text.lower()


# ---------- a estimativa ----------


def test_hours_estimate_flags_a_budget_overflow() -> None:
    small = estimate_hours(total_jsonl_bytes=1 * 1024**3)
    huge = estimate_hours(total_jsonl_bytes=500 * 1024**3)
    assert isinstance(small, HoursEstimate)
    assert small.conservador.fits_budget is True
    assert huge.conservador.fits_budget is False and huge.conservador.cost_usd > BUDGET_USD
    assert huge.conservador.hours > small.conservador.hours
    assert small.otimista.hours < small.conservador.hours


def test_estimate_includes_the_fixed_hours_of_up_to_three_loads() -> None:
    zero = estimate_hours(total_jsonl_bytes=0)
    assert zero.conservador.hours == pytest.approx(3 * 0.5)
    assert zero.otimista.hours == pytest.approx(3 * 0.25)


# ---------- a coleta (somente leitura, simulador desligado) ----------


class FakeRunner:
    def __init__(self, simulator_running: bool = False) -> None:
        self.calls: list[tuple[list[str], str]] = []
        self.simulator_running = simulator_running

    def __call__(self, command: list[str], stdin: str) -> str:
        self.calls.append((command, stdin))
        if "psql" in " ".join(command):
            if "count(*)" in stdin:
                return "\n".join(f"{t}|{i + 1}" for i, t in enumerate(PG_TABLES))
            if "row_to_json" in stdin:
                return "\n".join(f"{t}|100.5" for t in PG_TABLES)
            return "\n".join(f"ubereats|{t}|10|2048" for t in PG_TABLES)
        if "COUNT(*)" in stdin:
            return "\n".join(f"{t}|{i + 5}" for i, t in enumerate(ORACLE_TABLES))
        if "JSON_OBJECT" in stdin:
            return "\n".join(f"{t}|120.25" for t in ORACLE_TABLES)
        return "\n".join(f"{t}|4096" for t in ORACLE_TABLES)


def test_collect_only_issues_read_queries() -> None:
    runner = FakeRunner()
    collect(runner=runner, docker_ps="", host_processes="")
    assert runner.calls
    for _command, stdin in runner.calls:
        assert not WRITE_KEYWORDS.search(stdin), stdin[:200]


def test_collect_uses_read_only_sessions_and_keeps_passwords_out_of_argv() -> None:
    runner = FakeRunner()
    collect(runner=runner, docker_ps="", host_processes="")
    pg = [c for c, _ in runner.calls if "psql" in " ".join(c)]
    ora = [c for c, _ in runner.calls if "sqlplus" in " ".join(c)]
    assert pg and ora
    assert all("default_transaction_read_only=on" in " ".join(c) for c in pg)
    for command, stdin in runner.calls:
        joined = " ".join(command)
        assert "$POSTGRES_PASSWORD" not in joined and "PGPASSWORD=" not in joined
        assert "_PASSWORD@" not in joined or "$" in joined, (
            "a senha só aparece como variável do container"
        )
    assert any(
        "SET TRANSACTION READ ONLY" in stdin
        for _c, stdin in runner.calls
        if "sqlplus" in " ".join(_c)
    )


def test_collect_refuses_when_the_simulator_is_running() -> None:
    runner = FakeRunner()
    with pytest.raises(RuntimeError, match="simulador"):
        collect(runner=runner, docker_ps="", host_processes="python -m simulator run --seed 1")
    assert runner.calls == [], "nenhuma consulta pode ser emitida com o simulador ligado"


def test_collect_refuses_when_host_processes_cannot_be_read() -> None:
    runner = FakeRunner()
    with pytest.raises(RuntimeError, match="processos"):
        collect(runner=runner, docker_ps="", host_processes=None)
    assert runner.calls == []


def test_collect_returns_only_aggregates() -> None:
    result = collect(runner=FakeRunner(), docker_ps="", host_processes="")
    assert len(result.postgres) == 28 and len(result.oracle) == 3
    for table in result.postgres + result.oracle:
        assert isinstance(table, TableVolume)
        assert table.json_bytes_avg > 0


def test_parse_pairs_ignores_noise_lines() -> None:
    out = "cities|5\n\nwarn: x\nrestaurants|250\n   \norders|399392.5"
    assert parse_pairs(out) == {"cities": 5.0, "restaurants": 250.0, "orders": 399392.5}


def test_envelope_overhead_is_an_explicit_documented_constant() -> None:
    assert ENVELOPE_BYTES > 0
    assert (
        "envelope"
        in (Path(__file__).resolve().parents[2] / "azure/src/warehouse_tools/volume_report.py")
        .read_text(encoding="utf-8")
        .lower()
    )


def test_markdown_render_lists_every_table_and_the_assumptions() -> None:
    result = collect(runner=FakeRunner(), docker_ps="", host_processes="")
    md = render_markdown(result, generated_at="2026-11-21")
    for name in list(PG_TABLES) + list(ORACLE_TABLES):
        assert name in md
    assert "premissa" in md.lower() and "<!-- volume:inicio -->" in md


# ---------- correções da revisão: falha explícita, recorte, equilíbrio e rótulos ----------


class StubRunner(FakeRunner):
    """FakeRunner que troca a saída de uma consulta específica (para testar falhas)."""

    def __init__(self, marker: str, output: str) -> None:
        super().__init__()
        self.marker, self.output = marker, output

    def __call__(self, command: list[str], stdin: str) -> str:
        if self.marker in stdin:
            self.calls.append((command, stdin))
            return self.output
        return super().__call__(command, stdin)


def test_missing_table_fails_instead_of_becoming_zero() -> None:
    partial = "\n".join(f"{t}|1" for t in PG_TABLES[:-1])
    with pytest.raises(RuntimeError, match="não devolveu 1 tabela"):
        collect(runner=StubRunner("count(*)", partial), docker_ps="", host_processes="")


def test_database_error_fails_and_never_echoes_the_output() -> None:
    runner = StubRunner("COUNT(*)", "ORA-00942: table or view does not exist\njoao@example.com")
    with pytest.raises(RuntimeError) as excinfo:
        collect(runner=runner, docker_ps="", host_processes="")
    assert "ORA-00942" in str(excinfo.value)
    assert "joao" not in str(excinfo.value) and "@" not in str(excinfo.value)


def test_unexpected_line_fails_without_echoing_a_possible_raw_record() -> None:
    leaked = "ana silva|ana@example.com|11 99999-0000"
    runner = StubRunner("JSON_OBJECT", leaked)
    with pytest.raises(RuntimeError) as excinfo:
        collect(runner=runner, docker_ps="", host_processes="")
    assert "formato nome|numero" in str(excinfo.value)
    assert "ana" not in str(excinfo.value) and "99999" not in str(excinfo.value)


def test_new_table_in_the_postgres_schema_is_reported() -> None:
    sizes = "\n".join(f"ubereats|{t}|1|2048" for t in (*PG_TABLES, "tabela_nova"))
    with pytest.raises(RuntimeError, match="tabela_nova"):
        collect(runner=StubRunner("pg_total_relation_size", sizes), docker_ps="", host_processes="")


def test_nonempty_table_without_the_json_average_fails() -> None:
    no_avg = "\n".join(f"{t}|" for t in PG_TABLES)
    with pytest.raises(RuntimeError, match="tem linhas, mas"):
        collect(runner=StubRunner("row_to_json", no_avg), docker_ps="", host_processes="")


def test_an_empty_table_is_legitimate_without_the_json_average() -> None:
    class EmptyRunner(FakeRunner):
        def __call__(self, command: list[str], stdin: str) -> str:
            out = super().__call__(command, stdin)
            if "psql" in " ".join(command) and "count(*)" in stdin:
                return out.replace("cities|28", "cities|0")
            if "psql" in " ".join(command) and "row_to_json" in stdin:
                # o psql imprime `nome|` (sem valor) quando a média é NULL, como numa tabela vazia
                return "\n".join(
                    "cities|" if line.startswith("cities|") else line for line in out.splitlines()
                )
            return out

    result = collect(runner=EmptyRunner(), docker_ps="", host_processes="")
    cities = next(t for t in result.postgres if t.name == "cities")
    assert cities.rows == 0 and cities.json_bytes_avg == 0.0


@pytest.mark.parametrize(
    "ps",
    [
        "gen-unified shadowtraffic/shadowtraffic",
        "meu-gerador shadowtraffic/x",
        "sim simulator:latest",
    ],
)
def test_collect_refuses_when_a_generator_container_is_running(ps: str) -> None:
    runner = FakeRunner()
    with pytest.raises(RuntimeError, match="gerador"):
        collect(runner=runner, docker_ps=ps, host_processes="")
    assert runner.calls == []


def test_collect_refuses_when_docker_cannot_be_read() -> None:
    with pytest.raises(RuntimeError, match="containers"):
        collect(runner=FakeRunner(), docker_ps=None, host_processes="")


def test_postgres_has_a_statement_timeout_and_oracle_gets_the_password_by_stdin() -> None:
    runner = FakeRunner()
    collect(runner=runner, docker_ps="", host_processes="")
    pg = " ".join(next(c for c, _ in runner.calls if "psql" in " ".join(c)))
    ora = " ".join(next(c for c, _ in runner.calls if "sqlplus" in " ".join(c)))
    assert "statement_timeout=" in pg
    assert "/nolog" in ora and 'sqlplus -s "' not in ora, "a senha não pode ir no argv do sqlplus"


def _big_result() -> VolumeResult:
    huge = [TableVolume("orders", 800_000_000, 1, 300.0)]
    return VolumeResult(huge, [TableVolume("CITIES", 5, 1, 142.0)])


def test_render_proposes_a_cut_or_sample_when_the_estimate_blows_the_budget() -> None:
    md = render_markdown(_big_result(), generated_at="2026-11-21")
    assert "Proposta de amostra ou recorte" in md
    assert "últimos" in md and "dias" in md and "amostra" in md
    assert "NÃO" in md


def test_render_has_no_cut_proposal_when_it_fits_but_still_warns_about_the_assumptions() -> None:
    md = render_markdown(
        collect(runner=FakeRunner(), docker_ps="", host_processes=""), generated_at="2026-11-21"
    )
    assert "Proposta de amostra ou recorte" not in md
    assert "sim, sob as premissas" in md
    assert "GB/h" in md and "Ponto de equilíbrio" in md


def test_size_label_does_not_claim_indexes_for_both_databases() -> None:
    md = render_markdown(
        collect(runner=FakeRunner(), docker_ps="", host_processes=""), generated_at="2026-11-21"
    )
    assert "com índices)" not in md.split("## Por tabela", 1)[1].split("\n", 3)[2]
    assert "Oracle = só o segmento da tabela" in md


def test_oracle_sizes_query_is_limited_to_the_expected_tables() -> None:
    runner = FakeRunner()
    collect(runner=runner, docker_ps="", host_processes="")
    sizes = next(s for _c, s in runner.calls if "user_segments" in s)
    assert "segment_name IN ('CITIES', 'CUSTOMERS', 'DRIVERS')" in sizes


def test_oracle_login_uses_printf_with_quoted_variables_and_never_the_argv() -> None:
    runner = FakeRunner()
    collect(runner=runner, docker_ps="", host_processes="")
    ora = " ".join(next(c for c, _ in runner.calls if "sqlplus" in " ".join(c)))
    assert "printf 'CONNECT %s/%s@//localhost/%s" in ora and '"$ORACLE_APP_PASSWORD"' in ora
    assert "echo" not in ora, "echo interpretaria barras invertidas de uma senha"


def test_no_headroom_message_when_fixed_hours_alone_exceed_the_budget(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import warehouse_tools.volume_report as vr

    monkeypatch.setattr(vr, "BUDGET_USD", 0.5)
    md = vr.render_markdown(_big_result(), generated_at="2026-11-21")
    assert "Sem folga" in md
