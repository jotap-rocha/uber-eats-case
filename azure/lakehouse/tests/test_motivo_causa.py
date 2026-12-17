"""Testes da Task 12 (Silver: causa, cascata e entrega falhada).

Cobre:
- ac1: `ctl.motivo_causa` contém exatamente os 8 motivos da seção 2 dos objetivos,
       com causa, responsável e controlável corretos.
- ac2: nenhum `CASE` espalhado define causa/responsável/controlável fora de `ctl.motivo_causa`.
- Valida também que `silver_atendimentos_causa.sql` declara `ON VIOLATION FAIL UPDATE`
  para cascata sem causa válida (ac4) e restrição de entrega falhada somente em `picked_up` (ac5).
"""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
PIPELINE_DIR = REPO_ROOT / "azure" / "lakehouse" / "pipeline"
SILVER_DIR = PIPELINE_DIR / "silver"
MOTIVO_SQL = SILVER_DIR / "ctl_motivo_causa.sql"
CAUSA_SQL = SILVER_DIR / "silver_atendimentos_causa.sql"

EXPECTED_MOTIVOS: dict[str, tuple[str, str, bool]] = {
    "out_of_stock": ("falta_de_estoque", "restaurante", True),
    "restaurant_late": ("atraso_do_restaurante", "restaurante", True),
    "restaurant_declined": ("recusa_ou_problema_do_restaurante", "restaurante", True),
    "restaurant_issue": ("recusa_ou_problema_do_restaurante", "restaurante", True),
    "analysis_timeout": ("restaurante_nao_respondeu", "restaurante", True),
    "driver_unable": ("falha_na_entrega", "plataforma", True),
    "customer_request": ("desistencia", "cliente", False),
    "customer_absent": ("cliente_ausente", "cliente", False),
}

CAUSE_NAMES: tuple[str, ...] = tuple(sorted({v[0] for v in EXPECTED_MOTIVOS.values()}))


def _strip_comments(sql: str) -> str:
    return re.sub(r"--[^\n]*", "", sql)


def test_table_matches_objectives_section2() -> None:
    """ac1: `ctl.motivo_causa` define exatamente os 8 motivos com causa, responsável e controlável."""
    assert MOTIVO_SQL.is_file(), f"arquivo ausente: {MOTIVO_SQL}"
    clean = _strip_comments(MOTIVO_SQL.read_text(encoding="utf-8"))
    assert "ctl.motivo_causa" in clean, "deve criar `ctl.motivo_causa`"

    row_pattern = re.compile(
        r"\(\s*'([a-z_]+)'\s*,\s*'([a-z_]+)'\s*,\s*'([a-z_]+)'\s*,\s*(true|false)\s*\)",
        re.IGNORECASE,
    )
    found: dict[str, tuple[str, str, bool]] = {}
    for m in row_pattern.finditer(clean):
        motivo, causa, resp, ctrl = m.group(1), m.group(2), m.group(3), m.group(4).lower() == "true"
        assert motivo not in found, f"motivo duplicado em ctl.motivo_causa: {motivo}"
        found[motivo] = (causa, resp, ctrl)

    assert found == EXPECTED_MOTIVOS, (
        f"ctl.motivo_causa diverge da seção 2:\nobtido={found}\nesperado={EXPECTED_MOTIVOS}"
    )


def test_no_scattered_case_for_cause() -> None:
    """ac2: nenhum SQL do pipeline fora de `ctl_motivo_causa.sql` define causa via CASE ou literais de causa."""
    assert CAUSA_SQL.is_file(), f"arquivo ausente: {CAUSA_SQL}"

    for sql_path in sorted(PIPELINE_DIR.rglob("*.sql")):
        if sql_path.resolve() == MOTIVO_SQL.resolve():
            continue
        clean = _strip_comments(sql_path.read_text(encoding="utf-8"))
        for cause_literal in CAUSE_NAMES:
            assert f"'{cause_literal}'" not in clean, (
                f"{sql_path.name} contém literal de causa `'{cause_literal}'` fora de ctl.motivo_causa"
            )

    # Verifica que silver_atendimentos_causa faz JOIN com ctl.motivo_causa e aplica bloqueios de ac4/ac5
    causa_clean = _strip_comments(CAUSA_SQL.read_text(encoding="utf-8"))
    assert "ctl.motivo_causa" in causa_clean, "silver_atendimentos_causa deve fazer JOIN com ctl.motivo_causa"
    assert "other_restaurant_dropped" in causa_clean, "silver_atendimentos_causa deve resolver cascata RN-34"
    assert re.search(
        r"CONSTRAINT\s+silver_ac_cascade_has_valid_cause\s+EXPECT\s*\(.*?is_cascata.*?\)\s*ON\s+VIOLATION\s+FAIL\s+UPDATE",
        causa_clean,
        re.IGNORECASE | re.DOTALL,
    ), "ac4: cascata sem causa válida deve bloquear com ON VIOLATION FAIL UPDATE"
    assert re.search(
        r"CONSTRAINT\s+\w+\s+EXPECT\s*\([^)]*is_entrega_falhada[^)]*picked_up[^)]*\)\s*ON\s+VIOLATION\s+FAIL\s+UPDATE",
        causa_clean,
        re.IGNORECASE,
    ), "ac5: entrega falhada deve restringir perda somente a status='picked_up'"
