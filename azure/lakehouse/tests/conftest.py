"""Caminhos de importação dos testes do Lakehouse (azure/lakehouse/tests)."""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SRC = REPO_ROOT / "azure" / "lakehouse" / "src"

for entry in (REPO_ROOT, SRC):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))
