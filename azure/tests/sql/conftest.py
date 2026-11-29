"""Fixtures do gate pesado: container SQL Server descartável (marker `sqlserver`).

Só são usadas por testes marcados com `sqlserver`, então o container NUNCA sobe no `pytest -q` padrão.
O container usa `--rm`, não tem volume e é parado ao fim da sessão. As precondições (Airbyte, gerador,
simulador, memória) são checadas por warehouse_tools.sqlserver_fixture; se falharem, o teste falha com o motivo.
"""

from __future__ import annotations

import socket
import subprocess
import time
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import pymssql
import pytest
from warehouse_tools.sql_apply import apply_numbered_scripts
from warehouse_tools.sqlserver_fixture import start_from_host

REPO_ROOT = Path(__file__).resolve().parents[3]
SQL_DIR = REPO_ROOT / "azure" / "sql"
READY_TIMEOUT_S = 180


class SqlServer:
    """Container em execução: abre conexões e cria bancos novos."""

    def __init__(self, port: int, password: str) -> None:
        self.port = port
        self._password = password

    def connect(self, database: str = "master") -> pymssql.Connection:
        return pymssql.connect(
            server="127.0.0.1",
            port=self.port,
            user="sa",
            password=self._password,
            database=database,
            autocommit=True,
            login_timeout=10,
            charset="UTF-8",
        )

    def new_database(self) -> str:
        name = f"azw_{uuid.uuid4().hex[:10]}"
        with self.connect() as conn:
            conn.cursor().execute(f"CREATE DATABASE {name}")
        return name


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@pytest.fixture(scope="session")
def sqlserver() -> Iterator[SqlServer]:
    name = f"azw-sqlserver-{uuid.uuid4().hex[:8]}"
    port = _free_port()
    started = start_from_host(name=name, host_port=port)
    server = SqlServer(port, started.password)
    try:
        deadline = time.monotonic() + READY_TIMEOUT_S
        while True:
            try:
                server.connect().close()
                break
            except pymssql.Error:
                assert time.monotonic() < deadline, "SQL Server não ficou pronto a tempo"
                time.sleep(2)
        yield server
    finally:
        subprocess.run(
            ["docker", "stop", name], capture_output=True, check=False
        )  # --rm remove em seguida


@pytest.fixture
def new_db(sqlserver: SqlServer) -> Callable[[], pymssql.Connection]:
    """Fábrica de bancos novos e vazios (isolamento total entre testes)."""

    def make() -> pymssql.Connection:
        return sqlserver.connect(sqlserver.new_database())

    return make


@pytest.fixture(scope="module")
def ctl_conn(sqlserver: SqlServer) -> Iterator[pymssql.Connection]:
    """Um banco por módulo, scripts aplicados SEM chaves (como no Synapse): a unicidade depende só dos procedures."""
    conn = sqlserver.connect(sqlserver.new_database())
    apply_numbered_scripts(
        conn.cursor(), SQL_DIR, keep_keys=False
    )  # como no Synapse: chaves não impostas
    yield conn
    conn.close()
