"""Testes da Task 15 (Gold G3 — rupturas de estoque e conferência A7).

Cobre:
- ac2: `gold.gold_rupturas_estoque` tem grão `(restaurant_order_id, stock_item_id)`,
       agrega o mesmo insumo em dois itens do mesmo atendimento (`GROUP BY ... stock_item_id`)
       antes da comparação `saldo_disponivel < necessario`, e exclui o próprio atendimento
       rejeitado do comprometido.
- ac5: comentários de tabela e de 100% das colunas da G3.
- Verifica também que a conferência A7 (`gold_g3_a7_check.sql`) valida premissa do saldo
  e comparação `minutos_ate_reposicao` (nulo = nulo, nunca zero).
"""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
G3_SQL = REPO_ROOT / "azure" / "lakehouse" / "pipeline" / "gold" / "gold_rupturas_estoque.sql"
CONF_A7 = REPO_ROOT / "azure" / "lakehouse" / "conferencias" / "gold_g3_a7_check.sql"

REQUIRED_G3_COLUMNS: tuple[str, ...] = (
    "restaurant_order_id",
    "restaurant_id",
    "stock_item_id",
    "rejected_at",
    "saldo_fisico",
    "comprometido",
    "saldo_disponivel",
    "necessario",
    "minutos_ate_reposicao",
)


def _strip_comments(sql: str) -> str:
    return re.sub(r"--[^\n]*", "", sql)


def test_grain_one_row_per_missing_item() -> None:
    """ac2: grão (restaurant_order_id, stock_item_id), agregação de insumos por atendimento e fronteira `<`."""
    assert G3_SQL.is_file(), f"arquivo Gold G3 ausente: {G3_SQL}"
    clean = _strip_comments(G3_SQL.read_text(encoding="utf-8"))

    assert "gold.gold_rupturas_estoque" in clean
    assert "out_of_stock" in clean, "G3 deve filtrar rejeições por `out_of_stock`"
    assert re.search(
        r"SUM\s*\(\s*pr\.quantity\s*\*\s*oi\.quantity\s*\)", clean, re.IGNORECASE
    ), "G3 deve agregar o mesmo insumo em múltiplos itens do atendimento (`SUM(pr.quantity * oi.quantity)`)"
    assert re.search(
        r"GROUP\s+BY\s+[^\n;]*restaurant_order_id[^\n;]*stock_item_id", clean, re.IGNORECASE
    ), "G3 deve agrupar demanda necessária por (restaurant_order_id, stock_item_id)"
    assert re.search(r"\(\s*saldo_fisico\s*-\s*comprometido\s*\)\s*<\s*necessario", clean, re.IGNORECASE), (
        "G3 deve aplicar a fronteira estrita `(saldo_fisico - comprometido) < necessario`"
    )
    assert re.search(r"accepted_at\s+IS\s+NOT\s+NULL", clean, re.IGNORECASE), (
        "comprometido considera somente atendimentos aceitos (rejeitado não conta no próprio comprometido)"
    )

    assert CONF_A7.is_file(), f"conferência A7 ausente: {CONF_A7}"
    conf_clean = _strip_comments(CONF_A7.read_text(encoding="utf-8"))
    assert "IS DISTINCT FROM" in conf_clean.upper(), (
        "A7 deve comparar `minutos_ate_reposicao` com IS DISTINCT FROM (nulo = nulo, nunca zero)"
    )
    assert "quantity_on_hand" in conf_clean, "A7 deve validar premissa do saldo contra stock_items.quantity_on_hand"


def test_columns_and_comments() -> None:
    """ac5: comentários de tabela e de 100% das colunas da G3."""
    assert G3_SQL.is_file(), f"arquivo Gold G3 ausente: {G3_SQL}"
    clean = _strip_comments(G3_SQL.read_text(encoding="utf-8"))

    assert "delta.feature.timestampNtz" in clean
    schema_match = re.search(
        r"CREATE\s+OR\s+REFRESH\s+MATERIALIZED\s+VIEW\s+gold\.gold_rupturas_estoque\s*\((.*?)\n\)\s*COMMENT\s+\"",
        clean,
        re.IGNORECASE | re.DOTALL,
    )
    assert schema_match is not None, "G3 deve declarar schema explícito com COMMENT em cada coluna"
    col_block = schema_match.group(1)

    declared: dict[str, str] = {}
    for line in col_block.splitlines():
        line = line.strip().rstrip(",")
        if not line or line.upper().startswith("CONSTRAINT"):
            continue
        m = re.match(r"^([a-z_][a-z0-9_]*)\s+([A-Z0-9_(),\s]+?)\s+COMMENT\s+'([^']+)'$", line, re.IGNORECASE)
        assert m is not None, f"coluna sem COMMENT explícito na G3: {line!r}"
        declared[m.group(1).lower()] = m.group(3)

    for col in REQUIRED_G3_COLUMNS:
        assert col in declared, f"coluna obrigatória ausente na G3: {col}"
        assert len(declared[col].strip()) >= 5
