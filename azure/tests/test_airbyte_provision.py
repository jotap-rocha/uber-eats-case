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
MINIO_PASS = "minioSenha#Secreta3"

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
    "MINIO_AIRBYTE_USER": "airbyte_user",
    "MINIO_AIRBYTE_PASSWORD": MINIO_PASS,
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
                        "dockerRepository": "airbyte/destination-s3",
                        "destinationDefinitionId": "def-dst",
                    }
                ]
            }
        if path == "/api/v1/sources/list":
            return {
                "sources": [
                    {"name": n, "sourceId": i, "sourceDefinitionId": "def-ora"}
                    for n, i in self.existing_sources.items()
                ]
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


# --- connections ---------------------------------------------------------------------------------------


def _stream(name: str, pk: str) -> dict[str, Any]:
    return {
        "stream": {
            "name": name,
            "supportedSyncModes": ["full_refresh", "incremental"],
            "sourceDefinedPrimaryKey": [[pk]],
        },
        "config": {"syncMode": "full_refresh", "selected": False, "aliasName": name},
    }


class FakeAirbyteConnections:
    """Simula sources, destination, discover e connections; registra só as escritas."""

    def __init__(self, existing: dict[str, str] | None = None, with_dst: bool = True) -> None:
        self.existing = existing or {}
        self.with_dst = with_dst
        self.writes: list[tuple[str, dict[str, Any]]] = []

    def __call__(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        if path == "/api/v1/sources/list":
            return {
                "sources": [
                    {"name": "src-pg-pedido", "sourceId": "id-pg"},
                    {"name": "src-ora-pessoas", "sourceId": "id-ora"},
                ]
            }
        if path == "/api/v1/destinations/list":
            dsts = [{"name": "dst-local-prova", "destinationId": "id-dst"}] if self.with_dst else []
            return {"destinations": dsts}
        if path == "/api/v1/connections/list":
            return {
                "connections": [{"name": n, "connectionId": i} for n, i in self.existing.items()]
            }
        if path == "/api/v1/sources/discover_schema":
            if body["sourceId"] == "id-pg":
                names = [
                    (n, f"{n[:-1]}_id") for n in ("cities", "restaurants", "products", "orders")
                ]
            else:
                names = [
                    ("CITIES", "CITY_ID"),
                    ("CUSTOMERS", "CUSTOMER_ID"),
                    ("DRIVERS", "DRIVER_ID"),
                ]
            return {
                "catalog": {"streams": [_stream(n, pk) for n, pk in names]},
                "catalogId": "cat-1",
            }
        self.writes.append((path, body))
        return {}


def test_nome_da_connection_segue_a_convencao() -> None:
    assert ap.connection_name(ap.SRC_PG, ap.DST_LOCAL) == "src-pg-pedido__dst-local-prova"
    assert set(ap.CONNECTION_NAMES) == {
        "src-pg-pedido__dst-local-prova",
        "src-ora-pessoas__dst-local-prova",
    }
    for name in ap.CONNECTION_NAMES:
        assert re.fullmatch(r"src-[a-z]+-[a-z]+__dst-[a-z]+(-[a-z]+)+", name)


def test_connection_leva_so_os_streams_da_amostra() -> None:
    fake = FakeAirbyteConnections()
    ap.provision_connections(fake, "ws-1", ("src-pg-pedido__dst-local-prova",))
    body = dict(fake.writes)["/api/v1/connections/create"]
    nomes = [s["stream"]["name"] for s in body["syncCatalog"]["streams"]]
    assert nomes == [
        "cities",
        "restaurants",
        "products",
    ]  # "orders" descoberto, mas fora da amostra
    assert body["sourceId"] == "id-pg" and body["destinationId"] == "id-dst"


def test_connection_e_manual_e_sem_dedup_no_destino() -> None:
    fake = FakeAirbyteConnections()
    ap.provision_connections(fake, "ws-1", ap.CONNECTION_NAMES)
    for path, body in fake.writes:
        assert body["scheduleType"] == "manual"
        for s in body["syncCatalog"]["streams"]:
            assert s["config"]["selected"] is True
            assert s["config"]["syncMode"] == "incremental"
            # S3 só aceita append/overwrite: dedup fica para o dw
            assert s["config"]["destinationSyncMode"] == "append"


def test_oracle_usa_updated_at_como_cursor_e_postgres_deixa_o_cdc_definir() -> None:
    fake = FakeAirbyteConnections()
    ap.provision_connections(fake, "ws-1", ap.CONNECTION_NAMES)
    bodies = {b["name"]: b for _, b in fake.writes}
    ora = bodies["src-ora-pessoas__dst-local-prova"]["syncCatalog"]["streams"]
    assert [s["stream"]["name"] for s in ora] == ["CITIES", "DRIVERS"]
    assert all(s["config"]["cursorField"] == ["UPDATED_AT"] for s in ora)
    pg = bodies["src-pg-pedido__dst-local-prova"]["syncCatalog"]["streams"]
    assert all("cursorField" not in s["config"] for s in pg)  # vem do CDC (_ab_cdc_lsn)


def test_connection_guarda_a_chave_primaria_descoberta() -> None:
    fake = FakeAirbyteConnections()
    ap.provision_connections(fake, "ws-1", ("src-ora-pessoas__dst-local-prova",))
    streams = dict(fake.writes)["/api/v1/connections/create"]["syncCatalog"]["streams"]
    assert streams[0]["config"]["primaryKey"] == [["CITY_ID"]]


def test_connection_existente_e_atualizada_sem_duplicar() -> None:
    fake = FakeAirbyteConnections(existing={"src-ora-pessoas__dst-local-prova": "conn-7"})
    res = ap.provision_connections(fake, "ws-1", ("src-ora-pessoas__dst-local-prova",))
    assert res == {"src-ora-pessoas__dst-local-prova": "atualizada"}
    path, body = fake.writes[0]
    assert path == "/api/v1/connections/update" and body["connectionId"] == "conn-7"
    assert all("create" not in p for p, _ in fake.writes)


def test_connection_nunca_dispara_sync_reset_nem_delete() -> None:
    fake = FakeAirbyteConnections(existing={"src-pg-pedido__dst-local-prova": "c1"})
    ap.provision_connections(fake, "ws-1", ap.CONNECTION_NAMES)
    for path, _ in fake.writes:
        assert path in {"/api/v1/connections/create", "/api/v1/connections/update"}


def test_connection_sem_destination_falha_com_mensagem_clara() -> None:
    with pytest.raises(ap.AirbyteApiError, match="não existem"):
        ap.provision_connections(
            FakeAirbyteConnections(with_dst=False), "ws-1", ("src-pg-pedido__dst-local-prova",)
        )


def test_stream_da_amostra_ausente_no_catalogo_falha() -> None:
    discovered = [_stream("cities", "city_id")]
    picks = (ap.StreamPick("cities", None), ap.StreamPick("restaurants", None))
    with pytest.raises(ap.AirbyteApiError, match="restaurants"):
        ap.build_sync_catalog(discovered, picks)


def test_connection_desconhecida_falha() -> None:
    with pytest.raises(ValueError, match="desconhecidas"):
        ap.provision_connections(FakeAirbyteConnections(), "ws-1", ("src-x__dst-y",))


# --- destino S3 no MinIO e recriação -------------------------------------------------------------------


def test_destino_e_s3_no_minio_com_jsonl_sem_achatar() -> None:
    cfg = ap.build_configs(ENV)[ap.DST_LOCAL]
    assert cfg["s3_endpoint"] == "http://host.docker.internal:9000"
    assert (
        cfg["s3_bucket_name"] == "airbyte-prova"
    )  # o bucket `uber-eats` do compose é público: não usar
    assert cfg["format"] == {"format_type": "JSONL", "flattening": "No flattening"}
    assert ap.DEFINITION_REPO[ap.DST_LOCAL] == ("destination", "airbyte/destination-s3")


def test_senha_do_minio_e_mascarada() -> None:
    secrets = ap.secret_values(ENV)
    assert MINIO_PASS in secrets
    assert MINIO_PASS not in ap.mask(json.dumps(ap.build_configs(ENV)), secrets)


def test_variaveis_do_minio_sao_obrigatorias() -> None:
    env = {k: v for k, v in ENV.items() if k != "MINIO_AIRBYTE_PASSWORD"}
    with pytest.raises(ap.MissingEnvError, match="MINIO_AIRBYTE_PASSWORD"):
        ap.require_env(env)


class FakeComDestinoAntigo(FakeAirbyte):
    """O destino já existe, mas com o conector antigo (Local JSON)."""

    def __call__(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        if path == "/api/v1/destinations/list":
            return {
                "destinations": [
                    {
                        "name": "dst-local-prova",
                        "destinationId": "dst-velho",
                        "destinationDefinitionId": "def-local-json",
                    }
                ]
            }
        if path == "/api/v1/connections/list":
            return {
                "connections": [
                    {"connectionId": "c1", "destinationId": "dst-velho"},
                    {"connectionId": "c2", "destinationId": "dst-velho"},
                    {"connectionId": "c3", "destinationId": "outro-destino"},
                ]
            }
        return super().__call__(path, body)


def test_destino_com_outro_conector_nao_e_apagado_sem_a_flag() -> None:
    fake = FakeComDestinoAntigo()
    with pytest.raises(ap.AirbyteApiError, match="--recreate-mismatched"):
        ap.provision(fake, "ws-1", (ap.DST_LOCAL,), ap.build_configs(ENV))
    assert fake.writes == []  # nada foi apagado nem criado


def test_recria_o_destino_e_apaga_so_as_connections_que_dependem_dele() -> None:
    fake = FakeComDestinoAntigo()
    res = ap.provision(
        fake, "ws-1", (ap.DST_LOCAL,), ap.build_configs(ENV), recreate_mismatched=True
    )
    assert res == {ap.DST_LOCAL: "recriado"}
    apagadas = [b["connectionId"] for p, b in fake.writes if p == "/api/v1/connections/delete"]
    assert apagadas == ["c1", "c2"]  # a connection de outro destino não é tocada
    paths = [p for p, _ in fake.writes]
    assert paths.index("/api/v1/destinations/delete") < paths.index("/api/v1/destinations/create")
    assert dict(fake.writes)["/api/v1/destinations/delete"] == {"destinationId": "dst-velho"}


def test_flag_de_recriar_nao_apaga_objeto_com_o_conector_certo() -> None:
    class Igual(FakeAirbyte):
        def __call__(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
            if path == "/api/v1/destinations/list":
                return {
                    "destinations": [
                        {
                            "name": "dst-local-prova",
                            "destinationId": "d1",
                            "destinationDefinitionId": "def-dst",
                        }
                    ]
                }
            return super().__call__(path, body)

    fake = Igual()
    res = ap.provision(
        fake, "ws-1", (ap.DST_LOCAL,), ap.build_configs(ENV), recreate_mismatched=True
    )
    assert res == {ap.DST_LOCAL: "atualizado"}
    assert all("delete" not in p for p, _ in fake.writes)


def test_cdc_do_postgres_nao_espera_a_janela_padrao_de_20_minutos() -> None:
    rep = ap.build_configs(ENV)[ap.SRC_PG]["replication_method"]
    assert rep["initial_waiting_seconds"] == ap.PG_INITIAL_WAITING_SECONDS == 120


def test_cdc_do_postgres_tem_heartbeat_so_na_tabela_dedicada() -> None:
    """O heartbeat só escreve em ab_heartbeat.heartbeat; nunca em tabela de negócio."""
    query = ap.build_configs(ENV)[ap.SRC_PG]["replication_method"]["heartbeat_action_query"]
    assert query == ap.PG_HEARTBEAT_QUERY
    assert query.startswith("UPDATE ab_heartbeat.heartbeat ")
    assert "ubereats." not in query
