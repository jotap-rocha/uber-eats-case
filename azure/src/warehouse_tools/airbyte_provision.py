"""Provisionamento do Airbyte local (task 09): cria sources e destination pelo nome da convenção.

Responde: "como os objetos da prova nascem no Airbyte sem ninguém digitar senha?". As credenciais das
fontes vêm do `.env` (fora do git) e as de admin do Airbyte vêm do secret `airbyte-auth-secrets` do cluster.
Nada disso é impresso: toda saída passa por `mask`, inclusive mensagens de erro da API.

Convenção de nomes: shared/docs/airbyte/CONVENCAO_DE_NOMES.md. Este módulo:
  - cria ou atualiza `dst-local-prova`, `src-ora-pessoas` e `src-pg-pedido` (idempotente, por nome);
  - cria ou atualiza as connections `<source>__<destination>` da rodada de amostras (manuais, sem agenda);
  - NÃO cria slot nem publicação do Postgres (passos à parte, com "ok" do usuário);
  - NÃO dispara sync nem reset e NÃO apaga nada no Airbyte nem nos bancos.

Oracle é sempre por cursor (`UPDATED_AT`): o conector gratuito `airbyte/source-oracle` não tem CDC; o CDC do
Oracle fica com o Debezium do Kappa (ADR 014). O `src-pg-pedido` já nasce configurado para CDC, então o slot
`ab_pedido_slot` e a publicação `ab_pedido_pub` precisam existir antes: por isso ele só é criado com
`--only src-pg-pedido`, nunca no padrão.

Uso:
    python -m warehouse_tools.airbyte_provision --dry-run                 # mostra payloads mascarados
    python -m warehouse_tools.airbyte_provision                           # dst-local-prova + src-ora-pessoas
    python -m warehouse_tools.airbyte_provision --only src-pg-pedido      # só depois do slot e da publicação
"""

from __future__ import annotations

import argparse
import base64
import json
import subprocess
import sys
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SRC_PG = "src-pg-pedido"
SRC_ORA = "src-ora-pessoas"
DST_LOCAL = "dst-local-prova"

DEFAULT_TARGETS = (DST_LOCAL, SRC_ORA)
ALL_TARGETS = (DST_LOCAL, SRC_ORA, SRC_PG)


def connection_name(source: str, destination: str) -> str:
    """Convenção: `<source>__<destination>` (shared/docs/airbyte/CONVENCAO_DE_NOMES.md)."""
    return f"{source}__{destination}"


@dataclass(frozen=True)
class StreamPick:
    """Um stream escolhido da amostra e como ele é lido. `cursor` é None quando a fonte define o cursor (CDC)."""

    name: str
    cursor: tuple[str, ...] | None


@dataclass(frozen=True)
class ConnectionSpec:
    source: str
    destination: str
    streams: tuple[StreamPick, ...]

    @property
    def name(self) -> str:
        return connection_name(self.source, self.destination)


# Rodada de AMOSTRAS pequenas (task 09, AC2 pendente para a ingestão de produção).
# Postgres: CDC define o cursor (`_ab_cdc_lsn`). Oracle: o conector gratuito não tem CDC, então o cursor é
# `UPDATED_AT`, escolhido por nós. O destino S3 só aceita `append`/`overwrite` (sem dedup): a dedup
# acontece depois, no dw, pela chave do evento.
CONNECTIONS = (
    ConnectionSpec(
        SRC_PG,
        DST_LOCAL,
        (
            StreamPick("cities", None),
            StreamPick("restaurants", None),
            StreamPick("products", None),
        ),
    ),
    ConnectionSpec(
        SRC_ORA,
        DST_LOCAL,
        (
            StreamPick("CITIES", ("UPDATED_AT",)),
            StreamPick("DRIVERS", ("UPDATED_AT",)),
        ),
    ),
)
CONNECTION_NAMES = tuple(c.name for c in CONNECTIONS)
ALL_CHOICES = ALL_TARGETS + CONNECTION_NAMES

PG_SLOT = "ab_pedido_slot"
PG_PUBLICATION = "ab_pedido_pub"
PG_INITIAL_WAITING_SECONDS = 120
# Escrita periódica que faz o offset salvo andar com o slot (shared/sql/postgres/airbyte_heartbeat.sql).
PG_HEARTBEAT_QUERY = "UPDATE ab_heartbeat.heartbeat SET beat_at = now() WHERE id = 1"

REPO_ROOT = Path(__file__).resolve().parents[3]
AIRBYTE_URL = "http://localhost:8000"
# Os pods do Airbyte rodam dentro do kind, dentro do Docker: os nomes de contêiner do .env não resolvem lá.
CLUSTER_HOST = "host.docker.internal"

REQUIRED_ENV = (
    "POSTGRES_PORT",
    "POSTGRES_DB",
    "POSTGRES_AIRBYTE_USER",
    "POSTGRES_AIRBYTE_PASSWORD",
    "ORACLE_PORT",
    "ORACLE_SERVICE",
    "ORACLE_AIRBYTE_USER",
    "ORACLE_AIRBYTE_PASSWORD",
    "MINIO_AIRBYTE_USER",
    "MINIO_AIRBYTE_PASSWORD",
)

# Destino da prova: o Local JSON/CSV não funciona no Airbyte do abctl (Kubernetes: não há volume /local no pod).
# O MinIO local (S3, JSONL) imita a landing JSONL do ADLS da produção. Bucket privado e exclusivo do Airbyte:
# o `uber-eats` do compose tem política pública e não deve ser usado.
MINIO_BUCKET = "airbyte-prova"
MINIO_BUCKET_PATH = "prova"
MINIO_PORT = 9000
MINIO_REGION = "us-east-1"

# Definições dos conectores pelo repositório da imagem (o ID muda entre instalações).
DEFINITION_REPO = {
    DST_LOCAL: ("destination", "airbyte/destination-s3"),
    SRC_ORA: ("source", "airbyte/source-oracle"),
    SRC_PG: ("source", "airbyte/source-postgres"),
}

# `Any`: o JSON da API do Airbyte varia por conector e não tem schema fixo; validar aqui seria reinventar a spec.
Post = Callable[[str, dict[str, Any]], dict[str, Any]]


class MissingEnvError(RuntimeError):
    """Variável obrigatória ausente ou vazia. A mensagem traz só os NOMES, nunca valores."""


class AirbyteApiError(RuntimeError):
    """Resposta de erro da API do Airbyte (a mensagem já vem mascarada)."""


def load_env(path: Path) -> dict[str, str]:
    """Lê um `.env` simples (CHAVE=valor, `#` comenta) sem depender de biblioteca externa."""
    env: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        env[key.strip()] = value.strip().strip("'\"")
    return env


def require_env(env: Mapping[str, str], keys: tuple[str, ...] = REQUIRED_ENV) -> None:
    missing = [k for k in keys if not env.get(k)]
    if missing:
        raise MissingEnvError(f"Variáveis ausentes ou vazias no .env: {', '.join(missing)}")


def secret_values(env: Mapping[str, str]) -> list[str]:
    """Valores a esconder: toda variável com PASSWORD/SECRET/TOKEN no nome."""
    markers = ("PASSWORD", "SECRET", "TOKEN")
    return [v for k, v in env.items() if v and any(m in k.upper() for m in markers)]


def mask(text: str, secrets: list[str]) -> str:
    for s in sorted(set(secrets), key=len, reverse=True):
        text = text.replace(s, "***")
    return text


def build_destination_minio(env: Mapping[str, str], host: str = CLUSTER_HOST) -> dict[str, Any]:
    """S3 no MinIO local, JSONL sem achatar (mantém o envelope `_airbyte_data`). Só amostras pequenas."""
    return {
        "access_key_id": env["MINIO_AIRBYTE_USER"],
        "secret_access_key": env["MINIO_AIRBYTE_PASSWORD"],
        "s3_endpoint": f"http://{host}:{MINIO_PORT}",
        "s3_bucket_name": MINIO_BUCKET,
        "s3_bucket_path": MINIO_BUCKET_PATH,
        "s3_bucket_region": MINIO_REGION,
        "format": {"format_type": "JSONL", "flattening": "No flattening"},
    }


def build_source_oracle(env: Mapping[str, str], host: str = CLUSTER_HOST) -> dict[str, Any]:
    """Oracle por cursor (o conector gratuito não tem CDC). O usuário só lê o schema UBEREATS."""
    return {
        "host": host,
        "port": int(env["ORACLE_PORT"]),
        "username": env["ORACLE_AIRBYTE_USER"],
        "password": env["ORACLE_AIRBYTE_PASSWORD"],
        "connection_data": {
            "connection_type": "service_name",
            "service_name": env["ORACLE_SERVICE"],
        },
        "schemas": ["UBEREATS"],
        "encryption": {"encryption_method": "unencrypted"},
        "tunnel_method": {"tunnel_method": "NO_TUNNEL"},
    }


def build_source_postgres(env: Mapping[str, str], host: str = CLUSTER_HOST) -> dict[str, Any]:
    """Postgres por CDC (pgoutput). Exige o slot e a publicação criados antes (check do Airbyte)."""
    return {
        "host": host,
        "port": int(env["POSTGRES_PORT"]),
        "database": env["POSTGRES_DB"],
        "username": env["POSTGRES_AIRBYTE_USER"],
        "password": env["POSTGRES_AIRBYTE_PASSWORD"],
        "schemas": ["ubereats"],
        "ssl_mode": {"mode": "disable"},
        "tunnel_method": {"tunnel_method": "NO_TUNNEL"},
        "replication_method": {
            "method": "CDC",
            "plugin": "pgoutput",
            "replication_slot": PG_SLOT,
            "publication": PG_PUBLICATION,
            # Sem mudanças novas no WAL o conector espera esta janela antes de encerrar (padrão 1200 s):
            # 120 s mantém a prova rápida sem cortar a leitura de mudanças já registradas.
            "initial_waiting_seconds": PG_INITIAL_WAITING_SECONDS,
            "heartbeat_action_query": PG_HEARTBEAT_QUERY,
        },
    }


def build_configs(env: Mapping[str, str], host: str = CLUSTER_HOST) -> dict[str, dict[str, Any]]:
    return {
        DST_LOCAL: build_destination_minio(env, host),
        SRC_ORA: build_source_oracle(env, host),
        SRC_PG: build_source_postgres(env, host),
    }


def provision(
    post: Post,
    workspace_id: str,
    targets: tuple[str, ...],
    configs: Mapping[str, dict[str, Any]],
    recreate_mismatched: bool = False,
) -> dict[str, str]:
    """Cria o que não existe e atualiza o que existe (por nome). Devolve {nome: estado}.

    Um objeto existente com OUTRO conector (ex.: o destino que era Local JSON e virou S3) não pode ser
    atualizado: só é apagado e recriado com `recreate_mismatched=True`, junto com as connections que o usam.
    """
    unknown = [t for t in targets if t not in DEFINITION_REPO]
    if unknown:
        raise ValueError(f"Alvos desconhecidos: {', '.join(unknown)}")

    defs = {
        "source": {
            d["dockerRepository"]: d["sourceDefinitionId"]
            for d in post("/api/v1/source_definitions/list", {}).get("sourceDefinitions", [])
        },
        "destination": {
            d["dockerRepository"]: d["destinationDefinitionId"]
            for d in post("/api/v1/destination_definitions/list", {}).get(
                "destinationDefinitions", []
            )
        },
    }
    # {tipo: {nome: (id do objeto, id da definição do conector)}}
    existing = {
        "source": {
            s["name"]: (s["sourceId"], s.get("sourceDefinitionId"))
            for s in post("/api/v1/sources/list", {"workspaceId": workspace_id}).get("sources", [])
        },
        "destination": {
            d["name"]: (d["destinationId"], d.get("destinationDefinitionId"))
            for d in post("/api/v1/destinations/list", {"workspaceId": workspace_id}).get(
                "destinations", []
            )
        },
    }

    result: dict[str, str] = {}
    for name in targets:
        kind, repo = DEFINITION_REPO[name]
        if repo not in defs[kind]:
            raise AirbyteApiError(f"Conector {repo} não existe nesta instalação do Airbyte.")
        id_key = f"{kind}Id"
        create_body = {
            "workspaceId": workspace_id,
            "name": name,
            f"{kind}DefinitionId": defs[kind][repo],
            "connectionConfiguration": configs[name],
        }
        if name not in existing[kind]:
            post(f"/api/v1/{kind}s/create", create_body)
            result[name] = "criado"
            continue
        object_id, definition_id = existing[kind][name]
        if definition_id == defs[kind][repo]:
            post(
                f"/api/v1/{kind}s/update",
                {id_key: object_id, "name": name, "connectionConfiguration": configs[name]},
            )
            result[name] = "atualizado"
        elif recreate_mismatched:
            _delete_with_connections(post, workspace_id, kind, object_id)
            post(f"/api/v1/{kind}s/create", create_body)
            result[name] = "recriado"
        else:
            raise AirbyteApiError(
                f"{name} existe com outro conector; para apagar e recriar use --recreate-mismatched."
            )
    return result


def _delete_with_connections(post: Post, workspace_id: str, kind: str, object_id: str) -> None:
    """Apaga o objeto e as connections que dependem dele (necessário para trocar o tipo de conector)."""
    id_key = f"{kind}Id"
    connections = post("/api/v1/connections/list", {"workspaceId": workspace_id}).get(
        "connections", []
    )
    for conn in connections:
        if conn.get(id_key) == object_id:
            post("/api/v1/connections/delete", {"connectionId": conn["connectionId"]})
    post(f"/api/v1/{kind}s/delete", {id_key: object_id})


def build_sync_catalog(
    discovered: list[dict[str, Any]], picks: tuple[StreamPick, ...]
) -> dict[str, Any]:
    """Só os streams da amostra, com o modo de leitura definido (sem dedup no destino S3)."""
    by_name = {s["stream"]["name"]: s for s in discovered}
    missing = [p.name for p in picks if p.name not in by_name]
    if missing:
        raise AirbyteApiError(f"Streams ausentes no catálogo descoberto: {', '.join(missing)}")
    streams = []
    for pick in picks:
        entry = by_name[pick.name]
        config = dict(entry["config"])
        config.update(
            {
                "syncMode": "incremental",
                "destinationSyncMode": "append",
                "primaryKey": entry["stream"].get("sourceDefinedPrimaryKey") or [],
                "selected": True,
            }
        )
        if pick.cursor is not None:
            config["cursorField"] = list(pick.cursor)
        streams.append({"stream": entry["stream"], "config": config})
    return {"streams": streams}


def provision_connections(post: Post, workspace_id: str, names: tuple[str, ...]) -> dict[str, str]:
    """Cria ou atualiza as connections pelo nome. Manual, sem agendamento: nada roda sozinho.

    Não dispara sync, não reseta e não apaga. Source e destination precisam existir.
    """
    specs = {c.name: c for c in CONNECTIONS}
    unknown = [n for n in names if n not in specs]
    if unknown:
        raise ValueError(f"Connections desconhecidas: {', '.join(unknown)}")

    sources = {
        s["name"]: s["sourceId"]
        for s in post("/api/v1/sources/list", {"workspaceId": workspace_id}).get("sources", [])
    }
    destinations = {
        d["name"]: d["destinationId"]
        for d in post("/api/v1/destinations/list", {"workspaceId": workspace_id}).get(
            "destinations", []
        )
    }
    existing = {
        c["name"]: c["connectionId"]
        for c in post("/api/v1/connections/list", {"workspaceId": workspace_id}).get(
            "connections", []
        )
    }

    result: dict[str, str] = {}
    for name in names:
        spec = specs[name]
        if spec.source not in sources or spec.destination not in destinations:
            raise AirbyteApiError(
                f"{name}: source ou destination não existem; rode o provisionamento dos objetos antes."
            )
        discovered = post(
            "/api/v1/sources/discover_schema",
            {"sourceId": sources[spec.source], "disable_cache": True},
        )
        body: dict[str, Any] = {
            "name": name,
            "syncCatalog": build_sync_catalog(discovered["catalog"]["streams"], spec.streams),
            "sourceCatalogId": discovered.get("catalogId"),
            "scheduleType": "manual",
            "status": "active",
            "namespaceDefinition": "destination",
            "prefix": "",
            "nonBreakingChangesPreference": "ignore",
        }
        if name in existing:
            post("/api/v1/connections/update", {**body, "connectionId": existing[name]})
            result[name] = "atualizada"
        else:
            post(
                "/api/v1/connections/create",
                {
                    **body,
                    "sourceId": sources[spec.source],
                    "destinationId": destinations[spec.destination],
                },
            )
            result[name] = "criada"
    return result


# --- Camada HTTP / cluster (não exercitada nos testes; os testes injetam `post`) ----------------------------


def fetch_admin_credentials(container: str = "airbyte-abctl-control-plane") -> tuple[str, str]:
    """Lê client id/secret do admin no secret do cluster. Fica em memória; nada é impresso."""
    out = subprocess.run(
        ["docker", "exec", container, "kubectl", "-n", "airbyte-abctl", "get", "secret",
         "airbyte-auth-secrets", "-o", "jsonpath={.data}"],
        capture_output=True, text=True, check=True,
    ).stdout  # fmt: skip
    data = json.loads(out)

    def get(key: str) -> str:
        return base64.b64decode(data[key]).decode()

    return get("instance-admin-client-id"), get("instance-admin-client-secret")


def make_post(base_url: str, token: str | None, secrets: list[str]) -> Post:
    def post(path: str, body: dict[str, Any]) -> dict[str, Any]:
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(
            base_url + path, data=json.dumps(body).encode(), headers=headers, method="POST"
        )
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                return json.loads(resp.read() or b"{}")
        except urllib.error.HTTPError as exc:
            detail = mask(exc.read()[:500].decode(errors="replace"), secrets)
            raise AirbyteApiError(f"{path} -> HTTP {exc.code}: {detail}") from None

    return post


def get_workspace_id(base_url: str, token: str) -> str:
    req = urllib.request.Request(
        base_url + "/api/public/v1/workspaces", headers={"Authorization": f"Bearer {token}"}
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = json.loads(resp.read())
    return data["data"][0]["workspaceId"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Provisiona os objetos do Airbyte local (task 09)."
    )
    parser.add_argument(
        "--only",
        action="append",
        choices=ALL_CHOICES,
        help="objeto(s) ou connection(s); padrão: dst + source Oracle",
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="mostra os payloads mascarados e não chama a API"
    )
    parser.add_argument(
        "--recreate-mismatched",
        action="store_true",
        help="apaga e recria objeto existente com OUTRO conector (e as connections que o usam)",
    )
    parser.add_argument("--env-file", default=str(REPO_ROOT / ".env"))
    parser.add_argument(
        "--host", default=CLUSTER_HOST, help="host das fontes visto de dentro do cluster"
    )
    parser.add_argument("--url", default=AIRBYTE_URL)
    args = parser.parse_args(argv)

    chosen = tuple(args.only) if args.only else DEFAULT_TARGETS
    targets = tuple(t for t in chosen if t in ALL_TARGETS)
    connection_targets = tuple(t for t in chosen if t in CONNECTION_NAMES)
    env = load_env(Path(args.env_file))
    secrets = secret_values(env)
    try:
        require_env(env)
        configs = build_configs(env, args.host)

        if args.dry_run:
            for name in targets:
                print(f"[dry-run] {name}: {mask(json.dumps(configs[name], indent=2), secrets)}")
            specs = {c.name: c for c in CONNECTIONS}
            for name in connection_targets:
                streams = ", ".join(p.name for p in specs[name].streams)
                print(f"[dry-run] {name}: streams = {streams} (manual, append)")
            return 0

        client_id, client_secret = fetch_admin_credentials()
        secrets += [client_id, client_secret]
        token = make_post(args.url, None, secrets)(
            "/api/v1/applications/token",
            {
                "client_id": client_id,
                "client_secret": client_secret,
                "grant-type": "client_credentials",
            },
        )["access_token"]
        secrets.append(token)
        post = make_post(args.url, token, secrets)
        workspace_id = get_workspace_id(args.url, token)
        result = (
            provision(post, workspace_id, targets, configs, args.recreate_mismatched)
            if targets
            else {}
        )
        if connection_targets:
            result.update(provision_connections(post, workspace_id, connection_targets))
    except (MissingEnvError, AirbyteApiError, subprocess.CalledProcessError) as exc:
        print(f"[ERRO] {mask(str(exc), secrets)}", file=sys.stderr)
        return 1
    for name, state in result.items():
        print(f"[OK] {name}: {state}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
