"""Soma monetária da origem congelada (somente leitura), para a conferência da `stg` (task 12).

Responde: "quanto vale, em centavos, a soma de cada coluna monetária na origem agora?". O orquestrador grava esse valor
no `ctl` (`ctl.sp_register_source_sum`) e o `dw` compara com a soma da `stg` reduzida à última versão de cada PK.

Garantias (as mesmas do `volume_report`):
- só roda com o simulador e o gerador desligados e recusa rodar se não conseguir verificar isso (origem "congelada");
- só emite consultas de leitura (Postgres em sessão `default_transaction_read_only`, Oracle com `SET TRANSACTION
  READ ONLY`); credenciais vêm das variáveis do container, nunca do argv;
- devolve **só agregados** (um `Decimal` por tabela). Nenhum registro cru sai: a saída do banco só é aceita se cada linha
  for `rotulo|numero`, e o erro nunca repete o conteúdo da linha;
- a soma é lida como texto e vira `Decimal`, nunca `float`.
"""

from __future__ import annotations

import argparse
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from warehouse_tools.sqlserver_fixture import _SIMULATOR_PROCESS, read_host_processes
from warehouse_tools.volume_report import (
    _GENERATION_MARKERS,
    _ORACLE_COMMAND,
    _ORACLE_HEADER,
    _PG_COMMAND,
    _SQLPLUS_NOISE,
    Runner,
    _docker_ps,
    docker_runner,
)

PG_SCHEMA = "ubereats"
ORACLE_SCHEMA_OBJECTS = "UBEREATS"
_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,62}")
_LINE = re.compile(r"(t\d+)\|(-?\d*\.?\d+)")
_ERROR_CODE = re.compile(r"(ORA-\d+|SP2-\d+|ERROR:)")


@dataclass(frozen=True)
class SumSpec:
    """Uma soma a conferir: `table_name` é o nome qualificado do `ctl` (`<source_system>.<stream>`)."""

    table_name: str
    source: str  # "postgres" ou "oracle"
    table: str
    column: str


def _check_identifier(value: str, what: str) -> str:
    if not _IDENTIFIER.fullmatch(value):
        raise ValueError(f"{what} fora da lista de identificadores aceitos")
    return value


def _sql(source: str, specs: Sequence[tuple[str, SumSpec]]) -> str:
    """UNION das somas, um `rotulo|valor` por linha. Identificadores validados (nada vem de texto livre)."""
    parts: list[str] = []
    for label, spec in specs:
        table = _check_identifier(spec.table, "tabela")
        column = _check_identifier(spec.column, "coluna")
        if source == "postgres":
            parts.append(
                f"SELECT '{label}|' || COALESCE(SUM({column}), 0)::text FROM {PG_SCHEMA}.{table}"
            )
        else:
            parts.append(
                f"SELECT '{label}|' || TO_CHAR(NVL(SUM({column}), 0), 'TM9') "
                f"FROM {ORACLE_SCHEMA_OBJECTS}.{table}"
            )
    body = "\nUNION ALL\n".join(parts)
    return f"{_ORACLE_HEADER}{body};\n" if source == "oracle" else f"{body};\n"


def _parse(output: str, labels: set[str]) -> dict[str, Decimal]:
    """Aceita só linhas `tN|numero`. Falha sem repetir o conteúdo (poderia ser registro cru)."""
    sums: dict[str, Decimal] = {}
    for line in output.splitlines():
        text = line.strip()
        if not text or text in _SQLPLUS_NOISE:
            continue
        error = _ERROR_CODE.search(text)
        if error:
            raise RuntimeError(f"a consulta de soma devolveu erro do banco ({error.group(1)})")
        match = _LINE.fullmatch(text)
        if not match or match.group(1) not in labels:
            raise RuntimeError(
                "a consulta de soma devolveu uma linha fora do formato rotulo|numero"
            )
        sums[match.group(1)] = Decimal(match.group(2))
    missing = labels - set(sums)
    if missing:
        raise RuntimeError(f"a consulta de soma não devolveu {len(missing)} tabela(s)")
    return sums


def collect_sums(
    specs: Sequence[SumSpec],
    *,
    runner: Runner,
    host_processes: str | None,
    docker_ps: str | None,
) -> dict[str, Decimal]:
    """Soma de cada coluna monetária na origem, por `table_name`. Recusa se não der para garantir origem parada."""
    if host_processes is None or docker_ps is None:
        raise RuntimeError(
            "não foi possível ler os processos do host e os containers: simulador não verificado"
        )
    if _SIMULATOR_PROCESS.search(host_processes):
        raise RuntimeError("o simulador está ligado: a origem não está congelada")
    if any(marker in docker_ps.lower() for marker in _GENERATION_MARKERS):
        raise RuntimeError("há um gerador de dados em container: a origem não está congelada")
    if len({s.table_name for s in specs}) != len(specs):
        raise ValueError("tabela repetida na lista de somas")

    result: dict[str, Decimal] = {}
    for source, command in (("postgres", _PG_COMMAND), ("oracle", _ORACLE_COMMAND)):
        group = [(f"t{i}", s) for i, s in enumerate(specs) if s.source == source]
        if not group:
            continue
        parsed = _parse(runner(command, _sql(source, group)), {label for label, _ in group})
        for label, spec in group:
            result[spec.table_name] = parsed[label]
    unknown = [s.table_name for s in specs if s.source not in {"postgres", "oracle"}]
    if unknown:
        raise ValueError("fonte desconhecida (use postgres ou oracle)")
    return result


def main(argv: list[str] | None = None, runner: Runner = docker_runner) -> int:
    parser = argparse.ArgumentParser(
        description="Soma monetária da origem congelada (somente leitura)"
    )
    parser.add_argument(
        "--sum",
        action="append",
        required=True,
        metavar="NOME_NO_CTL:FONTE:TABELA:COLUNA",
        help="ex.: postgres-ubereats.products:postgres:products:price (repetível)",
    )
    args = parser.parse_args(argv)
    specs: list[SumSpec] = []
    for item in args.sum:
        name, source, table, column = item.split(":")
        specs.append(SumSpec(name, source, table, column))
    sums = collect_sums(
        specs, runner=runner, host_processes=read_host_processes(), docker_ps=_docker_ps()
    )
    print(json.dumps({k: str(v) for k, v in sums.items()}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
