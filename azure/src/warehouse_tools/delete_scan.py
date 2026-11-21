"""Procura DELETE/TRUNCATE/DROP no simulador e no gerador (somente leitura de código).

Responde: "alguma tabela pequena (cities, customers, drivers) recebe DELETE na origem?". Isso decide se o
Airbyte precisa de *full refresh* periódico dessas tabelas (US 33): o cursor `UPDATED_AT` do Oracle e o CDC
do Postgres só enxergam exclusões em condições específicas.

Cobre `DELETE [FROM] t`, `TRUNCATE [TABLE] t`, `DROP TABLE t`, `.delete(` de driver/ORM, a operação `delete`
do ShadowTraffic e literais SQL concatenados. Quando a tabela não é identificável (f-string, parâmetro), o achado
vira `<dinamico:arquivo>`, que conta como achado. Limite: exclusão manual por um DBA na origem não é coberta.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path

SMALL_TABLES = {"cities", "customers", "drivers"}

_TARGET = r"[\"`\\]*(?:[A-Za-z_]\w*\.[\"`\\]*)?(?P<name>[A-Za-z_]\w*|[{%:?$]\w*)"
_SQL_STATEMENTS = (
    re.compile(rf"\bDELETE\s+FROM\s+{_TARGET}", re.IGNORECASE),
    re.compile(rf"\bDELETE\s+(?!FROM\b){_TARGET}\s+WHERE\b", re.IGNORECASE),
    re.compile(rf"\bTRUNCATE(?:\s+TABLE)?\s+{_TARGET}", re.IGNORECASE),
    re.compile(rf"\bDROP\s+TABLE(?:\s+IF\s+EXISTS)?\s+{_TARGET}", re.IGNORECASE),
)
_DRIVER_DELETE = re.compile(r"\.delete\(", re.IGNORECASE)
_SHADOWTRAFFIC_DELETE = re.compile(r"\"op\"\s*:\s*\"delete\"", re.IGNORECASE)
_ADJACENT_LITERALS = re.compile(r"\"\s*\"")
_DYNAMIC_START = "{%:?$"

SCAN_GLOBS = (
    ("shared/gen/simulator", "**/*.py"),
    ("shared/gen/checks", "**/*.sql"),
    ("shared/gen/checks", "**/*.py"),
    ("shared/gen/reference", "**/*.sql"),
    ("shared/gen/reference", "**/*.py"),
    ("shared/gen/unified", "uber-eats.json.template"),
    ("shared/gen", "setup-configs.ps1"),
)


def _table_key(name: str, filename: str) -> str:
    return f"<dinamico:{filename}>" if name[0] in _DYNAMIC_START else name.lower()


def scan_deletes(paths: Iterable[Path]) -> dict[str, list[str]]:
    """Mapa tabela -> arquivos com exclusão; chaves especiais `<dinamico:...>`, `<driver-delete:...>`, `<shadowtraffic:...>`."""
    found: dict[str, list[str]] = {}
    for path in paths:
        raw = path.read_text(encoding="utf-8")
        text = _ADJACENT_LITERALS.sub(
            "", raw
        )  # junta literais concatenados: "DELETE FROM " "customers"
        for pattern in _SQL_STATEMENTS:
            for match in pattern.finditer(text):
                found.setdefault(_table_key(match.group("name"), path.name), []).append(path.name)
        if _DRIVER_DELETE.search(raw):
            found.setdefault(f"<driver-delete:{path.name}>", []).append(path.name)
        if _SHADOWTRAFFIC_DELETE.search(raw):
            found.setdefault(f"<shadowtraffic:{path.name}>", []).append(path.name)
    return found


def scanned_files(repo_root: Path) -> list[Path]:
    """Arquivos varridos; os testes provam que o escopo real é lido (um escopo vazio passaria em silêncio)."""
    files: list[Path] = []
    for base, pattern in SCAN_GLOBS:
        files.extend(sorted((repo_root / base).glob(pattern)))
    return [p for p in files if p.is_file() and "__pycache__" not in p.parts]


def scan_repo(repo_root: Path) -> dict[str, list[str]]:
    return scan_deletes(scanned_files(repo_root))
