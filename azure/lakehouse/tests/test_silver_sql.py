"""Testes da Task 11 (Silver base) e ac5 da Task 13 (menu fora da Silver).

Valida estaticamente o SQL declarativo da camada Silver contra o contrato ODCS:
- ac1: colunas de negócio exatamente iguais ao contrato ODCS (T2), sem customer_id,
       endereço, coordenadas, CNPJ, telefone nem menu_items; metadados técnicos
       `_processed_at` e `_source_system` presentes.
- ac2: nenhum `COALESCE` inventando valor nos arquivos SQL da Silver.
- ac3: política de DELETE declarada (`expect_or_fail` em `order_items`,
       `restaurant_order_status_transitions` e `stock_movements`; demais tabelas
       roteadas para `ctl.deletes_ignorados`).
- ac4: regras bloqueantes (`ON VIOLATION FAIL UPDATE`) vs avisos (`EXPECT` sem
       `ON VIOLATION`) alinhadas à pergunta 9 / contrato ODCS.
- task 13 ac5: `menu_items` não sobe para a Silver.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]
SILVER_DIR = REPO_ROOT / "azure" / "lakehouse" / "pipeline" / "silver"
CONTRACT_PATH = REPO_ROOT / "azure" / "lakehouse" / "contracts" / "silver.odcs.yaml"

HISTORY_TABLES: frozenset[str] = frozenset(
    {
        "order_items",
        "restaurant_order_status_transitions",
        "stock_movements",
    }
)

EXCLUDED_COLUMNS: frozenset[str] = frozenset(
    {
        "customer_id",
        "dropoff_address",
        "dropoff_latitude",
        "dropoff_longitude",
        "address",
        "latitude",
        "longitude",
        "cnpj",
        "phone_number",
        "menu_items",
    }
)

TECHNICAL_METADATA_COLS: frozenset[str] = frozenset({"_processed_at", "_source_system"})


def _load_contract() -> dict[str, Any]:
    return yaml.safe_load(CONTRACT_PATH.read_text(encoding="utf-8"))


def _strip_comments(sql: str) -> str:
    return re.sub(r"--[^\n]*", "", sql)


def _silver_sql_files() -> list[Path]:
    assert SILVER_DIR.is_dir(), f"diretório Silver ausente: {SILVER_DIR}"
    return sorted(SILVER_DIR.glob("*.sql"))


def _extract_projected_aliases(sql: str) -> list[str]:
    """Extrai os aliases (`AS <col>`) da projeção final (CTE `silver_table` ou último SELECT)."""
    clean = _strip_comments(sql)
    # Procura o bloco da CTE `typed_table` / `standardized_table` / `silver_table` ou último SELECT
    # Pegamos todas as cláusulas `AS <ident>` do último bloco SELECT antes de FROM.
    # Nos nossos arquivos Silver, a projeção de saída vive na CTE `standardized_table` + `silver_table`
    # ou no SELECT principal da view/tabela.
    # Para precisão determinística, coletamos colunas explícitas de `SELECT ... FROM` na CTE `final_projection`
    # ou na definição da tabela/view de saída.
    match = re.search(
        r"final_projection\s+AS\s*\(\s*SELECT\s+(.*?)\s+FROM\b",
        clean,
        re.IGNORECASE | re.DOTALL,
    )
    assert match is not None, "CTE `final_projection` obrigatória não encontrada no SQL Silver"
    select_body = match.group(1)
    cols: list[str] = []
    # Divide por vírgulas no nível raiz (fora de parênteses)
    depth = 0
    buf: list[str] = []
    parts: list[str] = []
    for ch in select_body:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif ch == "," and depth == 0:
            parts.append("".join(buf).strip())
            buf = []
            continue
        buf.append(ch)
    if buf:
        parts.append("".join(buf).strip())

    for part in parts:
        alias_m = re.search(r"\bAS\s+([A-Za-z_][A-Za-z0-9_]*)\s*$", part, re.IGNORECASE)
        if alias_m:
            cols.append(alias_m.group(1).lower())
        else:
            ident_m = re.search(r"([A-Za-z_][A-Za-z0-9_]*)\s*$", part)
            if ident_m:
                cols.append(ident_m.group(1).lower())
    return cols


def test_columns_match_contract() -> None:
    """ac1: cada um dos 11 conjuntos Silver projeta exatamente as colunas T2 do ODCS + metadados técnicos."""
    contract = _load_contract()
    tables = {entry["name"]: entry for entry in contract["schema"]}

    for table_name, entry in tables.items():
        sql_path = SILVER_DIR / f"silver_{table_name}.sql"
        assert sql_path.is_file(), f"arquivo Silver ausente: {sql_path}"
        sql = sql_path.read_text(encoding="utf-8")
        clean = _strip_comments(sql)

        assert f"silver.silver_{table_name}" in clean, (
            f"{sql_path.name} deve criar/atualizar `silver.silver_{table_name}`"
        )
        assert "_ab_cdc_" not in clean, (
            f"{sql_path.name} não pode ler colunas nativas `_ab_cdc_*` (contrato canônico `cdc_*`)"
        )
        assert "delta.feature.timestampNtz" in clean or not any(
            str(p.get("physicalType", "")).upper() == "TIMESTAMP_NTZ" for p in entry["properties"]
        ), f"{sql_path.name} usa TIMESTAMP_NTZ sem TBLPROPERTIES delta.feature.timestampNtz"

        projected = _extract_projected_aliases(sql)
        business_cols = [c for c in projected if not c.startswith("_")]
        metadata_cols = {c for c in projected if c.startswith("_") and c != "_cdc_order_key"}

        expected_cols = [p["name"] for p in entry["properties"]]
        assert business_cols == expected_cols, (
            f"silver_{table_name}: colunas de negócio {business_cols} != contrato ODCS {expected_cols}"
        )
        assert TECHNICAL_METADATA_COLS.issubset(metadata_cols), (
            f"silver_{table_name}: metadados técnicos ausentes (esperado {TECHNICAL_METADATA_COLS}, obtido {metadata_cols})"
        )

        for excluded in EXCLUDED_COLUMNS:
            assert not re.search(rf"\b{re.escape(excluded)}\b", clean, re.IGNORECASE), (
                f"silver_{table_name}: coluna proibida `{excluded}` encontrada no SQL Silver"
            )

        if entry.get("loadPattern") == "scd1":
            assert re.search(r"\bAUTO\s+CDC\s+INTO\b", clean, re.IGNORECASE), (
                f"silver_{table_name} é scd1 no contrato e deve usar `AUTO CDC INTO`"
            )
            assert re.search(r"\bSTORED\s+AS\s+SCD\s+TYPE\s+1\b", clean, re.IGNORECASE), (
                f"silver_{table_name} deve declarar `STORED AS SCD TYPE 1`"
            )
        else:
            assert not re.search(r"\bAUTO\s+CDC\s+INTO\b", clean, re.IGNORECASE), (
                f"silver_{table_name} é append_only e não deve usar `AUTO CDC INTO`"
            )


def test_no_coalesce_inventing_values() -> None:
    """ac2: nenhum `COALESCE` ou `NVL`/`IFNULL` nos arquivos SQL da Silver."""
    files = _silver_sql_files()
    assert files, "nenhum arquivo SQL encontrado em pipeline/silver/"
    for sql_path in files:
        clean = _strip_comments(sql_path.read_text(encoding="utf-8"))
        for fn in ("COALESCE", "NVL", "IFNULL"):
            assert not re.search(rf"\b{fn}\s*\(", clean, re.IGNORECASE), (
                f"{sql_path.name} contém `{fn}(`, proibido na Silver (nulos não podem ser inventados)"
            )


def test_delete_policy_declared() -> None:
    """ac3: `d` derruba nas 3 tabelas de histórico; nos 8 demais vai para `ctl.deletes_ignorados`."""
    contract = _load_contract()
    all_tables = {entry["name"] for entry in contract["schema"]}
    non_history_tables = all_tables - HISTORY_TABLES

    for hist in sorted(HISTORY_TABLES):
        sql_path = SILVER_DIR / f"silver_{hist}.sql"
        assert sql_path.is_file(), f"arquivo ausente: {sql_path}"
        clean = _strip_comments(sql_path.read_text(encoding="utf-8"))
        assert re.search(
            r"CONSTRAINT\s+\w+\s+EXPECT\s*\([^)]*cdc_operation\s*(?:<>|!=)\s*'d'[^)]*\)\s*ON\s+VIOLATION\s+FAIL\s+UPDATE",
            clean,
            re.IGNORECASE,
        ), f"silver_{hist}.sql deve bloquear cdc_operation='d' com ON VIOLATION FAIL UPDATE"

    deletes_sql_path = SILVER_DIR / "ctl_deletes_ignorados.sql"
    assert deletes_sql_path.is_file(), f"arquivo de auditoria de deletes ausente: {deletes_sql_path}"
    deletes_clean = _strip_comments(deletes_sql_path.read_text(encoding="utf-8"))
    assert "ctl.deletes_ignorados" in deletes_clean, "deve criar `ctl.deletes_ignorados`"

    for table_name in sorted(non_history_tables):
        assert f"bronze.bronze_{table_name}" in deletes_clean, (
            f"ctl_deletes_ignorados.sql deve capturar deletes de `bronze.bronze_{table_name}`"
        )
        # E a própria tabela Silver não aplica delete na v1 (filtra cdc_operation <> 'd')
        sql_path = SILVER_DIR / f"silver_{table_name}.sql"
        clean = _strip_comments(sql_path.read_text(encoding="utf-8"))
        assert re.search(r"cdc_operation\s*(?:<>|!=)\s*'d'", clean, re.IGNORECASE), (
            f"silver_{table_name}.sql deve filtrar `cdc_operation <> 'd'` (nenhum delete aplicado na v1)"
        )


def test_expectations_blocking_vs_warning() -> None:
    """ac4: regras bloqueantes usam `ON VIOLATION FAIL UPDATE`; avisos usam `EXPECT` sem DROP/FAIL."""
    files = _silver_sql_files()
    assert files, "nenhum arquivo SQL encontrado em pipeline/silver/"

    all_clean = "\n".join(_strip_comments(p.read_text(encoding="utf-8")) for p in files)

    # Nenhum descarte silencioso (ON VIOLATION DROP ROW é proibido pelo contrato)
    assert not re.search(r"ON\s+VIOLATION\s+DROP\s+ROW", all_clean, re.IGNORECASE), (
        "descarte silencioso (`ON VIOLATION DROP ROW`) é proibido na Silver"
    )

    # Regras bloqueantes obrigatórias presentes nos conjuntos certos
    items_sql = _strip_comments((SILVER_DIR / "silver_order_items.sql").read_text(encoding="utf-8"))
    assert re.search(
        r"CONSTRAINT\s+\w+\s+EXPECT\s*\([^)]*unit_price\s*>=\s*0[^)]*\)\s*ON\s+VIOLATION\s+FAIL\s+UPDATE",
        items_sql,
        re.IGNORECASE,
    ), "silver_order_items.sql deve bloquear unit_price negativo ou nulo"
    assert re.search(
        r"CONSTRAINT\s+\w+\s+EXPECT\s*\([^)]*total_amount\s*>=\s*0[^)]*\)\s*ON\s+VIOLATION\s+FAIL\s+UPDATE",
        items_sql,
        re.IGNORECASE,
    ), "silver_order_items.sql deve bloquear total_amount negativo ou nulo"

    ro_sql = _strip_comments((SILVER_DIR / "silver_restaurant_orders.sql").read_text(encoding="utf-8"))
    assert re.search(
        r"CONSTRAINT\s+\w+\s+EXPECT\s*\([^)]*restaurant_order_id\s+IS\s+NOT\s+NULL[^)]*\)\s*ON\s+VIOLATION\s+FAIL\s+UPDATE",
        ro_sql,
        re.IGNORECASE,
    ), "silver_restaurant_orders.sql deve bloquear PK nula"
    assert re.search(
        r"CONSTRAINT\s+\w+\s+EXPECT\s*\([^)]*status\s+IN\s*\([^)]+\)[^)]*\)\s*ON\s+VIOLATION\s+FAIL\s+UPDATE",
        ro_sql,
        re.IGNORECASE,
    ), "silver_restaurant_orders.sql deve validar domínio de status bloqueante"

    # Regras de aviso (EXPECT sem ON VIOLATION) presentes para texto fora do padrão (ex.: UF, horário HH:MM)
    cities_sql = _strip_comments((SILVER_DIR / "silver_cities.sql").read_text(encoding="utf-8"))
    assert re.search(
        r"CONSTRAINT\s+\w+\s+EXPECT\s*\([^)]*state_code[^)]*RLIKE[^)]*\)\s*(?:,|\))",
        cities_sql,
        re.IGNORECASE,
    ), "silver_cities.sql deve ter aviso EXPECT (sem FAIL/DROP) para formato de state_code (UF)"


def test_menu_not_in_silver() -> None:
    """Task 13 ac5: `menu_items` (cardápio do perfil MongoDB) não sobe para nenhum SQL da Silver."""
    files = _silver_sql_files()
    assert files, "nenhum arquivo SQL encontrado em pipeline/silver/"
    for sql_path in files:
        clean = _strip_comments(sql_path.read_text(encoding="utf-8"))
        assert not re.search(r"\bmenu_items\b", clean, re.IGNORECASE), (
            f"{sql_path.name} referencia `menu_items`, que deve ficar só na Bronze"
        )
