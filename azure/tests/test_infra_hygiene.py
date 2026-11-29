"""Tasks 02 e 03: higiene da infra (sem segredo, sem ID real, pasta antiga congelada, sem senha em output).

Roda sobre os arquivos versionados de azure/infra e dos scripts de bootstrap, sem Terraform e sem conta.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
INFRA = REPO_ROOT / "azure" / "infra"
ACTIVE = (
    [p for p in INFRA.iterdir() if p.is_dir() and p.name != "fase1-ingestao"]
    if INFRA.is_dir()
    else []
)
GUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
PLACEHOLDER_GUID = re.compile(
    r"00000000-0000-0000-0000-0000000000[0-9a-fA-F]{2}"
)  # só zeros: não é ID real


CREDENTIAL_MARKERS = re.compile(
    r"(?i)(password|pwd)\s*=|user\s*id\s*=|uid\s*=|accountkey\s*=|sharedaccesskey\s*=|sig=|sas_token"
)


def has_literal_secret(text: str) -> bool:
    """Atribuição literal de segredo. Uma `connection_string` só conta se levar credencial (a do ADF usa MSI)."""
    for match in SECRET_ASSIGN.finditer(text):
        literal = match.group(0)
        if re.match(
            r"(?i)connection_string", literal.strip(" \"'")
        ) and not CREDENTIAL_MARKERS.search(literal):
            continue
        return True
    return False


def real_looking_guids(text: str) -> list[str]:
    return [g for g in GUID.findall(text) if not PLACEHOLDER_GUID.fullmatch(g)]


SECRET_ASSIGN = re.compile(
    r"""(?ix)
    \b(password|passwd|secret|token|sas_token|access_key|primary_key|connection_string|client_secret)\b
    \s*=\s*"(?!\s*")(?!var\.)(?!\$\{)[^"]+"
    """
)
SENSITIVE_OUTPUT_NAME = re.compile(r"(?i)(key|secret|password|token|sas|connection|credential)")
TEXT_SUFFIXES = {".tf", ".tfvars", ".example", ".hcl", ".ps1", ".sh", ".md"}


def _infra_files() -> list[Path]:
    return [
        f
        for module in ACTIVE
        for f in module.rglob("*")
        if f.is_file()
        and f.suffix in TEXT_SUFFIXES
        and ".terraform" not in f.parts
        and f.name != ".terraform.lock.hcl"
    ]


def test_there_are_active_infra_modules() -> None:
    assert ACTIVE, "nenhum módulo de infra do Warehouse encontrado em azure/infra"


def test_no_secrets_or_real_ids() -> None:
    offenders: list[str] = []
    for path in _infra_files():
        text = path.read_text(encoding="utf-8")
        if real_looking_guids(text):
            offenders.append(f"{path.relative_to(REPO_ROOT)}: GUID (ID real de assinatura/tenant?)")
        if has_literal_secret(text):
            offenders.append(f"{path.relative_to(REPO_ROOT)}: atribuição literal de segredo")
    assert not offenders, offenders


def test_outputs_are_not_sensitive_by_name() -> None:
    bad: list[str] = []
    for path in _infra_files():
        if path.name != "outputs.tf":
            continue
        for name in re.findall(r'output\s+"([^"]+)"', path.read_text(encoding="utf-8")):
            if SENSITIVE_OUTPUT_NAME.search(name):
                bad.append(f"{path.relative_to(REPO_ROOT)}: output `{name}`")
    assert not bad, bad


def test_fase1_frozen() -> None:
    """A pasta antiga da Fase 1 é só referência: nenhuma alteração local, nem arquivo novo."""
    target = "azure/infra/fase1-ingestao"
    diff = subprocess.run(
        ["git", "diff", "--quiet", "HEAD", "--", target], cwd=REPO_ROOT, check=False
    )
    untracked = subprocess.run(
        ["git", "ls-files", "--others", "--exclude-standard", "--", target],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    assert diff.returncode == 0, f"{target} foi alterada: ela está congelada como referência"
    assert not untracked, f"arquivo novo em {target}: {untracked}"


TF_MODULES = [m.name for m in ACTIVE if any(m.glob("*.tf"))]  # state-bootstrap é script, não módulo


@pytest.mark.parametrize("module", TF_MODULES)
def test_every_module_pins_provider_and_declares_features(module: str) -> None:
    versions = (INFRA / module / "versions.tf").read_text(encoding="utf-8")
    assert re.search(r'version\s*=\s*"~>\s*4\.\d+"', versions), "azurerm 4.x fixado (PRD)"
    assert "features" in versions


def test_placeholder_guids_of_zeros_are_allowed_but_real_looking_ones_are_not() -> None:
    assert real_looking_guids('object_id = "00000000-0000-0000-0000-000000000001"') == []
    assert real_looking_guids('tenant_id = "3f2a6c1e-9b4d-4e7a-8c15-2d9e0b7f5a41"') == [
        "3f2a6c1e-9b4d-4e7a-8c15-2d9e0b7f5a41"
    ]


def _local_expr(module: str, name: str) -> str:
    text = (INFRA / module / "main.tf").read_text(encoding="utf-8")
    match = re.search(rf"^\s*{name}\s*=\s*(\".*?\")", text, re.MULTILINE)
    assert match, f"local `{name}` não encontrado em {module}/main.tf"
    return match.group(1)


@pytest.mark.parametrize("name", ["rg_name", "storage_name"])
def test_base_and_warehouse_derive_the_same_names(name: str) -> None:
    """O warehouse lê a base pelo NOME: se a convenção divergir, o `plan` real quebraria só na conta."""
    assert _local_expr("base", name) == _local_expr("warehouse", name)


def test_the_warehouse_pool_can_never_be_destroyed_by_accident() -> None:
    text = (INFRA / "warehouse" / "main.tf").read_text(encoding="utf-8")
    pool = text.split('resource "azurerm_synapse_sql_pool" "warehouse"', 1)[1].split(
        "\nresource ", 1
    )[0]
    assert re.search(r"prevent_destroy\s*=\s*true", pool), (
        "o pool nunca é apagado durante o projeto"
    )


def test_the_warehouse_does_not_create_data_plane_resources_that_need_the_applier_role() -> None:
    """O filesystem `synapse` vive na base (onde a role de dados do aplicador existe), nunca no warehouse."""
    text = (INFRA / "warehouse" / "main.tf").read_text(encoding="utf-8")
    assert "azurerm_storage_data_lake_gen2_filesystem" not in text
    assert "azurerm_storage_container" not in text


def test_no_sql_password_output() -> None:
    """US 19: o Synapse nasce sem login nem senha SQL (autenticação só Entra) e nada de senha vai a output."""
    module = INFRA / "warehouse"
    main = (module / "main.tf").read_text(encoding="utf-8")
    code = "\n".join(line for line in main.splitlines() if not line.strip().startswith("#"))
    assert "azuread_authentication_only   = true" in code or re.search(
        r"azuread_authentication_only\s*=\s*true", code
    )
    assert not re.search(r"sql_administrator_login(_password)?\s*=", code), (
        "sem login nem senha SQL"
    )
    assert "random_password" not in code, (
        "a alternativa com senha aleatória só entra se a API exigir (D19)"
    )
    outputs = (module / "outputs.tf").read_text(encoding="utf-8")
    assert "password" not in outputs.lower() and "sensitive" not in outputs.lower()


def test_price_variable_documented() -> None:
    """US 11: o preço/hora do DW100c é variável, com aviso de reconfirmação antes de todo apply."""
    variables = (INFRA / "warehouse" / "variables.tf").read_text(encoding="utf-8")
    block = variables.split('variable "dw_hourly_price_usd"', 1)[1].split("\nvariable ", 1)[0]
    assert "RECONFIRMAR" in block
    assert re.search(r"default\s*=\s*1\.2", block)
    assert "hora" in block.lower()


@pytest.mark.parametrize(
    "line",
    [
        'connection_string = "Server=tcp:x.sql.azuresynapse.net;Password=abc123;Database=dw"',
        'connection_string = "Data Source=x;User ID=sa;Initial Catalog=dw"',
        'connection_string = "Endpoint=sb://x/;SharedAccessKey=abc"',
    ],
)
def test_connection_string_with_credentials_is_flagged(line: str) -> None:
    assert has_literal_secret(line), line


@pytest.mark.parametrize(
    "line",
    [
        'connection_string = "Integrated Security=False;Encrypt=True;Data Source=${a}.sql.azuresynapse.net;Initial Catalog=${b}"',
        "connection_string = var.cs",
    ],
)
def test_connection_string_without_credentials_is_allowed(line: str) -> None:
    assert not has_literal_secret(line), line
