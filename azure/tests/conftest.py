"""Caminhos de importação dos testes do Warehouse Azure.

Responde: "como os testes de azure/tests importam `config` (kernel do harness) e `warehouse_tools`?"
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

for entry in (REPO_ROOT, REPO_ROOT / "azure" / "src"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

try:
    import sqlglot  # noqa: F401  (usado pelo lint em warehouse_tools.sql_lint)
except ImportError as exc:  # falha com instrução clara, em vez de pular testes em silêncio
    raise ImportError(
        "sqlglot ausente: instale as dependências de teste do Warehouse Azure com "
        "`pip install -r azure/requirements-test.txt`"
    ) from exc
