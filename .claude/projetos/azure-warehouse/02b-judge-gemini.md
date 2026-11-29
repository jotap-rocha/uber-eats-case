A separação dos módulos Terraform (base vs. warehouse) nas US 13–16 e o escopo enxuto sem camada de consumo (Out of Scope) estão sólidos. Todo o resto apresenta falhas estruturais, premissas técnicas frágeis ou lacunas de verificação listadas abaixo.

1. Suposições não verificadas ou provavelmente erradas
[Ponto A] SQL Server local como substituto do Synapse Dedicated (Testing Decisions #2, US 35–48): Assumir que um container SQL Server local valida o contrato de carga do Synapse Dedicated SQL Pool (Gen2) é uma falsa sensação de segurança. Os dialetos e motores são incompatíveis nos pontos críticos do projeto:

CTAS e Distribuição: O CREATE TABLE AS SELECT do Synapse exige sintaxe proprietária (WITH (DISTRIBUTION = HASH(...), CLUSTERED COLUMNSTORE INDEX)) que gera erro de sintaxe no SQL Server local. Você não consegue rodar os mesmos scripts DDL/CTAS nos dois bancos sem manter dois conjuntos de código ou mutilar os scripts no teste. (Documentação CTAS Synapse)

MERGE e UPDATE: O MERGE no Synapse Dedicated possui restrições severas (não permite atualizar colunas de distribuição, exige regras específicas de distribuição compatível entre source e target e restringe subqueries) que passam silenciosamente no SQL Server local e falham no Synapse. (T-SQL no Synapse Dedicated)

Memória do OPENJSON no DW100c: No DW100c, a classe de recurso padrão (staticrc10) aloca apenas ~100 MB de memória por query. Rodar OPENJSON sobre colunas VARCHAR(MAX) em lotes grandes funciona livremente no SQL Server local (que usa GBs de RAM do Docker) e estoura erro de query memory limit no DW100c. (Resource Classes no Synapse)

COPY INTO: O BULK INSERT local não valida a sintaxe de COPY INTO (FIELDTERMINATOR = '0x0b', REJECT_TYPE, ERRORFILE) nem o truncamento silencioso caso o campo texto da stg seja VARCHAR(8000) em vez de VARCHAR(MAX) e um payload JSONL ultrapasse 8 KB. (COPY INTO Transact-SQL)

[Ponto C] "Pausa no caminho 'ao concluir' de qualquer desfecho" (US 51, Implementation Decisions #4): No Azure Data Factory, a dependência Upon Completion dispara quando a atividade anterior termina com Succeeded, Failed ou Skipped — mas NÃO dispara se o pipeline for cancelado manualmente pelo usuário ou atingir o timeout do pipeline. Se uma procedure travar e você clicar em Cancel no ADF, o pipeline aborta imediatamente e o pool fica ligado. Além disso, Web pause na REST API retorna 202 Accepted de forma assíncrona; sem um segundo loop Until consultando o estado Paused (omitido na lista de atividades de Implementation Decisions #4), o pipeline termina enquanto o pool ainda está em transição (Pausing) e pode falhar silenciosamente sem aviso. (Activity Dependency no ADF)

Autenticação por SAS Token no conector ADLS/Blob do Airbyte (US 18): O conector oficial destination-azure-blob-storage do Airbyte Open Source exige Account Name e Account Key (chave mestra da storage account) na especificação padrão e não aceita SAS Token ou Service Principal em diversas versões. Confirmar imediatamente na UI do abctl local antes de desenhar a US 18; se exigir Account Key, a premissa de menor privilégio de US 17–18 quebra. (Documentação Airbyte Azure Blob)

Senha SQL temporária no Synapse (US 19): O PRD assume que o Synapse precisa nascer com senha SQL aleatória no state para depois migrar para "só Entra". No provider azurerm 4.x (azurerm_synapse_workspace), definir azuread_authentication_only = true na criação dispensa a senha SQL por completo — evitando que qualquer senha exista sequer no terraform.tfstate. (Terraform azurerm_synapse_workspace)

[Ponto B] Acoplar a abertura da conta à conclusão de 3 projetos (US 1, Ordem e dependências): Assumir que você pode desenvolver e validar offline três arquiteturas distintas (azure-warehouse, azure-lakehouse, azure-kappa) mais a esteira github-cd e integrar tudo na nuvem dentro de 30 dias ignora o efeito "abismo de integração". Qualquer atraso de cota no Synapse (US 3–4 já preveem 3+ dias de chamado no suporte + possível refatoração para Azure SQL Serverless) ou bug de OIDC/firewall/Databricks vai consumir metade do calendário de 30 dias antes mesmo de você rodar o segundo projeto.

2. Lacunas: o que o PRD não cobre mas deveria
[Ponto D] Contradição entre US 41 e US 48 sobre duplicatas cross-batch do Airbyte: A entrega at-least-once do Airbyte significa que, se uma sync falhar no meio e for reexecutada, os mesmos eventos CDC (PK + _ab_cdc_lsn) serão gravados em um arquivo novo dentro de um novo lote (lote 2). A regra da US 41 ("apagar o lote da stg e recarregar") só resolve reprocessamento do mesmo lote; ela não impede que o evento exista simultaneamente no lote 1 e no lote 2 na stg. Se o dw calcular fatos financeiros por delta (stg -> dw) em vez de MERGE idempotente indexado pelo identificador único do evento de origem (source_system + tabela + pk + cdc_sequence), um retry do Airbyte vai duplicar receitas ou estornos mesmo com o ctl marcando cada arquivo como único.

[Ponto D] Retries do cursor UPDATED_AT do Oracle corrompendo SCD2 (US 48, US 58, US 63): O cursor incremental >= UPDATED_AT do Airbyte reenvia obrigatoriamente o último registro da sync anterior a cada nova execução. O PRD não exige comparação de hash (HASHBYTES) dos atributos de negócio antes de fechar/abrir vigência no SCD2; sem isso, cada sync do Airbyte criará versões SCD2 duplicadas com os mesmos dados no dw.

Sincronia entre as 31 pastas/streams do Airbyte e a regra RN-33 (US 10, US 40, US 45, US 60): O Airbyte grava cada uma das 31 tabelas em pastas independentes. Se a sync do Airbyte falhar após gravar orders, mas antes de gravar order_items ou refunds, e o usuário disparar o ADF (US 10), o dw carregará pedidos sem seus itens/estornos. O PRD não define nenhum mecanismo de validação de completude inter-tabelas antes de liberar o lote para o dw — o que fará as invariantes contábeis da RN-33 (US 60) falharem por inconsistência temporal entre streams.

Propagação de DELETE do Postgres CDC (US 33, US 38, US 45): A US 33 verifica DELETE apenas nas 3 tabelas do Oracle. Para as 28 tabelas do Postgres via CDC, quando ocorre um DELETE, o Debezium/Airbyte emite o registro com _ab_cdc_deleted_at preenchido e todas as colunas não-PK como NULL (caso a tabela no Postgres use REPLICA IDENTITY DEFAULT). O PRD não especifica como a stg evita que esses NULLs quebrem regras de NOT NULL ou distorçam a conferência de soma monetária (US 45), nem como o dw trata exclusões sem violar a imutabilidade histórica (US 58).

Ponto de corte da "soma monetária na origem" (US 43, US 45, Testing Decisions #4): As US 43 e US 45 bloqueiam a carga se soma monetária da stg ≠ soma na origem. O PRD não define qual filtro temporal/LSN o utilitário Python local usa para consultar o Postgres/Oracle. Se o script consultar SUM(valor) sem travar exatamente no mesmo cdc_commit_ts / LSN máximo daquele lote do Airbyte, qualquer transação posterior no banco local fará a conferência falhar permanentemente.

Mecanismo de abertura temporária do firewall do Synapse no CI/CD (Further Notes, US 26, US 47): O PRD exige que a esteira github-cd aplique scripts SQL via sqlcmd (US 47), mas joga para Further Notes a regra de firewall temporária para o IP dinâmico do runner do GitHub Actions — e omite a permissão Microsoft.Synapse/workspaces/firewallRules/write e delete do escopo de RBAC da identidade OIDC.

Bootstrap do state remoto (US 14, Implementation Decisions #1): O PRD cita "storage do state remoto (bootstrap à parte)" sem especificar quem cria esse storage, como ele é autenticado sem chaves (use_azuread_auth = true no backend azurerm) e se o custo dele entra no teto de US$ 20 (US 8).

3. Alternativas mais simples ou mais robustas que não foram consideradas
Transpilação/Linting estático de dialeto T-SQL para suprir a lacuna do SQL Server local (Testing Decisions #2): Como o SQL Server local não valida restrições do Synapse Dedicated, adicione um teste pytest usando sqlglot (que possui parser dedicado para tsql e synapse) ou regras regex estáticas sobre azure/sql/ para barrar antes da abertura da conta comandos proibidos no Synapse (ex.: triggers, UDFs escalares, MERGE com cláusulas não suportadas, VARCHAR(MAX) em colunas de distribuição).

[Ponto C] Watchdog de custo independente fora do ADF (US 9, US 70): Como os alertas de Budget demoram de 8 a 24h (US 70) e o cancelamento manual do ADF pula o Web pause, configure um Azure Monitor Metric Alert sobre a métrica DWU Used ou Active do SQL Pool (dispara em ~5 minutos, custo de ~US$ 0,10/mês) acionando uma Azure Automation Runbook (500 min/mês gratuitos) ou Webhook para pausar o pool automaticamente se ele ficar ligado por mais de 2 horas contínuas. (Azure Monitor Metric Alerts)

Validar a cota do Synapse e os 3 projetos em faseamento, não em Big Bang (US 1, US 3–4): Em vez de segurar a conta fechada até os 3 projetos estarem 100% prontos, antecipe a abertura da conta assim que a infra mínima (base + github-cd OIDC + US 3 teste do Synapse) estiver pronta — ou abra um chamado de pré-verificação de cota/elegibilidade antes de investir dezenas de horas escrevendo código específico de Synapse Dedicated que pode precisar virar Azure SQL Serverless (US 4).

4. Riscos concretos (técnicos, de segurança, de custo, de escopo) que o PRD ignora
Risco de Custo — Estouro silencioso do teto de US$ 20 (US 8, US 12, US 70): DW100c custa US$ 1,20/h em eastus2, cobrado por hora cheia ou fração a cada ciclo de resume (US 12), além da cobrança contínua de armazenamento dos automatic restore points (snapshots) mesmo com o pool pausado. Entre o teste do Day-1 (US 3), depuração de firewall/Entra/CI, testes de COPY INTO/OPENJSON, erro forçado no ADF (Testing Decisions #3), carga inicial de 1 ano e cargas da Etapa B, 16 ciclos de liga/desliga já consomem 100% dos US$ 20, sem margem para erro — e o Budget Alert só avisará no dia seguinte.

Risco Técnico — Retenção de WAL no Postgres enquanto o Airbyte está desligado (US 31, US 34): A US 31 diz que o slot e a publicação só existem enquanto há sync previsto, exigindo seu "ok" para criar/remover. Se o slot permanecer criado no Postgres entre a sync inicial e uma sync incremental dias depois enquanto o Airbyte está desligado (US 34), qualquer atividade no Postgres acumulará arquivos de WAL no volume do Docker sem consumo, podendo lotar o disco local. Se você dropar o slot entre syncs, perde a posição do LSN e é obrigado a refazer full refresh de todas as 28 tabelas na sync seguinte.

Risco Técnico — Quebra de linha dentro de strings JSONL no COPY INTO (US 35, US 36): Carregar JSONL via COPY INTO como CSV com delimitador de campo inexistente (0x0b) ainda usa quebra de linha (\n / 0x0a) como delimitador de registro. Se algum campo textual (ex.: endereço, observação do pedido ou nome de prato) contiver um \n não escapado ou mal formatado, uma única linha JSON será quebrada em duas linhas na stg, gerando falsos positivos de JSON inválido na ISJSON() (US 36).

Risco de Segurança — Vazamento de dados em logs públicos do GitHub Actions (US 26, US 29, US 68): Mesmo com a US 26 limitando a esteira a aplicar DDL/procedures, se um script SQL de migration incluir qualquer query de validação/smoke test ou se o runner executar testes que imprimam mensagens de erro do SQL Server/Synapse contendo valores de coluna (Conversion failed when converting the nvarchar value 'João Silva'...), registros de customers/drivers ficarão gravados permanentemente no log público do GitHub Actions.

Risco de Escopo e Cronograma (US 1, US 62, Further Notes): O PRD afirma que a Etapa A inteira + Etapa B inteira (modelagem dw) + azure-lakehouse + azure-kappa + github-cd ficarão prontos antes da abertura da conta. Sem uma conta real para testar serviços gerenciados da Azure, o esforço real de depuração (RBAC, Entra ID, firewall, ADF JSON definitions, Databricks no ADLS, Event Hubs) é empurrado todo para dentro da janela improrrogável de 30 dias.

5. Critérios de aceite que não são realmente testáveis, ou user stories sem critério correspondente
Critérios não testáveis ou mal especificados:

US 8 ("Gasto do Warehouse ≤ US$ 20 e reserva de 25% intocada"): Com o atraso de 8–24h do Cost Management (US 70), não é possível validar esse critério de forma determinística no encerramento do projeto sem esperar até 24h após a última execução.

US 23 ("Esteira github-cd com T1 a T8 verdes com stub"): Os requisitos T1 a T8 pertencem a outro documento/projeto e não estão definidos neste PRD, tornando o critério inverificável de forma independente.

US 29 / US 68 ("Nenhum registro cru de customers/drivers em logs, docs ou PRs"): Não há nenhum mecanismo automatizado (ex.: hook ou job de sanitização/regex scan nos outputs de sqlcmd e pytest) na seção Testing Decisions para comprovar o cumprimento negativo em todo o repositório e logs.

US 55 ("1 a 3 cargas manuais no projeto inteiro"): Restrição operacional de comportamento do usuário, não um critério de aceite testável do sistema.

User Stories sem critério de aceite correspondente em Testing Decisions:

US 4 (Contingência para cota negada — Azure SQL Database Serverless): Não há nenhum critério ou validação mínima (ex.: incompatibilidade de COPY INTO no Azure SQL Database, que não suporta COPY INTO nativo do Synapse) documentada caso o plano B precise ser ativado.

US 9 (Agente lista recursos caros no fim da sessão e pergunta se pausa/destrói): Nenhum critério ou teste de prompt/hook garante que essa verificação ocorra antes de encerrar a sessão.

US 14 (State remoto com lock, RBAC, sem outputs sensíveis e versionamento do blob): Nenhum critério na seção Testing Decisions verifica o lock do state, o versionamento do blob ou a ausência de outputs sensíveis.

US 18 (Geração do SAS do Airbyte via az com validade curta): Não há teste ou script de verificação garantindo que o token gerado tem escopo restrito ao container landing (e não à storage account inteira) e expiração curta.

US 24 (Plano B de apply local registrado como exceção): Nenhum critério define o formato ou local desse registro de exceção.

US 31 e US 32 (Gestão de slot/publicação do Postgres com "ok" e checagem de espaço livre do Docker): Sem critério de aceite correspondente na lista de testes da Etapa A.

US 39 (Conversão UTC na stg → America/Sao_Paulo no dw): Não existe nenhum critério de aceite testando casos de borda de virada de dia (ex.: pedido criado às 01:30 UTC = 22:30 BRT do dia anterior) nas fixtures da Etapa A ou Etapa B.