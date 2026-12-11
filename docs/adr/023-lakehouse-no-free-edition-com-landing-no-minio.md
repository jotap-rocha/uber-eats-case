# 023 — Lakehouse no Databricks Free Edition, com landing no MinIO

**Status:** Aceita, **condicionada à prova do MinIO** (primeira task do projeto)  
**Data:** 2026-12-02  
**Autores:** time  
**Revisa:** as decisões 3, 4, 5 e 6 da [ADR 022](022-lakehouse-pedidos-perdidos-no-azure-databricks.md) (workspace Azure por Terraform,
serverless na Azure, "nada validado antes da conta"), a [ADR 014](014-ingestao-batch-pelo-airbyte-e-debezium-so-no-kappa.md) (a landing do
Lakehouse deixa de ser a mesma do Warehouse) e a [ADR 010](010-minio-fora-do-escopo-da-geracao.md) (o MinIO volta como **landing**, não como
fonte), além do invariante do `CLAUDE.md` sobre o par `DEV`/`PRD`

---

## Contexto

A ADR 022 pôs o Lakehouse num workspace Azure Databricks dentro da free account da Azure. A revisão adversarial do PRD
([triagem](../../.claude/projetos/azure-lakehouse/02b-triagem.md)) levantou, e a leitura das páginas oficiais confirmou:

1. A página oficial do trial do Azure Databricks ([free-trial](https://learn.microsoft.com/en-us/azure/databricks/getting-started/free-trial))
   exige "an Azure subscription that isn't a Free Trial Subscription": mudar para pay-as-you-go, remover o spending limit e pedir
   aumento de cota de vCPU. O trial de DBUs dura 14 dias, não 30. A premissa "Azure Databricks na free account" não se sustenta sem pagar.
2. O Databricks Free Edition (workspaces `DEV` e `PRD`, hospedados na AWS) não custa nada. A tela de credenciais de external location
   do usuário oferece só **S3 e R2**; não oferece ADLS.
3. O conector R2 do Airbyte está **arquivado**; o destino S3 do Airbyte tem o campo de endpoint e documenta MinIO.
4. Na primeira versão do projeto, o Free Edition lia a landing no MinIO (`s3a://uber-eats/<prefixo>/`, ver
   [nota de migração](../../azure/docs/minio-bronze-path-migration-note.md)), e o usuário já apontou uma external location para ele, **sem túnel**: informou o endpoint S3-compatível do MinIO na própria external location, e os arquivos apareceram no workspace.

## Decisão

1. **O Lakehouse roda no Databricks Free Edition** (`DEV`, com `PRD` só por decisão do usuário e por pipeline de deploy), **sem custo** e
   sem Terraform de workspace. O compute é o serverless do Free Edition; o motor segue Lakeflow, com Job e DAB.
2. **A landing do Lakehouse é o MinIO local** (contêiner `minio-ubereats`, já existente), num **bucket novo** (nome definido na task,
   por exemplo `lakehouse-landing`), separado do bucket `uber-eats` da primeira versão. O Airbyte local grava JSONL pelo destino S3,
   com o endpoint do MinIO. A landing do Warehouse continua no ADLS (ADR 014).
3. **O Databricks lê a landing por external location**, informando o endpoint S3-compatível do MinIO (como o usuário já fez na primeira
   versão), ou pelo mecanismo equivalente que a prova mostrar. O endereço usado e o tipo de credencial aceito são **registrados e reconfirmados
   pela prova do MinIO**, e não presumidos.
   Reservas, nesta ordem: Cloudflare R2, depois S3.
4. **O código é escrito e validado agora, no `DEV`**, e não durante uma conta: a regra "nada é validado antes da conta" da ADR 022
   deixa de valer para o Lakehouse, que não depende mais da conta Azure nem do relógio de 30 dias.
5. **A Azure é o desenho-alvo.** O projeto mantém o nome `azure-lakehouse`; o mapeamento entre o desenho e a stack executada é:

   | Desenho (Azure) | Executado |
   |---|---|
   | ADLS Gen2, container `landing` | MinIO, bucket `lakehouse-landing` |
   | Azure Databricks serverless | Databricks Free Edition (serverless, AWS) |
   | *External location* com identidade gerenciada | *External location* com credencial do MinIO (a confirmar pela prova) |
   | Terraform do workspace e do access connector | não executado (Free Edition não tem suporte) |
   | Budget do Azure | não se aplica (sem custo) |

   Lakeflow, Unity Catalog, Job, DAB, a arquitetura medalhão e os critérios A1 a A9 são os mesmos. O que não é exercitado fica dito
   nos documentos: identidade gerenciada, Terraform e a cota de vCPU.
6. **Ficam como estão:** o problema de pedidos perdidos e as decisões D1 a D3, D9 a D12 e D14 do grill; a revisão adversarial do PRD
   (`cutoff_ts` sobre timestamp de negócio, política de `DELETE`, teste binomial exato com Bonferroni sobre causas do restaurante,
   casos de mesa).

## Alternativas consideradas

| Alternativa | Por que não |
|---|---|
| Azure Databricks no pay-as-you-go | exige sair da free account e remover o spending limit; custo real e ligação com o relógio de 30 dias |
| Free Edition com R2 como landing | o conector R2 do Airbyte está arquivado e o uso pelo destino S3 não é documentado; fica como reserva |
| Free Edition com S3 | exige conta e IAM role na AWS; fica como segunda reserva |
| Free Edition lendo ADLS por external location | a tela do usuário não oferece ADLS (só S3 e R2) |
| Só um Volume do Free Edition como landing | já rejeitado na ADR 022 (D4); perde o desenho com storage externo |

## Consequências

### Positivas

- Custo zero e nenhuma dependência da conta Azure: o Lakehouse sai do relógio de 30 dias, que fica para Warehouse e Kappa.
- O código Lakeflow pode ser validado antes de qualquer conta, o que elimina o maior risco apontado na revisão (escrever sem ensaio).
- Volta ao previsto pelo `CLAUDE.md` para o Databricks (`DEV`/`PRD`, DAB, sem Terraform).
- O MinIO e o destino S3 do Airbyte já existem e têm uso anterior no projeto.

### Negativas / Tradeoffs

- O desenho é Azure, mas a execução é AWS (Databricks) e MinIO (storage): o portfólio precisa dizer isso com todas as letras.
- A landing do Lakehouse é separada da do Warehouse: uma segunda conexão do Airbyte e um segundo sync.
- Limites do Free Edition: um pipeline ativo por tipo, 5 tarefas de Job simultâneas, SQL warehouse 2X-Small, e computação desligada
  pelo resto do dia se a cota estourar. Execuções precisam de fatias.
- O teste de grants com um segundo usuário pode não ser possível num workspace de um usuário só.

### Riscos

- **O Databricks (na nuvem) precisa de um caminho de rede até o MinIO, que está na máquina do usuário.** Sem túnel, isso significa um
  endereço alcançável de fora; a prova registra qual é, e ele passa a ser superfície exposta: credencial de leitura apenas, bucket novo e
  exposição só enquanto o Job roda.
- A disponibilidade do pipeline passa a depender da máquina e da rede do usuário.
- Leitura de ~2,9 GB de JSONL (estimativa a partir da [medição de volume](../../azure/docs/MEDICAO_DE_VOLUME.md)) pelo link doméstico.
- O Free Edition pode mudar de regra (limites, domínios permitidos de saída).

## Revisão

Esta ADR deve ser revisada se:

- a prova do MinIO falhar (passa para R2, depois S3);
- a cota do Free Edition impedir as execuções (o Azure Databricks no pay-as-you-go volta a ser decisão do usuário);
- o histórico for gerado de novo ou o problema do Lakehouse mudar.

## Impacto em SI/LGPD

Todo dado é sintético. Expor o MinIO à internet é o ponto novo de superfície: credencial de leitura apenas para o Databricks, chave de
escrita só para o Airbyte local, bucket novo (o bucket `uber-eats` da primeira versão não é exposto nem alterado), túnel fechado fora das
execuções, nenhum segredo no git. `deliveries` traz endereço e coordenadas, que ficam na Bronze e não passam para a Silver.
