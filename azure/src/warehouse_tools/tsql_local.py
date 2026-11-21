"""Adaptador do T-SQL do Synapse para o SQL Server local e divisor de lotes `GO`.

Responde: "como rodo no SQL Server local um script escrito para o Synapse Dedicated?". O adaptador só remove o
que o SQL Server não conhece (`WITH (DISTRIBUTION = ...)` e `NOT ENFORCED`); não reescreve lógica. Distribuição e
restrições não impostas só se provam no Synapse (teste D19).

`keep_keys=False` também remove as chaves primárias `NOT ENFORCED`. No Synapse elas não são impostas; sem elas
o SQL Server local se comporta igual e a unicidade passa a depender só da lógica dos procedures (é o que o teste
precisa provar).

Comentários e literais de texto são mascarados antes de qualquer transformação: um apóstrofo num comentário, um `GO`
dentro de comentário de bloco ou um `NOT ENFORCED` num texto não são tocados.
"""

from __future__ import annotations

import re

_TOKEN = re.compile(r"'(?:[^']|'')*'|--[^\n]*|/\*.*?\*/", re.DOTALL)
_PLACEHOLDER = re.compile(r"\x00(\d+)\x00")
_GO_LINE = re.compile(r"^\s*GO(?:\s+\d+)?\s*$", re.IGNORECASE)
_NOT_ENFORCED = re.compile(r"\s+NOT\s+ENFORCED\b", re.IGNORECASE)
_PRIMARY_KEY_CONSTRAINT = re.compile(
    r",\s*CONSTRAINT\s+\w+\s+PRIMARY\s+KEY\s+(?:NON)?CLUSTERED\s*\([^)]*\)\s*NOT\s+ENFORCED",
    re.IGNORECASE,
)
_WITH_OPEN = re.compile(r"\s*\bWITH\s*\(", re.IGNORECASE)


def _mask(sql: str) -> tuple[str, list[str]]:
    """Troca comentários e literais de texto por marcadores (`\\x00N\\x00`) para não serem alterados."""
    saved: list[str] = []

    def keep(match: re.Match[str]) -> str:
        saved.append(match.group(0))
        return f"\x00{len(saved) - 1}\x00"

    return _TOKEN.sub(keep, sql), saved


def _unmask(masked: str, saved: list[str]) -> str:
    return _PLACEHOLDER.sub(lambda m: saved[int(m.group(1))], masked)


def split_batches(sql: str) -> list[str]:
    """Separa o script nas linhas `GO` (ignora GO em texto ou comentário) e descarta lotes vazios."""
    masked, saved = _mask(sql)
    batches: list[list[str]] = [[]]
    for line in masked.splitlines():
        if _GO_LINE.match(line):
            batches.append([])
        else:
            batches[-1].append(line)
    return [text for batch in batches if (text := _unmask("\n".join(batch), saved).strip())]


def _remove_distribution_with(masked: str) -> str:
    """Remove grupos `WITH ( ... )` balanceados cujo conteúdo menciona DISTRIBUTION."""
    out: list[str] = []
    pos = 0
    while True:
        match = _WITH_OPEN.search(masked, pos)
        if not match:
            out.append(masked[pos:])
            return "".join(out)
        depth, i = 1, match.end()
        while i < len(masked) and depth:
            depth += {"(": 1, ")": -1}.get(masked[i], 0)
            i += 1
        if depth:
            raise ValueError("WITH ( sem o parêntese de fechamento: script malformado")
        inner = masked[match.end() : i - 1]
        if "DISTRIBUTION" in inner.upper():
            out.append(masked[pos : match.start()])
        else:
            out.append(masked[pos:i])
        pos = i


def to_local(sql: str, *, keep_keys: bool = True) -> str:
    masked, saved = _mask(sql)
    if not keep_keys:
        masked = _PRIMARY_KEY_CONSTRAINT.sub("", masked)
    masked = _NOT_ENFORCED.sub("", masked)
    masked = _remove_distribution_with(masked)
    return _unmask(masked, saved)
