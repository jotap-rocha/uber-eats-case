# Roteiro da Prova do MinIO e do Airbyte (azure-lakehouse, Gate 1 — Task 03)

> **Quem executa:** o usuário. O agente **nunca** liga o Airbyte, **nunca** cria exposição de rede do MinIO e **nunca** cria recursos no Databricks sem disparo explícito.
> **Custo zero:** se qualquer passo exigir serviço pago (túnel pago, armazenamento pago), pare e reavalie antes de prosseguir (ADR 023).
> **Produção local:** **nunca** apagar, recriar ou alterar o bucket `uber-eats`, o contêiner `minio-ubereats`, o volume `minio_data` nem o `docker-compose.yml`.

---

## Pré-checagem

1. Confirmar que o simulador e o ShadowTraffic estão desligados (`docker ps`).
2. Confirmar que `minio-ubereats`, `postgres-ubereats` e `mongo-ubereats` estão `Up (healthy)`.
3. Guardar as chaves geradas **fora do git** (ex.: gerenciador de senhas ou `.env` local fora do repositório). Nunca colar chaves no relatório nem no chat se forem reais.

---

## Passo 1 — MinIO (`minio-ubereats`): bucket novo e duas chaves restritas (`ac1`)

Objetivo: criar o bucket `lakehouse-landing` e dois usuários dedicados com política restrita a esse bucket:
- **Airbyte (escrita):** `s3:PutObject`, `s3:AbortMultipartUpload`, `s3:ListMultipartUploadParts`, `s3:ListBucket` em `lakehouse-landing` (sem `s3:DeleteBucket` nem acesso ao bucket `uber-eats`).
- **Databricks (somente leitura):** `s3:GetObject`, `s3:ListBucket` em `lakehouse-landing`.

Pela Console do MinIO (`http://localhost:9001`) ou via `mc` apontando para `minio-ubereats`:

1. **Criar o bucket novo:** `lakehouse-landing` (sem versioning/object-lock obrigatórios; conferir que `uber-eats` permanece intocado).
2. **Criar política de escrita (`lakehouse-landing-write`):**
   ```json
   {
     "Version": "2012-10-17",
     "Statement": [
       {
         "Effect": "Allow",
         "Action": ["s3:ListBucket", "s3:GetBucketLocation"],
         "Resource": ["arn:aws:s3:::lakehouse-landing"]
       },
       {
         "Effect": "Allow",
         "Action": [
           "s3:PutObject",
           "s3:GetObject",
           "s3:DeleteObject",
           "s3:AbortMultipartUpload",
           "s3:ListMultipartUploadParts"
         ],
         "Resource": ["arn:aws:s3:::lakehouse-landing/*"]
       }
     ]
   }
   ```
   *(Nota: o destino S3 do Airbyte faz checagem de escrita/limpeza de arquivo de teste no `Test connection`; se o `DeleteObject` não for necessário na versão usada, remova-o e registre.)*
3. **Criar política somente leitura (`lakehouse-landing-read`):**
   ```json
   {
     "Version": "2012-10-17",
     "Statement": [
       {
         "Effect": "Allow",
         "Action": ["s3:ListBucket", "s3:GetBucketLocation"],
         "Resource": ["arn:aws:s3:::lakehouse-landing"]
       },
       {
         "Effect": "Allow",
         "Action": ["s3:GetObject"],
         "Resource": ["arn:aws:s3:::lakehouse-landing/*"]
       }
     ]
   }
   ```
4. **Criar os dois usuários / access keys** (ex.: `lakehouse-airbyte-writer` e `lakehouse-databricks-reader`) e vincular as respectivas políticas.
5. **Anotar para o relatório (sem segredos):** nome do bucket, nomes dos dois usuários/políticas e confirmação de que `uber-eats`, `minio-ubereats` e `minio_data` ficaram intocados.

---

## Passo 2 — Airbyte local: destino S3 no MinIO + Postgres (`cities`) + MongoDB (`restaurant_profiles`) (`ac2`, `ac3`, `ac5`)

1. Subir o Airbyte local com `scripts/infra/start-airbyte.ps1` (reaproveita a instalação existente).
2. **Criar destino S3 (`dst-minio-lakehouse`):**
   - **S3 Bucket Name:** `lakehouse-landing`
   - **S3 Bucket Path:** `landing` (ou `prova-lakehouse`)
   - **S3 Bucket Region:** `us-east-1`
   - **S3 Endpoint:** endpoint interno do MinIO acessível pelo Airbyte (ex.: `http://host.docker.internal:9000`)
   - **Access Key / Secret Key:** credenciais de **escrita** (`lakehouse-airbyte-writer`)
   - **Output Format:** `JSON Lines (Newline-delimited JSON)` — registrar se com compressão `GZIP` ou `No Compression` e se com ou sem achatamento.
3. **Conexão Postgres (`cities`, CDC):**
   - Reaproveitar a fonte Postgres CDC já configurada (`src-pg-pedido`, slot `ab_pedido_slot`, publicação `ab_pedido_pub` com heartbeat, ver `azure/docs/PROVA_LOCAL_AIRBYTE.md`).
   - Selecionar **somente** o stream `cities` em modo `Incremental | Append`.
   - Disparar **Sync now** manualmente.
   - **Anotar:**
     - Tempo total do snapshot (em segundos).
     - Caminho exato gravado no MinIO (`lakehouse-landing/...`).
     - Chaves do envelope de uma linha JSONL (ex.: `_airbyte_raw_id`, `_airbyte_extracted_at`, `_airbyte_meta`, `_airbyte_data`).
     - Campos `_ab_cdc_*` presentes no snapshot (incluindo se `_ab_cdc_lsn` veio preenchido ou nulo).
     - Comportamento de `DELETE` (se testado ou confirmado pela doc/conector + resultado da task 06 do Warehouse).
4. **Conexão MongoDB (`restaurant_profiles`):**
   - Fonte MongoDB apontando para `mongo-ubereats` (banco `ubereats`, coleção `restaurant_profiles`).
   - Disparar **Sync now** manualmente.
   - **Anotar:**
     - Campos de CDC / cursor emitidos pelo conector MongoDB.
     - Como `created_at` / `updated_at` (data BSON) aparecem no JSONL.
     - Como `service_windows` (array) aparece no JSONL e como se comporta em atualização.
     - Retenção configurada do oplog (`db.getReplicationInfo()` / `rs.printReplicationInfo()`).
     - Comportamento de retomada após interrupção (ou observação se o modo escolhido for snapshot / full refresh, ver `azure/docs/airbyte-mongodb-adls-config.md`).

---

## Passo 3 — Databricks Free Edition (`DEV`): External Location + `read_files` (`ac4`)

1. Expor o endpoint S3-compatível do MinIO apenas durante o teste (sem túnel pago; registrar qual endereço foi usado: IP público + porta, DDNS ou outro).
2. No Databricks Free Edition (`DEV`), criar a **Storage Credential** (ou credencial aceita pelo Free Edition) com a chave **somente leitura** (`lakehouse-databricks-reader`) e a **External Location** apontando para `s3://lakehouse-landing/...` (ou o formato aceito com endpoint S3-compatível).
3. Em um SQL Editor / notebook no `DEV`, executar uma leitura com `read_files` sobre o arquivo JSONL de `cities` gravado no Passo 2:
   ```sql
   SELECT *
   FROM read_files(
     '<caminho-na-external-location>/cities/',
     format => 'json'
   )
   LIMIT 5;
   ```
4. **Anotar para o relatório:**
   - Endereço/endpoint alcançável usado pelo Databricks (sem segredo).
   - Tipo de credencial e de External Location aceitos no Free Edition.
   - Confirmação de que `read_files` leu as linhas e os campos `_ab_cdc_*`.

---

## Passo 4 — Contingência em caso de falha (`ac6`)

Se o Databricks Free Edition **não** aceitar endpoint S3-compatível customizado ou não alcançar o MinIO de forma gratuita e segura:
1. Avaliar **Cloudflare R2** (1ª reserva, ADR 023).
2. Se R2 também não funcionar, avaliar **Amazon S3** (2ª reserva, ADR 023).
3. Registrar a decisão em `azure/docs/PROVA_MINIO_AIRBYTE_LAKEHOUSE.md` e atualizar `docs/adr/023-lakehouse-no-free-edition-com-landing-no-minio.md`.

---

## Passo 5 — Encerramento da sessão (obrigatório)

Ao terminar o teste:
1. **Fechar a exposição externa do MinIO** (regra do firewall / encaminhamento de porta / DDNS).
2. Parar o Airbyte local se não for continuar imediatamente.
3. Passar os achados ao agente para preencher `azure/docs/PROVA_MINIO_AIRBYTE_LAKEHOUSE.md`, rodar `pytest azure/lakehouse/tests/test_minio_proof_report.py` e fechar o Gate 1 (Task 03).
