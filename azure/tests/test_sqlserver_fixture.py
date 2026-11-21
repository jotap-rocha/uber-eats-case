"""Task 01 / ac5: auxiliar do container SQL Server local (gate pesado, `-m sqlserver`).

Testado só com saída simulada do Docker e do host: nenhum container é criado aqui.
"""

from __future__ import annotations

from collections.abc import Mapping

import pytest
from warehouse_tools import sqlserver_fixture
from warehouse_tools.sqlserver_fixture import (
    PreconditionError,
    build_run_command,
    check_preconditions,
    free_memory_mb,
    parse_mem_usage_mb,
    start_container,
)

CLEAR = (
    "postgres-ubereats postgres:16\noracle-ubereats gvenzl/oracle-free\nmongodb-ubereats mongo:7\n"
)
AIRBYTE_UP = CLEAR + "airbyte-abctl-control-plane kindest/node:v1\n"
GENERATOR_UP = CLEAR + "gen-unified shadowtraffic/shadowtraffic\n"
NO_PROCESSES = ""  # processos do host lidos, sem simulador


class FakeRunner:
    """Registra as chamadas de `docker run` (comando e ambiente) sem executar nada."""

    def __init__(self) -> None:
        self.calls: list[tuple[list[str], Mapping[str, str]]] = []

    def __call__(self, command: list[str], env: Mapping[str, str]) -> None:
        self.calls.append((command, env))


def test_refuses_when_airbyte_running() -> None:
    reasons = check_preconditions(AIRBYTE_UP, free_mb=8000, host_processes=NO_PROCESSES)
    assert any("airbyte" in r.lower() for r in reasons)

    runner = FakeRunner()
    with pytest.raises(PreconditionError):
        start_container(
            docker_ps_output=AIRBYTE_UP, free_mb=8000, host_processes=NO_PROCESSES, runner=runner
        )
    assert runner.calls == [], "não pode chamar `docker run` com precondição falha"


def test_refuses_when_generator_running() -> None:
    reasons = check_preconditions(GENERATOR_UP, free_mb=8000, host_processes=NO_PROCESSES)
    assert any("gerador" in r.lower() for r in reasons)


def test_detects_blocking_container_by_image_even_with_another_name() -> None:
    renamed = CLEAR + "meu-gerador shadowtraffic/shadowtraffic:latest\n"
    reasons = check_preconditions(renamed, free_mb=8000, host_processes=NO_PROCESSES)
    assert any("gerador" in r.lower() for r in reasons)


def test_refuses_when_simulator_process_running() -> None:
    reasons = check_preconditions(
        CLEAR, free_mb=8000, host_processes="python -m simulator run --until x"
    )
    assert any("simulador" in r.lower() for r in reasons)


def test_refuses_when_host_processes_cannot_be_read() -> None:
    """Falha fechada: se não dá para saber se o simulador roda, não sobe."""
    reasons = check_preconditions(CLEAR, free_mb=8000, host_processes=None)
    assert any("processos do host" in r.lower() for r in reasons)


def test_refuses_when_memory_is_low() -> None:
    reasons = check_preconditions(CLEAR, free_mb=1500, host_processes=NO_PROCESSES)
    assert any("memória" in r.lower() for r in reasons)


def test_allows_when_clear() -> None:
    assert check_preconditions(CLEAR, free_mb=8000, host_processes=NO_PROCESSES) == []


def test_free_memory_is_total_minus_usage() -> None:
    assert free_memory_mb(total_bytes=10_000 * 1024 * 1024, usage_mb=[2300, 1200]) == 6500


def test_parse_mem_usage_from_docker_stats() -> None:
    assert parse_mem_usage_mb("2.3GiB / 9.7GiB") == 2355
    assert parse_mem_usage_mb("512MiB / 9.7GiB") == 512
    with pytest.raises(ValueError):
        parse_mem_usage_mb("sem-unidade")


def test_command_uses_rm_and_no_volume() -> None:
    cmd = build_run_command(
        name="azw-test", host_port=15433, image="mcr.microsoft.com/mssql/server:2022-latest"
    )
    assert cmd[:2] == ["docker", "run"]
    assert "--rm" in cmd
    for forbidden in ("-v", "--volume", "--mount"):
        assert forbidden not in cmd
    assert "127.0.0.1:15433:1433" in cmd


def test_command_never_carries_the_password() -> None:
    cmd = build_run_command(name="azw-test", host_port=15433, image="img")
    joined = " ".join(cmd)
    assert "MSSQL_SA_PASSWORD=" not in joined, (
        "a senha vai por variável de ambiente herdada, nunca no argv"
    )
    assert "MSSQL_SA_PASSWORD" in cmd


def test_start_passes_the_password_by_environment_only() -> None:
    runner = FakeRunner()
    started = start_container(
        docker_ps_output=CLEAR, free_mb=8000, host_processes=NO_PROCESSES, runner=runner
    )
    ((command, env),) = runner.calls
    assert command[:2] == ["docker", "run"]
    assert env["MSSQL_SA_PASSWORD"] == started.password
    assert started.password not in " ".join(command)
    assert len(started.password) >= 16


def test_start_from_host_refuses_when_host_processes_unreadable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """O caminho real (sem injeção manual) também falha fechado."""
    monkeypatch.setattr(sqlserver_fixture, "read_docker_state", lambda: (CLEAR, 8000))
    monkeypatch.setattr(sqlserver_fixture, "read_host_processes", lambda: None)
    runner = FakeRunner()
    with pytest.raises(PreconditionError):
        sqlserver_fixture.start_from_host(runner=runner)
    assert runner.calls == []


def test_start_from_host_refuses_when_simulator_runs_on_host(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Regressão do bloqueante B1: o simulador é processo do host, não container."""
    monkeypatch.setattr(sqlserver_fixture, "read_docker_state", lambda: (CLEAR, 8000))
    monkeypatch.setattr(
        sqlserver_fixture, "read_host_processes", lambda: "python -m simulator run --seed 1"
    )
    runner = FakeRunner()
    with pytest.raises(PreconditionError, match="simulador"):
        sqlserver_fixture.start_from_host(runner=runner)
    assert runner.calls == []


@pytest.mark.parametrize(
    "process_line",
    [
        "python -m simulator run --seed 1",
        "python -msimulator run",
        "python -m shared.gen.simulator run",
        "python shared/gen/simulator/__main__.py",
        "powershell .\\scripts\\run-simulator.ps1 -Days 365",
    ],
)
def test_simulator_process_variants_are_detected(process_line: str) -> None:
    reasons = check_preconditions(CLEAR, free_mb=8000, host_processes=process_line)
    assert any("simulador" in r.lower() for r in reasons), process_line


def test_started_container_hides_password_in_repr() -> None:
    started = sqlserver_fixture.StartedContainer(command=["docker"], password="Aa1!segredo")
    assert "Aa1!segredo" not in repr(started)
