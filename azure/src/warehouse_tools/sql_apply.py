"""Aplica scripts T-SQL numerados de azure/sql/ num SQL Server local (gate pesado).

Responde: "como rodo os scripts do Synapse no container de teste?". Adapta o dialeto (`tsql_local.to_local`),
separa os lotes `GO` e executa um a um. Só serve ao container descartável: no Synapse real os scripts vão pelo
`sqlcmd`, pela esteira (estrutura) e nunca por aqui.

`keep_keys=False` aplica sem as chaves primárias, como no Synapse (onde `NOT ENFORCED` não impõe nada).
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from warehouse_tools.sql_lint import NUMBERED_SCRIPT
from warehouse_tools.tsql_local import split_batches, to_local


class Cursor(Protocol):
    def execute(self, operation: str) -> object: ...


def numbered_scripts(sql_dir: Path) -> list[Path]:
    """Scripts `NNN_nome.sql` em ordem numérica; os legados sem número ficam de fora."""
    return sorted(p for p in sql_dir.glob("*.sql") if NUMBERED_SCRIPT.match(p.name))


def apply_script(cursor: Cursor, sql: str, *, keep_keys: bool = True) -> int:
    """Executa os lotes do script (já adaptado ao SQL Server local) e devolve quantos lotes rodaram."""
    batches = split_batches(to_local(sql, keep_keys=keep_keys))
    for batch in batches:
        cursor.execute(batch)
    return len(batches)


def apply_numbered_scripts(cursor: Cursor, sql_dir: Path, *, keep_keys: bool = True) -> list[str]:
    """Aplica todos os scripts numerados, na ordem. Devolve os nomes aplicados."""
    applied: list[str] = []
    for path in numbered_scripts(sql_dir):
        apply_script(cursor, path.read_text(encoding="utf-8"), keep_keys=keep_keys)
        applied.append(path.name)
    return applied
