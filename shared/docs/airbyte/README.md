> ⚠️ **Desenho anterior à ADR 006.** Este documento descreve a distribuição antiga (usuários e motoristas no Postgres; pedido,
> pagamento e catálogo no Oracle). A distribuição vigente é a inversa: **pedido e catálogo no Postgres, pessoas no Oracle**
> ([ADR 006](../../../docs/adr/006-inversao-de-dominios-entre-oracle-e-postgres.md)), com os dois bancos regenerados do zero.
> Será reescrito depois do modelo físico e da regeração dos dados.

# Airbyte - Ingestao de Dados

Ferramenta para ingerir dados: PostgreSQL + MinIO → Databricks.

---

## Acesso

```
URL: http://localhost:8000
Credenciais: Nao requer login (OSS local)
```

---

## Instalacao

### 1. Instalar

```powershell
.\abctl-v0.30.3-windows-amd64\abctl.exe local install
```

Aguarde ~2-3 minutos.

### 2. Verificar

```powershell
.\abctl-v0.30.3-windows-amd64\abctl.exe local status
docker ps | findstr airbyte
```

### 3. Acessar

Abra: `http://localhost:8000`

---

## Configurar Sources

### PostgreSQL

1. Sources > + New source > Postgres
2. Preencha com as credenciais do seu `shared/gen/.env`:
   - **Host**: `host.docker.internal`
   - **Port**: `5432`
   - **Database**: `<seu_database>`
   - **User**: `<seu_usuario>`
   - **Password**: `<sua_senha>`
   - **SSL**: `disable`
3. Test connection > Set up

### MinIO/S3

1. Sources > + New source > S3
2. Preencha com as credenciais do seu `shared/gen/.env`:
   - **Bucket**: `uber-eats`
   - **Access Key**: `<seu_usuario>`
   - **Secret Key**: `<sua_senha>`
   - **Endpoint**: `http://host.docker.internal:9000`
   - **Format**: `JSONL`
3. Test connection > Set up

---

## Configurar Destination

### Databricks

1. Destinations > + New destination > Databricks Lakehouse
2. Preencha:
   - **Hostname**: `<workspace>.cloud.databricks.com`
   - **HTTP Path**: `/sql/1.0/warehouses/<id>`
   - **Token**: `<seu-pat-token>`
   - **Catalog**: `main`
   - **Schema**: `uber_eats`
3. Test connection > Set up

**Obter credenciais**:
- Hostname: Settings > Server hostname
- HTTP Path: SQL Warehouses > Connection details
- Token: Settings > Developer > Access tokens

---

## Criar Conexoes (Syncs)

### Postgres → Databricks

1. Connections > + New connection
2. Selecione: PostgreSQL → Databricks
3. Configure:
   - **Frequency**: `Every 1 hour`
   - **Namespace**: `main.uber_eats`
4. Selecione tabelas: `drivers`, `users`
5. **Sync mode**: `Incremental | Append`
6. Set up connection

### MinIO → Databricks

1. Connections > + New connection
2. Selecione: MinIO → Databricks
3. Configure:
   - **Frequency**: `Every 15 minutes`
   - **Namespace**: `main.uber_eats_raw`
4. Selecione streams desejados
5. **Sync mode**: `Full Refresh | Overwrite`
6. Set up connection

---

## Executar Syncs

### Manual

1. Acesse a conexao
2. Clique em "Sync now"
3. Aguarde e verifique logs

### Agendado

Syncs executam automaticamente conforme frequencia configurada.

---

## Convenção de nomes

Sources, destinations, connections, slot e publicação seguem [CONVENCAO_DE_NOMES.md](CONVENCAO_DE_NOMES.md)
(ex.: `src-pg-pedido__dst-local-prova`).

## Ligar/Desligar sob demanda

O Airbyte **nao** faz parte do `docker-compose.yml` deste projeto nem do `scripts/all/start-all.ps1` — e um cluster `abctl` (kind/k8s) a parte, e o container `airbyte-abctl-control-plane` sozinho costuma consumir alguns GB de RAM e CPU relevante. Mantenha-o desligado por padrao e ligue so quando for configurar ou rodar um sync:

```powershell
.\scripts\infra\start-airbyte.ps1   # liga (partida escalonada, ~7 min a frio; imprime o link da UI)
.\scripts\infra\stop-airbyte.ps1    # desliga
```

O `start-airbyte.ps1` sobe os pods Java um por vez e fixa `restart=no` no container. Subindo todos juntos eles disputam CPU, caem na liveness probe (exit 143) e o Airbyte entra em CrashLoopBackOff com a UI em 503. Detalhes em `scripts/README.md`.

Desligar/ligar preserva sources, destinations e connections ja configurados (fica no volume do cluster).

**Se ele aparecer rodando sozinho depois de reiniciar o PC/Docker Desktop:** o Docker Desktop tem uma opcao que retoma containers que estavam rodando na ultima vez que ele foi fechado ("Resume containers on startup" / equivalente em PT-BR), independente da politica de restart do container. Se isso for indesejado, desative em Docker Desktop > Settings > General.

### Remover

```powershell
.\abctl-v0.30.3-windows-amd64\abctl.exe local uninstall
```

---

## Troubleshooting

### Nao inicia

```powershell
.\abctl-v0.30.3-windows-amd64\abctl.exe local uninstall
.\abctl-v0.30.3-windows-amd64\abctl.exe local install
```

### Connection timeout

Use o IP da maquina ao inves de `localhost`:

```powershell
ipconfig
# Use: 192.168.x.x:5432
```

### Porta 8000 em uso

```powershell
netstat -ano | findstr "8000"
```

---

## Links

- Airbyte: https://airbyte.com
- Docs: https://docs.airbyte.com
- abctl: https://docs.airbyte.com/using-airbyte/getting-started/oss-quickstart
