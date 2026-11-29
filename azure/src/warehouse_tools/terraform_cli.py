"""Localiza e executa o Terraform CLI nos testes (sem conta Azure, sem backend e sem credencial).

Responde: "onde está o Terraform e como rodo fmt, validate e test num módulo sem tocar na nuvem?".
O binário vem de `TERRAFORM_BIN`, do PATH ou de `~/tools/terraform/<versão>/` (download verificado por checksum).

Guardas:
- só os subcomandos de `OFFLINE_SUBCOMMANDS` (`init` baixa os providers do registry, mas não usa state nem nuvem);
  `plan`, `apply`, `destroy`, `import`, `state` etc. são recusados;
- `init` só com `-backend=false`, sem flags que o desfaçam;
- `test` só roda se todo `.tftest.hcl` do módulo usar `mock_provider` (senão o provider real poderia autenticar);
- credenciais não são repassadas: `ARM_*`, `AZURE_*`, `ACTIONS_ID_TOKEN_*`, `TF_CLI_ARGS*` e `TF_VAR_*` saem do
  ambiente, e `AZURE_CONFIG_DIR` aponta para uma pasta temporária vazia (sem a sessão do `az login`);
- workaround de ambiente: nesta máquina o handshake mTLS local entre o Terraform e os plugins falha com
  "certificate signed by unknown authority". Só depois dessa falha o comando é repetido com
  `TF_DISABLE_PLUGIN_TLS=1`, o que afeta apenas a conversa local entre processos.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

OFFLINE_SUBCOMMANDS = {"init", "fmt", "validate", "test"}
INSTALL_HINT = (
    "Terraform não encontrado: instale-o (https://developer.hashicorp.com/terraform/install), "
    "ponha no PATH ou aponte a variável TERRAFORM_BIN para o executável."
)
_INIT_FORBIDDEN_PREFIXES = (
    "-backend=true",
    "-backend-config",
    "-migrate-state",
    "-reconfigure",
    "-from-module",
)
_STRIPPED_ENV_PREFIXES = ("ARM_", "AZURE_", "ACTIONS_ID_TOKEN", "TF_CLI_ARGS", "TF_VAR_")
# Sem TF_LOG o Terraform só diz "Plugin did not respond"; o texto x509 aparece apenas com log detalhado.
_TLS_HANDSHAKE_ERRORS = ("certificate signed by unknown authority", "Plugin did not respond")


@dataclass(frozen=True)
class TerraformResult:
    returncode: int
    output: str
    used_tls_workaround: bool = False


def _version_key(path: Path) -> tuple[int, ...]:
    return tuple(int(part) for part in re.findall(r"\d+", path.parent.name))


def find_terraform() -> Path | None:
    env_bin = os.environ.get("TERRAFORM_BIN")
    if env_bin and Path(env_bin).is_file():
        return Path(env_bin)
    on_path = shutil.which("terraform")
    if on_path:
        return Path(on_path)
    tools = Path.home() / "tools" / "terraform"
    if not tools.is_dir():
        return None
    candidates = [
        p
        for p in tools.glob("*/terraform*")
        if p.is_file() and p.name.lower() in {"terraform", "terraform.exe"}
    ]
    return max(candidates, key=_version_key, default=None)


def _offline_env(azure_config_dir: str, *, tls_workaround: bool) -> dict[str, str]:
    cache = Path.home() / ".terraform.d" / "plugin-cache"
    cache.mkdir(parents=True, exist_ok=True)
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(_STRIPPED_ENV_PREFIXES)}
    env.update(
        {
            "AZURE_CONFIG_DIR": azure_config_dir,
            "TF_PLUGIN_CACHE_DIR": str(cache),
            "TF_IN_AUTOMATION": "1",
            "TF_INPUT": "0",
        }
    )
    if tls_workaround:
        env["TF_DISABLE_PLUGIN_TLS"] = "1"
    return env


def _check_allowed(module_dir: Path, args: tuple[str, ...]) -> None:
    if not args or args[0] not in OFFLINE_SUBCOMMANDS:
        raise ValueError(
            f"subcomando {args[:1]} recusado: este helper só roda comandos offline "
            f"({', '.join(sorted(OFFLINE_SUBCOMMANDS))}); plan/apply são do usuário e da esteira"
        )
    if args[0] == "init":
        if "-backend=false" not in args:
            raise ValueError("init só é permitido com -backend=false (sem state e sem backend)")
        if any(a.startswith(_INIT_FORBIDDEN_PREFIXES) for a in args):
            raise ValueError("init: flags que desfazem -backend=false não são permitidas")
    if args[0] == "test":
        unmocked = [
            p.name
            for p in module_dir.rglob("*.tftest.hcl")
            if "mock_provider" not in p.read_text(encoding="utf-8")
        ]
        if unmocked:
            raise ValueError(
                f"test recusado: sem mock_provider em {unmocked} (o provider real poderia autenticar)"
            )


def _run_once(
    binary: Path, module_dir: Path, args: tuple[str, ...], *, tls_workaround: bool, timeout: int
) -> TerraformResult:
    with tempfile.TemporaryDirectory(prefix="azw-empty-azure-") as azure_dir:
        proc = subprocess.run(
            [str(binary), f"-chdir={module_dir}", *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=_offline_env(azure_dir, tls_workaround=tls_workaround),
            timeout=timeout,
            check=False,
        )
    return TerraformResult(
        proc.returncode, (proc.stdout or "") + (proc.stderr or ""), tls_workaround
    )


def run_terraform(module_dir: Path, *args: str, timeout: int = 900) -> TerraformResult:
    _check_allowed(module_dir, args)
    binary = find_terraform()
    if binary is None:
        raise FileNotFoundError(INSTALL_HINT)
    result = _run_once(binary, module_dir, args, tls_workaround=False, timeout=timeout)
    if result.returncode != 0 and any(marker in result.output for marker in _TLS_HANDSHAKE_ERRORS):
        result = _run_once(binary, module_dir, args, tls_workaround=True, timeout=timeout)
    return result
