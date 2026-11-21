"""Container SQL Server local e descartável para o gate pesado (`pytest -m sqlserver`).

Responde: "posso subir o SQL Server de teste agora, sem derrubar o Airbyte, o simulador ou o volume de dados?".
O Docker local tem ~9,7 GB; o Oracle usa 2,3 GB e o Airbyte já caiu por memória. Por isso o container:
- sobe com `--rm` e **sem volume** (nada persiste);
- recusa subir com Airbyte, gerador ou simulador ligados, ou com pouca memória livre;
- **recusa também quando não consegue ler os processos do host** (falha fechada: na dúvida, não sobe);
- recebe a senha por variável de ambiente herdada, nunca no argv.

O simulador roda como processo do host (`python -m simulator ...`), por isso `host_processes` é obrigatório.
"""

from __future__ import annotations

import os
import re
import secrets
import subprocess
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

DEFAULT_IMAGE = "mcr.microsoft.com/mssql/server:2022-latest"
MIN_FREE_MB = 3000
# Marcadores procurados no nome E na imagem de cada container (`docker ps --format '{{.Names}} {{.Image}}'`).
_BLOCKING = (
    ("airbyte", "Airbyte (abctl) está rodando"),
    ("abctl", "Airbyte (abctl) está rodando"),
    ("gen-unified", "o gerador ShadowTraffic está rodando"),
    ("shadowtraffic", "o gerador ShadowTraffic está rodando"),
    ("simulator", "o simulador está rodando"),
)
_SIMULATOR_PROCESS = re.compile(
    r"(-m\s*(\S+\.)?simulator\b|simulator[\\/](__main__|run)|run-simulator)", re.IGNORECASE
)
_SIMULATOR_REASON = "o simulador está rodando"
_UNITS_MB = {"b": 1 / (1024 * 1024), "kib": 1 / 1024, "mib": 1.0, "gib": 1024.0}

Runner = Callable[[list[str], Mapping[str, str]], object]


class PreconditionError(RuntimeError):
    """Precondição de segurança falhou; o container não deve subir."""


@dataclass(frozen=True)
class StartedContainer:
    """Comando executado e a senha gerada (só em memória; quem chama usa para conectar)."""

    command: list[str]
    password: str = field(repr=False)


def check_preconditions(
    docker_ps_output: str,
    *,
    free_mb: int,
    host_processes: str | None,
    min_free_mb: int = MIN_FREE_MB,
) -> list[str]:
    """Motivos para NÃO subir o container (lista vazia = pode subir).

    `host_processes=None` significa que a lista de processos do host não pôde ser lida: recusa.
    """
    reasons: list[str] = []
    entries = [line.strip().lower() for line in docker_ps_output.splitlines() if line.strip()]
    for marker, why in _BLOCKING:
        if any(marker in entry for entry in entries) and why not in reasons:
            reasons.append(why)
    if host_processes is None:
        reasons.append("não foi possível ler os processos do host (simulador não verificado)")
    elif _SIMULATOR_PROCESS.search(host_processes) and _SIMULATOR_REASON not in reasons:
        reasons.append(_SIMULATOR_REASON)
    if free_mb < min_free_mb:
        reasons.append(
            f"memória livre do Docker ({free_mb} MB) abaixo do mínimo de {min_free_mb} MB"
        )
    return reasons


def free_memory_mb(*, total_bytes: int, usage_mb: list[int]) -> int:
    return total_bytes // (1024 * 1024) - sum(usage_mb)


def parse_mem_usage_mb(text: str) -> int:
    """Lê o uso de memória do `docker stats` (ex.: `2.3GiB / 9.7GiB`) e devolve MB."""
    match = re.match(r"\s*([\d.]+)\s*([A-Za-z]+)", text)
    if not match:
        raise ValueError(f"formato de memória desconhecido: {text!r}")
    value, unit = float(match.group(1)), match.group(2).lower()
    if unit not in _UNITS_MB:
        raise ValueError(f"unidade de memória desconhecida: {unit!r}")
    return round(value * _UNITS_MB[unit])


def generate_password() -> str:
    """Senha aleatória que atende à complexidade do SQL Server; vive só na memória do processo."""
    return "Aa1!" + secrets.token_urlsafe(18)


def build_run_command(
    *, name: str, host_port: int, image: str = DEFAULT_IMAGE, memory: str = "2g"
) -> list[str]:
    """`docker run` descartável: `--rm`, porta só em 127.0.0.1, sem volume e sem senha no argv."""
    return [
        "docker", "run", "--rm", "-d",
        "--name", name,
        "--memory", memory,
        "-e", "ACCEPT_EULA=Y",
        "-e", "MSSQL_SA_PASSWORD",
        "-p", f"127.0.0.1:{host_port}:1433",
        image,
    ]  # fmt: skip


def docker_runner(command: list[str], env: Mapping[str, str]) -> subprocess.CompletedProcess[str]:
    """Executa o comando herdando o ambiente + `env` (é por aqui que a senha chega ao `docker run`)."""
    return subprocess.run(
        command, env={**os.environ, **env}, capture_output=True, text=True, check=True
    )


def start_container(
    *,
    docker_ps_output: str,
    free_mb: int,
    host_processes: str | None,
    runner: Runner,
    password: str | None = None,
    name: str = "azw-sqlserver-test",
    host_port: int = 15433,
    image: str = DEFAULT_IMAGE,
) -> StartedContainer:
    """Sobe o container só se as precondições passarem."""
    reasons = check_preconditions(docker_ps_output, free_mb=free_mb, host_processes=host_processes)
    if reasons:
        raise PreconditionError("; ".join(reasons))
    secret = password or generate_password()
    command = build_run_command(name=name, host_port=host_port, image=image)
    runner(command, {"MSSQL_SA_PASSWORD": secret})
    return StartedContainer(command=command, password=secret)


def read_docker_state() -> tuple[str, int]:
    """Lê (somente leitura) containers (nome e imagem) e a memória livre do Docker, em MB."""
    ps = subprocess.run(
        ["docker", "ps", "--format", "{{.Names}} {{.Image}}"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    total = int(
        subprocess.run(
            ["docker", "info", "--format", "{{.MemTotal}}"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    )
    stats = subprocess.run(
        ["docker", "stats", "--no-stream", "--format", "{{.MemUsage}}"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    usage = [parse_mem_usage_mb(line) for line in stats.splitlines() if line.strip()]
    return ps, free_memory_mb(total_bytes=total, usage_mb=usage)


def read_host_processes() -> str | None:
    """Linhas de comando dos processos do host (somente leitura); `None` se não for possível ler."""
    if sys.platform == "win32":
        command = [
            "powershell",
            "-NoProfile",
            "-Command",
            "Get-CimInstance Win32_Process | ForEach-Object { $_.CommandLine }",
        ]
    else:
        command = ["ps", "-eo", "args"]
    try:
        return subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
            timeout=30,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None


def start_from_host(
    runner: Runner = docker_runner, *, name: str = "azw-sqlserver-test", host_port: int = 15433
) -> StartedContainer:
    """Caminho real: lê o estado do Docker e do host e só então sobe o container."""
    ps, free_mb = read_docker_state()
    return start_container(
        docker_ps_output=ps,
        free_mb=free_mb,
        host_processes=read_host_processes(),
        runner=runner,
        name=name,
        host_port=host_port,
    )
