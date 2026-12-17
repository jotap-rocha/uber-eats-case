"""Testes da Task 14 (Gold G1 e conferências A1 a A5).

Cobre:
- ac1: `gold.gold_atendimentos_perdidos` possui todas as colunas obrigatórias
       (valor, causa, responsável, horário, posição na janela e tamanho),
       comentários de tabela e de 100% das colunas, corte em `cutoff_ts`,
       e nenhum `current_timestamp()` em valor de negócio.
- Verifica também que o script de conferência A1–A5 existe e usa `IS NOT DISTINCT FROM`
  no A2 (ac3).
"""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
G1_SQL = REPO_ROOT / "azure" / "lakehouse" / "pipeline" / "gold" / "gold_atendimentos_perdidos.sql"
CONF_A1_A5 = REPO_ROOT / "azure" / "lakehouse" / "conferencias" / "gold_g1_a1_a5_check.sql"

REQUIRED_G1_COLUMNS: tuple[str, ...] = (
    "restaurant_order_id",
    "order_id",
    "restaurant_id",
    "city_id",
    "status",
    "delivery_status",
    "is_lost",
    "is_cascata",
    "is_entrega_falhada",
    "raw_reason",
    "effective_reason",
    "causa",
    "responsavel",
    "controlavel",
    "terminal_at",
    "ano_mes",
    "valor_itens",
    "qtd_itens",
    "posicao_janela",
    "minutos_ate_fim_janela",
    "minutos_ate_proxima_janela",
)


def _strip_comments(sql: str) -> str:
    return re.sub(r"--[^\n]*", "", sql)


def test_columns_and_comments() -> None:
    """ac1: G1 declara todas as colunas de negócio com 100% de comentários de tabela e coluna."""
    assert G1_SQL.is_file(), f"arquivo Gold G1 ausente: {G1_SQL}"
    sql = G1_SQL.read_text(encoding="utf-8")
    clean = _strip_comments(sql)

    assert "gold.gold_atendimentos_perdidos" in clean, (
        "deve criar `gold.gold_atendimentos_perdidos`"
    )
    assert re.search(r'\bCOMMENT\s+"[^"]+"|\bCOMMENT\s+\'[^\']+\'', clean), (
        "tabela Gold G1 deve possuir COMMENT de tabela"
    )
    assert "delta.feature.timestampNtz" in clean, (
        "Gold G1 usa TIMESTAMP_NTZ e deve declarar delta.feature.timestampNtz"
    )
    assert "cutoff_ts" in clean, "Gold G1 deve filtrar pelo parâmetro `${cutoff_ts}`"

    # Extrai o bloco de definição de colunas da tabela/materialized view
    schema_match = re.search(
        r"CREATE\s+OR\s+REFRESH\s+MATERIALIZED\s+VIEW\s+gold\.gold_atendimentos_perdidos\s*\((.*?)\n\)\s*COMMENT\s+\"",
        clean,
        re.IGNORECASE | re.DOTALL,
    )
    assert schema_match is not None, (
        "Gold G1 deve declarar explicitamente o schema com COMMENT por coluna antes do COMMENT da tabela"
    )
    col_block = schema_match.group(1)

    # Cada coluna declarada (exceto CONSTRAINT) precisa ter COMMENT '...'
    declared_cols: dict[str, str] = {}
    for line in col_block.splitlines():
        line = line.strip().rstrip(",")
        if not line or line.upper().startswith("CONSTRAINT"):
            continue
        col_m = re.match(
            r"^([a-z_][a-z0-9_]*)\s+([A-Z0-9_(),\s]+?)\s+COMMENT\s+'([^']+)'$",
            line,
            re.IGNORECASE,
        )
        assert col_m is not None, f"coluna sem COMMENT explícito na G1: {line!r}"
        declared_cols[col_m.group(1).lower()] = col_m.group(3)

    for col in REQUIRED_G1_COLUMNS:
        assert col in declared_cols, f"coluna obrigatória ausente na G1: {col}"
        assert len(declared_cols[col].strip()) >= 5, f"comentário curto demais em {col}"

    # Nenhum current_timestamp() em valor de negócio (nem em terminal_at/ano_mes/valor_itens)
    assert not re.search(r"current_timestamp\s*\(\s*\)\s+AS\s+(?!_)", clean, re.IGNORECASE), (
        "current_timestamp() não pode ser usado em coluna de negócio na Gold G1"
    )

    # Conferência A1–A5 presente e A2 usa IS NOT DISTINCT FROM
    assert CONF_A1_A5.is_file(), f"conferência A1-A5 ausente: {CONF_A1_A5}"
    conf_clean = _strip_comments(CONF_A1_A5.read_text(encoding="utf-8"))
    assert "IS NOT DISTINCT FROM" in conf_clean.upper(), (
        "conferência A2 deve usar junção `IS NOT DISTINCT FROM`"
    )
    for aid in ("A1", "A2", "A3", "A4", "A5"):
        assert aid in conf_clean, f"conferência {aid} ausente em {CONF_A1_A5.name}"
