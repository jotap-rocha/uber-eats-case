"""Testes da prova local do Airbyte (task 09).

Responde: "o relatório da prova (azure/docs/PROVA_LOCAL_AIRBYTE.md) cumpre os critérios que dá para
checar sem rede?" Não fala com Docker nem com o Airbyte: lê o bloco JSON de evidência do relatório.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
RELATORIO = REPO_ROOT / "azure" / "docs" / "PROVA_LOCAL_AIRBYTE.md"
LOGS_09 = REPO_ROOT / ".claude" / "projetos" / "azure-warehouse" / "evidencias" / "logs" / "09"

BLOCO = re.compile(
    r"<!-- prova-airbyte:inicio -->\s*```json\s*(.*?)\s*```\s*<!-- prova-airbyte:fim -->", re.DOTALL
)

# Sentinelas de linha crua de pessoa: campo de `users`/`drivers` com valor, e e-mail.
SENTINELAS = (
    re.compile(r'"(EMAIL|FIRST_NAME|LAST_NAME|PHONE_NUMBER|LICENSE_NUMBER|LICENSE_PLATE)"\s*:\s*"'),
    re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"),
)


def _texto() -> str:
    return RELATORIO.read_text(encoding="utf-8")


def _evidencia() -> dict:
    achado = BLOCO.search(_texto())
    assert achado, "bloco prova-airbyte ausente no relatório"
    return json.loads(achado.group(1))


def test_docker_space_check() -> None:
    """ac1: checagem de espaço feita só por leitura, com folga no disco do Docker e no host."""
    espaco = _evidencia()["docker_space"]
    assert espaco["checagem_somente_leitura"] is True
    assert espaco["livre_gb"] >= 50
    assert espaco["livre_no_host_c_gb"] >= 50


def test_sync_completed() -> None:
    """ac2: o histórico completo só conta quando o relatório o declara concluído."""
    ac2 = _evidencia()["ac2"]
    if ac2["status"] != "concluido":
        pytest.skip(
            "ac2 pendente: só amostras foram sincronizadas; o sync completo do histórico é a "
            "ingestão de produção (decisão do usuário, task 09)"
        )
    assert _evidencia()["memoria"]["oom_killed"] is False


def test_contract_documented() -> None:
    """ac3: envelope, mapeamento `_ab_cdc_*`→`cdc_*`, snapshot vira `u`, Oracle por cursor e SCD2 (US 63)."""
    texto = _texto()
    for termo in (
        "_airbyte_data",
        "_ab_cdc_updated_at",
        "_ab_cdc_lsn",
        "_ab_cdc_deleted_at",
        "cdc_commit_ts",
        "cdc_sequence",
        "cdc_operation",
        "cdc_source_system",
        "snapshot vira `u`",
        "ADR 017",
        "UPDATED_AT",
        "Granularidade do SCD2 do Oracle (US 63)",
    ):
        assert termo in texto, f"relatório não cobre: {termo}"


def test_no_raw_records() -> None:
    """ac4: relatório e logs da task não têm linha crua de pessoa (campo com valor, e-mail)."""
    arquivos = [RELATORIO]
    if LOGS_09.is_dir():
        arquivos += [p for p in LOGS_09.rglob("*") if p.is_file()]
    for arquivo in arquivos:
        conteudo = arquivo.read_text(encoding="utf-8", errors="replace")
        for padrao in SENTINELAS:
            assert not padrao.search(conteudo), f"{arquivo.name} casa {padrao.pattern}"


def test_heartbeat_keeps_offset_with_slot() -> None:
    """Achado do ac5: com heartbeat, o offset salvo acompanha o slot sem ajuste manual."""
    hb = _evidencia()["heartbeat"]
    assert hb["aplicado"] is True
    assert hb["estado_igual_ao_slot"] is True
    assert hb["ajuste_manual_no_ultimo_sync"] is False
    assert len(hb["syncs_apos_heartbeat"]) >= 2


def test_two_syncs_one_slot() -> None:
    """ac5: dois syncs separados, com alteração entre eles, no mesmo slot (nunca removido)."""
    ev = _evidencia()
    assert ev["slot"]["removido"] is False
    assert ev["slot"]["syncs_com_o_mesmo_slot"] >= 2
    primeiro, segundo = ev["syncs_postgres"][:2]
    assert primeiro["job"] != segundo["job"]
    assert segundo["registros"] >= 1  # a alteração feita entre os syncs foi capturada
    assert segundo["registros"] < primeiro["registros"]  # sem refazer o snapshot
