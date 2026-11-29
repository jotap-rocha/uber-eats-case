# ==============================================================================
# Script: start-airbyte.ps1
# Descricao: Liga o Airbyte (abctl) sob demanda, com PARTIDA ESCALONADA.
#
# Por que escalonada: com os 8 pods subindo ao mesmo tempo, as JVMs disputam CPU e
# nao respondem a /api/v1/health dentro da janela da liveness probe; o Kubernetes
# as mata (exit 143) e o Airbyte entra em CrashLoopBackOff com a UI em 503. Subindo
# um deployment por vez, cada um termina de iniciar antes do proximo.
#
# O que faz (idempotente; nunca toca em dados, volumes ou credenciais):
#   1. Confere que o container airbyte-abctl-control-plane existe.
#   2. Fixa a politica de reinicio em "no" (o Airbyte so sobe por este script).
#   3. docker start; se o Avast estiver instalado, confia na CA dele dentro do no (so se faltar).
#      Espera o kubectl responder dentro do no.
#   4. Escala a 0 os deployments que NAO estao prontos (os prontos ficam como estao).
#   5. Religa um por vez, na ordem server -> workload-api-server -> workload-launcher
#      -> worker -> cron -> connector-builder-server, esperando cada rollout.
#   6. Confirma /api/v1/health e imprime o link da UI.
#
# Codigo de saida: 0 ok; 1 falha (container ausente, kubectl, rollout ou health).
# temporal e airbyte-db nao sao escalonados: sao leves e os outros dependem deles.
# Para desligar: .\scripts\infra\stop-airbyte.ps1
# ==============================================================================

$Container   = "airbyte-abctl-control-plane"
$Namespace   = "airbyte-abctl"
$UiUrl       = "http://localhost:8000"
$HealthUrl   = "$UiUrl/api/v1/health"
$RolloutSecs = 240
$KubectlSecs = 180
$HealthSecs  = 120

# Raiz publica do Avast Web/Mail Shield (SHA-1). O Avast re-assina o HTTPS: o Windows confia,
# o containerd do no kind nao, e o pull de imagens de conector falha com erro x509.
$AvastThumbprint = "EC7F768D797BA0BD96440AC4CA52E9F53138E402"
$AvastNodeCert   = "/usr/local/share/ca-certificates/avast-web-mail-shield-root.crt"

# Ordem de partida (sufixo do deployment; prefixo abctl = "airbyte-abctl-").
$Deployments = @(
    "server",
    "workload-api-server",
    "workload-launcher",
    "worker",
    "cron",
    "connector-builder-server"
)

function Invoke-Kubectl {
    # Roda kubectl dentro do no kind. Devolve a saida (texto) e deixa o codigo em $LASTEXITCODE.
    # Usa $args (funcao simples) para repassar -o/--timeout sem o PowerShell interpretar como parametro.
    $out = & docker exec $Container kubectl -n $Namespace @args 2>&1
    return ($out | Out-String).Trim()
}

function Get-ReadyReplicas {
    param([string]$Name)
    $v = Invoke-Kubectl get deploy "airbyte-abctl-$Name" -o "jsonpath={.status.readyReplicas}"
    if ($LASTEXITCODE -ne 0 -or -not $v) { return 0 }
    return [int]$v
}

function Test-AirbyteHealth {
    try {
        $r = Invoke-RestMethod -Uri $HealthUrl -TimeoutSec 5 -ErrorAction Stop
        return [bool]$r.available
    } catch {
        return $false
    }
}

function Install-AvastCa {
    # Idempotente: sem Avast no Windows, ou CA ja no no, nao faz nada (e nao reinicia o containerd).
    $cert = Get-ChildItem Cert:\CurrentUser\Root, Cert:\LocalMachine\Root -ErrorAction SilentlyContinue |
        Where-Object Thumbprint -eq $AvastThumbprint | Select-Object -First 1
    if (-not $cert) { return }
    $null = & docker exec $Container test -f $AvastNodeCert 2>&1
    if ($LASTEXITCODE -eq 0) { return }
    Write-Host "[INFO] Avast detectado: instalando a CA dele no no (containerd reinicia uma vez)..." -ForegroundColor Cyan
    $b64 = [Convert]::ToBase64String($cert.RawData)
    $cmd = "echo $b64 | base64 -d | openssl x509 -inform DER -out $AvastNodeCert && update-ca-certificates && systemctl restart containerd"
    $null = & docker exec $Container sh -c $cmd 2>&1
    if ($LASTEXITCODE -ne 0) { Stop-WithError "Nao consegui instalar a CA do Avast no no." }
    Write-Host "   -> CA do Avast instalada no no." -ForegroundColor Green
}

function Stop-WithError {
    param([string]$Message)
    Write-Host "[ERRO] $Message" -ForegroundColor Red
    exit 1
}

Write-Host "[INFO] Iniciando Airbyte (abctl), partida escalonada..." -ForegroundColor Cyan

# 1. Container existe?
$exists = docker ps -a --filter "name=^$Container$" --format "{{.Names}}"
if (-not $exists) {
    Write-Host "[ERRO] Container $Container nao encontrado." -ForegroundColor Red
    Write-Host "Instale primeiro: .\abctl-v0.30.3-windows-amd64\abctl.exe local install" -ForegroundColor Yellow
    exit 1
}

# 2. Sem reinicio automatico: o Docker nao deve subir o Airbyte sozinho (voltaria ao crash loop).
docker update --restart=no $Container | Out-Null

# 3. Liga o container e espera o kubectl responder.
docker start $Container | Out-Null
if ($LASTEXITCODE -ne 0) { Stop-WithError "docker start $Container falhou." }

Install-AvastCa

Write-Host "[INFO] Esperando o Kubernetes interno responder (ate ${KubectlSecs}s)..." -ForegroundColor Cyan
$t0 = Get-Date
$kubeOk = $false
while (((Get-Date) - $t0).TotalSeconds -lt $KubectlSecs) {
    $null = & docker exec $Container kubectl get nodes 2>&1
    if ($LASTEXITCODE -eq 0) { $kubeOk = $true; break }
    Start-Sleep -Seconds 5
}
if (-not $kubeOk) { Stop-WithError "kubectl nao respondeu em ${KubectlSecs}s. Verifique: docker logs $Container" }

# 4. Idempotencia: se a API ja responde E todos os deployments estao prontos, nada cai.
#    NAO basta olhar o readyReplicas isolado: logo apos um docker start, o Kubernetes ainda
#    guarda o valor de ANTES da parada e mostra "pronto" para pods que estao reiniciando.
#    Por isso, sem health OK, todos os deployments sao escalonados.
$allReady = $true
foreach ($d in $Deployments) {
    if ((Get-ReadyReplicas $d) -lt 1) { $allReady = $false; break }
}

if ($allReady -and (Test-AirbyteHealth)) {
    Write-Host "   -> Airbyte ja estava no ar; nada a reiniciar." -ForegroundColor Gray
    $pending = @()
} else {
    $pending = $Deployments
}

foreach ($d in $pending) {
    $null = Invoke-Kubectl scale "deploy/airbyte-abctl-$d" --replicas=0
    if ($LASTEXITCODE -ne 0) { Stop-WithError "Nao consegui escalar $d a 0." }
}

# 5. Religa um por vez, esperando cada rollout.
foreach ($d in $pending) {
    Write-Host "[INFO] Subindo $d..." -ForegroundColor Cyan
    $start = Get-Date
    $null = Invoke-Kubectl scale "deploy/airbyte-abctl-$d" --replicas=1
    if ($LASTEXITCODE -ne 0) { Stop-WithError "Nao consegui escalar $d a 1." }
    $null = Invoke-Kubectl rollout status "deploy/airbyte-abctl-$d" "--timeout=${RolloutSecs}s"
    if ($LASTEXITCODE -ne 0) {
        Stop-WithError "$d nao ficou pronto em ${RolloutSecs}s. Verifique: docker exec $Container kubectl -n $Namespace logs deploy/airbyte-abctl-$d"
    }
    $secs = [int]((Get-Date) - $start).TotalSeconds
    Write-Host "   -> $d pronto em ${secs}s." -ForegroundColor Green
}

# 6. Health da API e link da UI.
Write-Host "[INFO] Conferindo $HealthUrl ..." -ForegroundColor Cyan
$t0 = Get-Date
$healthy = $false
while (((Get-Date) - $t0).TotalSeconds -lt $HealthSecs) {
    if (Test-AirbyteHealth) { $healthy = $true; break }
    Start-Sleep -Seconds 5
}
if (-not $healthy) { Stop-WithError "A API nao respondeu available=true em ${HealthSecs}s." }

Write-Host ""
Write-Host "[OK] Airbyte pronto." -ForegroundColor Green
Write-Host "   -> UI: $UiUrl" -ForegroundColor White
Write-Host "   -> Para desligar: .\scripts\infra\stop-airbyte.ps1" -ForegroundColor Gray
