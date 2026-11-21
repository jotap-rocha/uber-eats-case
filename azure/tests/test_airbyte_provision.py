"""Task 09: provisionamento do Airbyte local pela convenção de nomes, sem expor segredo.

Tudo com `post` simulado e `.env` temporário: nenhuma chamada ao Airbyte nem aos bancos.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest
from warehouse_tools import airbyte_provision as ap

PG_PASS = "pgSenha#Secreta1"
ORA_PASS = "oraSenha#Secreta2"

ENV = {
    "POSTGRES_PORT": "5432",
    "POSTGRES_DB": "ubereats_db",
    "POSTGRES_HOST": "postgres-ubereats",
    "POSTGRES_AIRBYTE_USER": "airbyte_user",
    "POSTGRES_AIRBYTE_PASSWORD": PG_PASS,
    "ORACLE_PORT": "1521",
    "ORACLE_SERVICE": "FREEPDB1",
    "ORACLE_HOST": "oracle-ubereats",
    "ORACLE_AIRBYTE_USER": "airbyte_user",
    "ORACLE_AIRBYTE_PASSWORD": ORA_PASS,
}


class FakeAirbyte:
    """Simula os endpoints usados; guarda as chamadas de escrita para conferir."""

    def __init__(self, existing_sources: dict[str, str] | None = None) -> None:
        self.existing_sources = existing_sources or {}
        self.writes: list[tuple[str, dict[str, Any]]] = []

    def __call__(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        if path == "/api/v1/source_definitions/list":
            return {
                "sourceDefinitions": [
                    {"dockerRepository": "airbyte/source-oracle", "sourceDefinitionId": "def-ora"},
                    {"dockerRepository": "airbyte/source-postgres", "sourceDefinitionId": "def-pg"},
                ]
            }
        if path == "/api/v1/destination_definitions/list":
            return {
                "destinationDefinitions": [
                    {
                        "dockerRepository": "airbyte/destination-local-json",
                        "destinationDefinitionId": "def-dst",
                    }
                ]
            }
        if path == "/api/v1/sources/list":
            return {
                "sources": [{"name": n, "sourceId": i} for n, i in self.existing_sources.items()]
            }
        if path == "/api/v1/destinations/list":
            return {"destinations": []}
        self.writes.append((path, body))
        return {}


def test_env_file_parser_ignora_comentario_e_tira_aspas(tmp_path: Path) -> None:
    f = tmp_path / ".env"
    f.write_text("# comentário\n\nA=1\nB = 'dois'\nC=\"três\"\nSEM_IGUAL\n", encoding="utf-8")
    assert ap.load_env(f) == {"A": "1", "B": "dois", "C": "três"}


def test_variavel_ausente_falha_so_com_nomes() -> None:
    env = {k: v for k, v in ENV.items() if k != "ORACLE_AIRBYTE_PASSWORD"}
    with pytest.raises(ap.MissingEnvError) as exc:
        ap.require_env(env)
    assert "ORACLE_AIRBYTE_PASSWORD" in str(exc.value)
    assert PG_PASS not in str(exc.value)


def test_nomes_seguem_a_convencao() -> None:
    assert re.fullmatch(r"src-[a-z]+-[a-z]+", ap.SRC_PG)
    assert re.fullmatch(r"src-[a-z]+-[a-z]+", ap.SRC_ORA)
    assert re.fullmatch(r"dst-[a-z]+(-[a-z]+)+", ap.DST_LOCAL)
    assert ap.PG_SLOT == "ab_pedido_slot" and ap.PG_PUBLICATION == "ab_pedido_pub"


def test_oracle_e_por_cursor_e_postgres_e_por_cdc() -> None:
    cfg = ap.build_configs(ENV)
    # conector gratuito do Oracle não tem escolha de replicação: nada de CDC no payload
    assert "replication_method" not in cfg[ap.SRC_ORA]
    assert cfg[ap.SRC_ORA]["connection_data"]["service_name"] == "FREEPDB1"
    assert cfg[ap.SRC_ORA]["schemas"] == ["UBEREATS"]
    rep = cfg[ap.SRC_PG]["replication_method"]
    assert rep["method"] == "CDC" and rep["plugin"] == "pgoutput"
    assert rep["replication_slot"] == "ab_pedido_slot" and rep["publication"] == "ab_pedido_pub"


def test_host_visto_do_cluster_nao_e_o_nome_do_container() -> None:
    cfg = ap.build_configs(ENV)
    assert cfg[ap.SRC_PG]["host"] == "host.docker.internal"
    assert cfg[ap.SRC_ORA]["host"] == "host.docker.internal"
    assert "postgres-ubereats" not in json.dumps(cfg) and "oracle-ubereats" not in json.dumps(cfg)


def test_mascara_esconde_todas_as_senhas() -> None:
    secrets = ap.secret_values(ENV)
    saida = ap.mask(json.dumps(ap.build_configs(ENV)), secrets)
    assert PG_PASS not in saida and ORA_PASS not in saida
    assert "***" in saida


def test_dry_run_nao_vaza_senha_nem_chama_a_api(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    f = tmp_path / ".env"
    f.write_text("\n".join(f"{k}={v}" for k, v in ENV.items()), encoding="utf-8")
    assert (
        ap.main(["--dry-run", "--env-file", str(f), "--only", ap.SRC_PG, "--only", ap.SRC_ORA]) == 0
    )
    out = capsys.readouterr().out
    assert PG_PASS not in out and ORA_PASS not in out
    assert "src-pg-pedido" in out and "src-ora-pessoas" in out


def test_padrao_nao_cria_o_source_do_postgres() -> None:
    # o src-pg-pedido exige slot e publicação prontos: só entra com --only explícito
    assert ap.SRC_PG not in ap.DEFAULT_TARGETS
    assert set(ap.DEFAULT_TARGETS) == {ap.DST_LOCAL, ap.SRC_ORA}


def test_cria_quando_nao_existe() -> None:
    fake = FakeAirbyte()
    res = ap.provision(fake, "ws-1", ap.DEFAULT_TARGETS, ap.build_configs(ENV))
    assert res == {ap.DST_LOCAL: "criado", ap.SRC_ORA: "criado"}
    paths = [p for p, _ in fake.writes]
    assert paths == ["/api/v1/destinations/create", "/api/v1/sources/create"]
    body = dict(fake.writes)["/api/v1/sources/create"]
    assert body["name"] == "src-ora-pessoas" and body["sourceDefinitionId"] == "def-ora"
    assert body["workspaceId"] == "ws-1"


def test_atualiza_quando_ja_existe_sem_duplicar() -> None:
    fake = FakeAirbyte(existing_sources={ap.SRC_ORA: "src-id-9"})
    res = ap.provision(fake, "ws-1", (ap.SRC_ORA,), ap.build_configs(ENV))
    assert res == {ap.SRC_ORA: "atualizado"}
    assert fake.writes[0][0] == "/api/v1/sources/update"
    assert fake.writes[0][1]["sourceId"] == "src-id-9"
    assert all("create" not in p for p, _ in fake.writes)


def test_nunca_toca_em_connection_slot_ou_delete() -> None:
    fake = FakeAirbyte(existing_sources={ap.SRC_ORA: "x"})
    ap.provision(fake, "ws-1", ap.ALL_TARGETS, ap.build_configs(ENV))
    for path, _ in fake.writes:
        assert "connections" not in path and "delete" not in path and "reset" not in path


def test_alvo_desconhecido_falha() -> None:
    with pytest.raises(ValueError, match="desconhecidos"):
        ap.provision(FakeAirbyte(), "ws-1", ("src-xyz",), {})


def test_conector_ausente_na_instalacao_falha_com_mensagem_clara() -> None:
    class SemOracle(FakeAirbyte):
        def __call__(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
            if path == "/api/v1/source_definitions/list":
                return {"sourceDefinitions": []}
            return super().__call__(path, body)

    with pytest.raises(ap.AirbyteApiError, match="airbyte/source-oracle"):
        ap.provision(SemOracle(), "ws-1", (ap.SRC_ORA,), ap.build_configs(ENV))
