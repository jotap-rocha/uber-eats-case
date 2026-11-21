<#
.SYNOPSIS
  Bootstrap do state remoto do Terraform (Azure Blob + Entra ID) para o Warehouse Azure.

.DESCRIPTION
  Pergunta que responde: "onde fica o state do Terraform e quem pode lê-lo?"
  O storage do state não pode ser criado pela mesma configuração que o usa, por isso este script roda uma vez,
  pelo USUÁRIO, com a conta Azure aberta e `az login` feito. Por padrão é um ensaio (dry-run): só imprime os
  comandos. Com -Apply, executa. É idempotente: se a storage account já existe, não recria.

  Protege o state: sem chave compartilhada, sem acesso público, TLS 1.2, versionamento do blob (histórico do
  state), retenção de blob e de container removidos (recuperação), trava CanNotDelete no resource group e RBAC
  restrito ao container `tfstate`. O resource group do state fica fora de qualquer teardown do projeto.
  Todo comando `az` leva --subscription: nada nasce na assinatura errada. Nunca imprime chaves nem SAS e não apaga nada.

.PARAMETER StorageAccount
  Nome da storage account do state (3 a 24 caracteres, minúsculas e dígitos). Ex.: <STORAGE_ACCOUNT>
.PARAMETER PrincipalObjectId
  Object ID de quem recebe Storage Blob Data Contributor no container. Ex.: <OBJECT_ID>
.PARAMETER PrincipalType
  User (padrão), ServicePrincipal (identidade OIDC da esteira, ADR 016) ou Group. Rode de novo para cada identidade.
.PARAMETER SubscriptionId
  ID da assinatura (padrão: variável ARM_SUBSCRIPTION_ID). Nunca versionar o valor real.
.PARAMETER Apply
  Executa de verdade. Sem este parâmetro, apenas mostra o que faria.
#>
[CmdletBinding()]
param(
  [Parameter(Mandatory)] [ValidatePattern('^[a-z0-9]{3,24}$')] [string] $StorageAccount,
  [Parameter(Mandatory)] [string] $PrincipalObjectId,
  [ValidateSet('User', 'ServicePrincipal', 'Group')] [string] $PrincipalType = 'User',
  [string] $SubscriptionId = $env:ARM_SUBSCRIPTION_ID,
  [ValidatePattern('^[A-Za-z0-9._()-]{1,90}$')] [string] $ResourceGroup = 'rg-tfstate',
  [string] $Location = 'eastus2',
  [switch] $Apply
)

$ErrorActionPreference = 'Stop'
if (-not $SubscriptionId) { throw 'Informe -SubscriptionId ou defina ARM_SUBSCRIPTION_ID.' }

function Invoke-AzArgs {
  param([Parameter(Mandatory)] [string[]] $AzArgs)
  $full = $AzArgs + @('--subscription', $SubscriptionId)
  if ($Apply) {
    & az @full
    if ($LASTEXITCODE -ne 0) { throw "az falhou: $($AzArgs[0..3] -join ' ')" }
  } else {
    Write-Host "[dry-run] az $($AzArgs -join ' ') --subscription <SUBSCRIPTION_ID>"
  }
}

function Invoke-Az {
  param([Parameter(Mandatory)] [string] $Command)
  Invoke-AzArgs -AzArgs ($Command -split '\s+')
}

Write-Host "Bootstrap do state: conta '$StorageAccount' em '$ResourceGroup' ($Location). Apply=$($Apply.IsPresent)"

Invoke-Az "group create -n $ResourceGroup -l $Location"

$exists = $false
if ($Apply) {
  $found = & az storage account show -n $StorageAccount -g $ResourceGroup --subscription $SubscriptionId --query name -o tsv 2>$null
  $exists = ($LASTEXITCODE -eq 0 -and $found -eq $StorageAccount)
}
if ($exists) {
  Write-Host "Storage account já existe: não será recriada."
} else {
  Invoke-Az "storage account create -n $StorageAccount -g $ResourceGroup --sku Standard_LRS --kind StorageV2 --min-tls-version TLS1_2 --allow-blob-public-access false --allow-shared-key-access false"
}

# Versionamento de blob = histórico do state; retenção de blob e de container removidos = recuperação.
Invoke-Az "storage account blob-service-properties update --account-name $StorageAccount -g $ResourceGroup --enable-versioning true --enable-delete-retention true --delete-retention-days 14 --enable-container-delete-retention true --container-delete-retention-days 14"

# Pelo plano de controle (ARM): não exige role de dados nem chave compartilhada.
Invoke-Az "storage container-rm create -n tfstate --storage-account $StorageAccount -g $ResourceGroup"

# Trava contra exclusão do resource group que guarda o state.
Invoke-Az "lock create --name protege-state --lock-type CanNotDelete --resource-group $ResourceGroup"

$scope = "/subscriptions/$SubscriptionId/resourceGroups/$ResourceGroup/providers/Microsoft.Storage/storageAccounts/$StorageAccount/blobServices/default/containers/tfstate"
Invoke-AzArgs -AzArgs @(
  'role', 'assignment', 'create',
  '--role', 'Storage Blob Data Contributor',
  '--assignee-object-id', $PrincipalObjectId,
  '--assignee-principal-type', $PrincipalType,
  '--scope', $scope
)

Write-Host ''
Write-Host 'Pronto. A permissão pode levar alguns minutos para propagar (403 logo após criar é normal).'
Write-Host 'Próximo passo: copie azure/infra/base/backend.hcl.example para backend.<env>.hcl com o nome da conta e rode:'
Write-Host '  terraform init -backend-config=backend.<env>.hcl'
