"""Task 14: a modelagem do `dw` cobre os indicadores dos objetivos e declara política de período e granularidade.

Responde: "a modelagem (azure/docs/MODELAGEM_DW.md) mapeia cada indicador a colunas que existem no modelo físico?".
Gate leve: só lê documentos, sem banco.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
MODELAGEM = REPO_ROOT / "azure" / "docs" / "MODELAGEM_DW.md"
OBJETIVOS = REPO_ROOT / "shared" / "docs" / "OBJETIVOS_DE_NEGOCIO_POR_ARQUITETURA.md"
FISICO = REPO_ROOT / "shared" / "docs" / "modelagem" / "04-modelo-fisico.md"
ADR_PERIODO = REPO_ROOT / "docs" / "adr" / "018-fechamento-diario-e-reabertura-de-periodo.md"


def _bloco(tag: str) -> dict:
    texto = MODELAGEM.read_text(encoding="utf-8")
    achado = re.search(
        rf"<!-- {tag}:inicio -->\s*```json\s*(.*?)\s*```\s*<!-- {tag}:fim -->", texto, re.DOTALL
    )
    assert achado, f"bloco {tag} ausente"
    return json.loads(achado.group(1))


def _indicadores_dos_objetivos() -> list[str]:
    """Primeira coluna da tabela de indicadores da seção 1 (Warehouse)."""
    texto = OBJETIVOS.read_text(encoding="utf-8")
    secao = texto.split("## 1. Warehouse", 1)[1].split("\n## 2.", 1)[0]
    tabela = secao.split("### Indicadores", 1)[1].split("###", 1)[0]
    linhas = [x for x in tabela.splitlines() if x.startswith("|")]
    return [x.split("|")[1].strip() for x in linhas[2:]]  # pula cabeçalho e separador


def _colunas_do_modelo_fisico() -> set[str]:
    """`tabela.coluna` de todo `CREATE TABLE` do DDL do Postgres (F1)."""
    texto = FISICO.read_text(encoding="utf-8")
    colunas: set[str] = set()
    for tabela, corpo in re.findall(r"CREATE TABLE (\w+) \((.*?)\n\);", texto, re.DOTALL):
        for linha in corpo.splitlines():
            m = re.match(r"\s{2}(\w+)\s+\w", linha)
            if m and m.group(1).upper() not in {"CONSTRAINT", "UNIQUE", "PRIMARY", "CHECK"}:
                colunas.add(f"{tabela}.{m.group(1)}")
    return colunas


def test_every_indicator_mapped() -> None:
    """ac1: os oito indicadores dos objetivos estão mapeados, e toda coluna de origem existe no DDL."""
    mapeados = {i["nome"]: i for i in _bloco("dw-indicadores")["indicadores"]}
    esperados = _indicadores_dos_objetivos()
    assert len(esperados) == 8, esperados
    assert set(mapeados) == set(esperados)

    existentes = _colunas_do_modelo_fisico()
    for nome, indicador in mapeados.items():
        assert indicador["tabela_dw"].startswith("dw."), nome
        assert indicador["colunas_dw"], nome
        assert indicador["formula"], nome
        for fonte in indicador["fonte"]:
            assert fonte in existentes, f"{nome}: {fonte} não existe no modelo físico"


def test_period_policy_present() -> None:
    """ac2: fechamento, dado tardio, reabertura e a precisão/escala por campo monetário estão escritos."""
    texto = MODELAGEM.read_text(encoding="utf-8")
    for termo in (
        "Política de fechamento e reabertura de período",
        "Fechamento (D-1)",
        "watermark",
        "Dado tardio",
        "restatement",
        "`reaberto`",
        "E. South America Standard Time",
    ):
        assert termo in texto, f"falta: {termo}"
    assert ADR_PERIODO.exists()

    campos = _bloco("dw-precisao")["campos"]
    assert campos
    tipos = {c["tipo"] for c in campos}
    assert {"DECIMAL(12,2)", "DECIMAL(5,4)", "DECIMAL(38,2)"} <= tipos
    assert not any("FLOAT" in c["tipo"].upper() for c in campos)


def test_oracle_scd2_granularity_declared() -> None:
    """ac3: a granularidade por sync do SCD2 do Oracle está declarada, sem prometer histórico fiel."""
    texto = MODELAGEM.read_text(encoding="utf-8")
    assert "por intervalo entre syncs" in texto
    assert 'não é "histórico fiel"' in texto
    assert "US 63" in texto
