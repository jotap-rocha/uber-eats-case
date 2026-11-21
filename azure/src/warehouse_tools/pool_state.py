"""Estado do pool do Synapse, somente leitura (checagem de fim de sessão, US 71).

Responde: "o pool ficou ligado?". O módulo só monta e executa o comando de consulta (`show`); ele nunca liga,
pausa, escala nem apaga o pool. A pausa de emergência é ação do usuário, documentada em
azure/docs/PAUSA_DE_EMERGENCIA.md e coberta pelo hook de políticas (pausa pede confirmação).

A evidência registrada traz só estado, ambiente, hora e um indicador de atenção: nunca IDs de assinatura,
tenant ou nomes reais de recurso.
"""

from __future__ import annotations

import argparse
import json
import subprocess
from collections.abc import Callable
from datetime import UTC, datetime
from enum import Enum

Runner = Callable[[list[str]], str]


class PoolState(str, Enum):
    ONLINE = "Online"
    PAUSED = "Paused"
    PAUSING = "Pausing"
    RESUMING = "Resuming"
    UNKNOWN = "Unknown"


_BY_NAME = {s.value.lower(): s for s in PoolState if s is not PoolState.UNKNOWN}


def parse_pool_state(az_output: str) -> PoolState:
    """Lê o campo `status` da saída JSON do `az`; qualquer coisa inesperada vira UNKNOWN (nunca 'pausado')."""
    try:
        data = json.loads(az_output)
    except (TypeError, ValueError):
        return PoolState.UNKNOWN
    if not isinstance(data, dict):
        return PoolState.UNKNOWN
    status = data.get("status")
    if not isinstance(status, str):
        return PoolState.UNKNOWN
    return _BY_NAME.get(status.strip().lower(), PoolState.UNKNOWN)


def build_show_command(*, workspace: str, pool: str, resource_group: str) -> list[str]:
    """Único comando que este módulo envia ao `az`: consulta do pool."""
    return [
        "az", "synapse", "sql", "pool", "show",
        "--workspace-name", workspace,
        "--name", pool,
        "--resource-group", resource_group,
        "--output", "json",
    ]  # fmt: skip


def az_runner(command: list[str]) -> str:
    return subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
        timeout=120,
    ).stdout


def read_pool_state(
    *, workspace: str, pool: str, resource_group: str, runner: Runner = az_runner
) -> PoolState:
    command = build_show_command(workspace=workspace, pool=pool, resource_group=resource_group)
    try:
        output = runner(command)
    except (OSError, subprocess.SubprocessError):
        # az ausente, sem login, pool inexistente ou timeout: estado incerto. A exceção não é repassada
        # porque a mensagem traz o comando com workspace, pool e resource group reais.
        return PoolState.UNKNOWN
    return parse_pool_state(output)


def build_evidence(state: PoolState, *, env: str, in_load: bool, at: str) -> dict[str, object]:
    """Registro de fim de sessão, sem IDs. Ligado fora de uma carga (ou estado incerto) pede atenção."""
    ok = state is PoolState.PAUSED or (state is PoolState.ONLINE and in_load)
    return {
        "env": env,
        "state": state.value,
        "in_load": in_load,
        "at": at,
        "needs_attention": not ok,
    }


def main(argv: list[str] | None = None, runner: Runner = az_runner) -> int:
    """CLI: imprime a evidência em JSON; sai com 1 se o pool precisa de atenção."""
    parser = argparse.ArgumentParser(description="Estado do pool do Synapse (somente leitura)")
    parser.add_argument("--env", choices=["dsv", "prd"], required=True)
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--pool", required=True)
    parser.add_argument("--resource-group", required=True)
    parser.add_argument("--in-load", action="store_true", help="há uma carga em andamento")
    args = parser.parse_args(argv)
    state = read_pool_state(
        workspace=args.workspace,
        pool=args.pool,
        resource_group=args.resource_group,
        runner=runner,
    )
    evidence = build_evidence(
        state,
        env=args.env,
        in_load=args.in_load,
        at=datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    )
    print(json.dumps(evidence))
    return 1 if evidence["needs_attention"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
