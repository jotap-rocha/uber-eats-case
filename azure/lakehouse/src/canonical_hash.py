"""Hash canônico determinístico para conferência A9 (Task 17 ac2).

Calcula SHA-256 sobre um conjunto de registros de forma independente da ordem das linhas,
normalizando nulos, timestamps e decimais, e removendo colunas voláteis técnicas
(`_ingested_at`, `_processed_at`, `_captured_at`, `executado_em`).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping
from datetime import date, datetime
from decimal import Decimal
from typing import Any

DEFAULT_VOLATILE_COLUMNS: frozenset[str] = frozenset(
    {"_ingested_at", "_processed_at", "_captured_at", "executado_em"}
)


def _normalize_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, Decimal):
        return format(value.normalize(), "f")
    if isinstance(value, datetime):
        return value.replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(value, date):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, float):
        return f"{value:.12g}"
    if isinstance(value, str):
        return value.strip()
    return value


def canonical_table_hash(
    rows: Iterable[Mapping[str, Any]],
    volatile_columns: frozenset[str] = DEFAULT_VOLATILE_COLUMNS,
) -> str:
    """Retorna SHA-256 hex canônico de `rows`, invariante à ordem de linhas e colunas voláteis."""
    normalized_lines: list[str] = []
    for row in rows:
        clean_row = {
            k: _normalize_value(v)
            for k, v in sorted(row.items())
            if k not in volatile_columns
        }
        normalized_lines.append(
            json.dumps(clean_row, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        )
    normalized_lines.sort()
    hasher = hashlib.sha256()
    for line in normalized_lines:
        hasher.update(line.encode("utf-8"))
        hasher.update(b"\n")
    return hasher.hexdigest()
