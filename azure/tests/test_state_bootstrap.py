"""Task 02: o script de bootstrap do state remoto é seguro e só tem placeholders (execução real: com a conta).

O storage do state não pode ser criado pela mesma configuração que o usa; por isso o bootstrap é um script
idempotente, executado pelo usuário com a conta aberta. Aqui só se confere o conteúdo, sem rodar nada.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "azure" / "infra" / "state-bootstrap" / "bootstrap-state.ps1"
GUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")


def _text() -> str:
    return SCRIPT.read_text(encoding="utf-8")


def test_state_storage_is_hardened() -> None:
    text = _text()
    assert "--allow-shared-key-access false" in text
    assert "--allow-blob-public-access false" in text
    assert "--min-tls-version TLS1_2" in text
    assert "--enable-versioning true" in text, "versionamento do blob = histórico do state"


def test_deleted_state_is_recoverable_and_the_group_is_locked() -> None:
    text = _text()
    assert "--enable-delete-retention true" in text, "retenção de blob removido"
    assert "--enable-container-delete-retention true" in text, "retenção de container removido"
    assert "lock create" in text and "CanNotDelete" in text, "trava no resource group do state"


def test_access_is_restricted_by_rbac_on_the_container() -> None:
    text = _text()
    assert "Storage Blob Data Contributor" in text
    assert "containers/tfstate" in text, "RBAC restrito ao container do state"
    assert "ValidateSet('User', 'ServicePrincipal', 'Group')" in text, (
        "a esteira OIDC também precisa de role"
    )


def test_every_az_call_targets_the_given_subscription() -> None:
    text = _text()
    assert "'--subscription', $SubscriptionId" in text, (
        "az lê a assinatura do parâmetro, não a padrão do login"
    )
    assert "--subscription $SubscriptionId --query name" in text, "o check de existência também"


def test_storage_account_name_is_validated() -> None:
    assert "[ValidatePattern('^[a-z0-9]{3,24}$')]" in _text()


def test_script_is_a_dry_run_by_default_and_idempotent() -> None:
    text = _text()
    assert "-Apply" in text, "só executa de verdade com o parâmetro -Apply"
    assert "az storage account show" in text, "checa se já existe antes de criar (idempotência)"


def test_script_has_only_placeholders_and_never_prints_secrets() -> None:
    text = _text()
    assert not GUID.search(text)
    assert "<STORAGE_ACCOUNT>" in text or "$StorageAccount" in text
    assert "list-keys" not in text and "generate-sas" not in text
    assert "<SUBSCRIPTION_ID>" in text, "o ensaio não imprime o ID da assinatura"


def test_script_never_destroys_anything() -> None:
    text = _text().lower()
    for forbidden in (" delete", "destroy", "purge", "remove-azresource"):
        assert forbidden not in text
