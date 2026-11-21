1. Suposições não verificadas ou provavelmente erradas
1.1. Testing Decisions, seam 2 — SQL Server local não é um substituto honesto do Synapse Dedicated
Risco de falsa confiança
O PRD reconhece que COPY INTO será testado somente no Synapse, mas ainda atribui ao SQL Server local um papel amplo demais como seam dos scripts stg/dw/ctl.

A distinção necessária é:
Recurso	SQL Server local como teste
Regras de validação e rejeição	Adequado
ISJSON, JSON_VALUE, OPENJSON	Adequado para testar parte da lógica; não prova compatibilidade integral
Contagem, reconciliação e regras de negócio	Adequado
COPY INTO do Synapse	Não substitui
CREATE TABLE AS SELECT (CTAS) do Dedicated	Não substitui
Distribuição HASH, ROUND_ROBIN e REPLICATE	Não substitui
Movimentação de dados entre distribuições	Não substitui
Restrições específicas de MERGE no Dedicated	Não substitui
HEAP no contexto do armazenamento distribuído	Não substitui

O Dedicated SQL Pool é um mecanismo MPP com distribuição física dos dados. Essa característica altera a execução de consultas, joins e operações de escrita. O SQL Server local não reproduz esse comportamento. 
Microsoft Learn+1


Há um detalhe particularmente importante em MERGE: no Synapse, WHEN NOT MATCHED BY TARGET exige que a tabela de destino seja HASH distribuída. A documentação também registra problemas em builds antigos que podem deixar linhas em distribuições incorretas. Um MERGE que funciona no SQL Server local, portanto, não comprova que a implementação equivalente está correta no Dedicated. 
Microsoft Learn+1


O seam 2 é válido para testar a lógica de transformação, não a implementação física do Warehouse. O PRD precisa declarar essa fronteira de maneira mais rigorosa.

Também não encontrei um teste específico de CTAS nos critérios de aceite. Se a etapa B depender de CTAS para SCD2 ou reconstrução de fatos, o teste local não demonstra sua validade no Dedicated.
1.2. Story 35 — A distribuição da stg está implícita
O requisito pede stg em HEAP, mas não especifica a distribuição da tabela.

HEAP e distribuição são decisões distintas:
- HEAP: organização física da tabela sem índice clustered.
- ROUND_ROBIN, HASH e REPLICATE: como os dados são distribuídos entre as distribuições do Dedicated.
A Microsoft recomenda HEAP e ROUND_ROBIN para tabelas de staging em cenários de ingestão. 
Microsoft Learn+1


Não assumiria que a definição de HEAP resolve a configuração física da tabela.

Ajuste: declarar explicitamente DISTRIBUTION = ROUND_ROBIN para a staging, caso essa seja a intenção, e testar a definição no Dedicated. Para o dw, a distribuição deve ser escolhida por tabela e padrão de consulta, não herdada automaticamente da staging.
1.3. Story 35 — O workaround CSV pode ser desnecessário, mas precisa ser comparado com JSONL nativo
O PRD escolhe carregar JSONL como texto usando COPY INTO com formato CSV e delimitador inexistente.

Isso pode fazer sentido para preservar o JSON bruto em uma coluna e aplicar ISJSON posteriormente. O problema é tratar esse caminho como única alternativa sem comparar com o suporte nativo.

A documentação atual do COPY INTO inclui FILE_TYPE = 'JSONL', com mapeamento de campos por JSON Path. Portanto, o Dedicated possui uma opção nativa que merece ser testada com o envelope real do Airbyte. 
Microsoft Learn+1


Não estou afirmando que o JSONL nativo substitui necessariamente o carregamento do documento inteiro como texto: é preciso comprovar como o parser mapeia o objeto completo para a coluna pretendida e como trata linhas inválidas.

A comparação deveria responder:
1. O JSONL nativo consegue preservar o documento completo em uma coluna?
2. Como se comporta com linhas malformadas?
3. Como são tratados UTF-8, quebras de linha e caracteres especiais?
4. É possível manter a separação entre linha rejeitada e falha bloqueante?
5. Qual caminho é mais simples para o envelope _airbyte_data?
O caminho CSV precisa especificar o FIELDTERMINATOR, FIELDQUOTE, ROWTERMINATOR e encoding exatos. “Delimitador inexistente” não é uma configuração reproduzível.
1.4. Story 31 — A vida útil do slot CDC pode quebrar a continuidade entre sincronizações
O texto diz que o slot e a publicação do Postgres só existam enquanto houver sync previsto e que criação e remoção exijam aprovação.

Há uma ambiguidade importante: o Airbyte precisa manter o estado de posição do WAL entre sincronizações. A documentação descreve que ele retoma a leitura a partir da posição anteriormente sincronizada. 
Airbyte Docs+1


Se “só existam enquanto há sync previsto” significar remover o replication slot ao desligar o Airbyte depois de cada janela, a próxima sincronização não terá continuidade CDC.

O desligamento do processo Airbyte não deve ser confundido com a remoção do slot.

Ajuste: deixar explícito que o processo local pode ficar desligado entre janelas, mas o slot precisa permanecer enquanto a conexão CDC estiver em uso. A remoção deve ser uma operação excepcional e acompanhada de um procedimento de resnapshot/reinicialização.
1.5. Stories 41, 42 e 48 — Idempotência da stg não equivale à idempotência do Warehouse
O PRD separa corretamente o reprocessamento da staging e a deduplicação no dw, mas não demonstra que os dois mecanismos produzem o mesmo estado depois de uma falha parcial.

São garantias diferentes:
1. Idempotência do arquivo: o mesmo arquivo não é carregado duas vezes.
2. Idempotência do lote: reprocessar o lote produz o mesmo conjunto na stg.
3. Deduplicação de eventos: a mesma alteração CDC não gera duas aplicações no dw.
4. Consistência do estado: a falha entre a gravação dos dados e a atualização do ctl não deixa o sistema acreditar que algo foi processado quando não foi.
A Story 48 fala em deduplicar por chave e posição do log. Ainda falta definir a chave determinística do evento. Não basta afirmar “chave e posição”: é necessário especificar a composição considerando origem, tabela, chave primária, posição do log e eventual desempate disponibilizado pelo conector.

Também não há evidência de que o processamento do dw seja idempotente após um lote já parcialmente aplicado.

O Airbyte documenta CDC com posição de log persistida entre sincronizações, mas isso não elimina a necessidade de deduplicação no consumidor. 
Airbyte Docs

1.6. Story 4 — A contingência por Azure SQL Database serverless contradiz uma restrição fixa do projeto
O PRD oferece como alternativa migrar para Azure SQL Database serverless se houver problema com a cota do Synapse.

Isso não é uma contingência dentro da arquitetura aprovada. É uma mudança de plataforma.

O documento estabelece Synapse Dedicated como requisito fixo, e o SQL Database serverless não é um substituto equivalente ao Dedicated SQL Pool.

Ajuste: separar as contingências em duas categorias: contingência para conseguir executar o Synapse Dedicated (região, cota, chamado, momento de abertura) e decisão de cancelar/replanejar o projeto caso a cota não seja obtida. Não manter uma alternativa que viola a restrição declarada.
1.7. Story 30 — A troca para dlt contradiz a restrição de Airbyte local
A Story 30 diz que o dono quer uma decisão registrada para trocar para dlt se o Airbyte cair novamente.

Mas a restrição fixa é Airbyte local.

O plano B proposto troca justamente o componente que foi declarado invariável. Não é uma contingência de implementação; é uma mudança arquitetural.

Ajuste: substituir essa história por um procedimento de recuperação do Airbyte: diagnóstico, repetição controlada, restauração do estado, resnapshot quando necessário e critério de interrupção. Caso a restrição mude futuramente, a troca pode ser tratada como outro projeto.
1.8. Story 39 — America/Sao_Paulo pode não ser um identificador válido em AT TIME ZONE
A intenção de manter UTC na staging e calcular o dia de Brasília no dw é clara. A implementação, porém, precisa distinguir identificador IANA de identificador Windows.

O SQL Server usa nomes de fuso no formato Windows para AT TIME ZONE, e sys.time_zone_info expõe os identificadores válidos nesse formato. 
Microsoft Learn+2


Se o script usar literalmente:
AT TIME ZONE 'America/Sao_Paulo'


não se deve presumir que funcionará no Synapse.

Ajuste: consultar sys.time_zone_info no Dedicated e definir o identificador Windows correspondente, por exemplo, validar E. South America Standard Time. O teste deve incluir registros próximos à meia-noite UTC e à meia-noite de Brasília.

2. Lacunas — o que o PRD não cobre, mas deveria
2.1. Seção Solution / User Story 1 — “Três arquiteturas prontas” não tem definição operacional
A conta só deve ser aberta quando Azure Warehouse, Lakehouse e Kappa estiverem prontos.

Mas o PRD não define o que significa “prontos” para cada projeto.

Existe uma diferença enorme entre:
- Terraform validado.
- Código revisado.
- Pipeline declarado.
- Testes locais concluídos.
- Infraestrutura efetivamente provisionada.
- Integração validada com serviços Azure reais.
As últimas categorias dependem de uma conta e de testes que o próprio PRD adia para depois da abertura.

Isso cria um gate potencialmente circular: a conta depende de projetos prontos, mas a prova de funcionamento dos projetos depende da conta.

Falta: um checklist de prontidão pré-conta por arquitetura, com critérios que não dependem de Azure, e uma lista separada de validações pós-conta. Também faltam responsáveis, dependências externas, sequência e critério de conclusão dos outros dois projetos.

O plano não demonstra que esse gate será atingido antes de começar o prazo de 30 dias. Não é necessariamente inviável; é que não existe evidência suficiente para considerá-lo previsível.
2.2. Stories 41, 42 e 48 — Falta definir a transação lógica entre stg, dw e ctl
O ctl controla lote × tabela × arquivo, mas não há uma máquina de estados suficientemente detalhada.

Por exemplo:
1. O COPY INTO termina.
2. Os dados entram na stg.
3. A aplicação do lote no dw começa.
4. O procedimento falha.
5. O ctl fica atualizado parcialmente ou não é atualizado.
O que acontecerá na próxima execução?

O PRD não define estados como DISCOVERED, LOADING, LOADED, REJECTED, APPLIED, FAILED ou equivalentes. Os nomes são livres; o que falta é o contrato das transições.

Também não está definida a ordem de confirmação: o arquivo é marcado como carregado após o COPY, após a validação, ou somente após a aplicação no dw?

Falta: um desenho explícito de estados e pontos de recuperação para cada etapa, inclusive quando somente parte dos arquivos de uma tabela foi processada.
2.3. Stories 43 e 45 — A reconciliação monetária está conceitualmente incompleta para CDC
O PRD exige que a soma monetária da stg corresponda à soma monetária da origem.

Essa regra não é válida automaticamente para uma staging com uma linha por evento CDC.

Considere um pedido de R$ 100 que é atualizado para R$ 120:
- A origem atual contém R$ 120.
- O log CDC pode conter a versão anterior e a nova versão.
- A soma dos eventos não é R$ 120.
O mesmo ocorre com exclusões, estornos e snapshots iniciais.

Portanto, comparar a soma de todos os eventos recebidos na stg com a soma atual da tabela operacional pode acusar erro em uma carga correta, ou esconder um problema se os eventos forem compensatórios.

Falta: definir qual reconciliação é aplicável:
- Estado atual reconstruído na mesma posição de log versus snapshot da origem.
- Delta financeiro líquido do lote, com regra de sinais por operação.
- Snapshot inicial comparado com a origem em um mesmo instante.
- Reconciliação por entidade financeira, e não somente por tabela operacional.
A regra precisa considerar a semântica dos eventos INSERT, UPDATE, DELETE e do snapshot inicial.
2.4. Stories 43 e 45 — Falta o contrato numérico de valores financeiros
“Exato em centavos” não é um tipo de dado nem uma regra de arredondamento.

O PRD não define:
- Precisão e escala de DECIMAL/NUMERIC.
- Escala de cada campo monetário.
- Regra de arredondamento.
- Tratamento de valores negativos.
- Tratamento de valores nulos.
- Moeda e eventual conversão.
- Em que etapa arredondar: origem, staging, fato ou apresentação.
Também não define tolerância para comparação entre agregados, embora a finalidade seja fechar em centavos.

Falta: contrato monetário com testes de limites, valores negativos, frações de centavo, arredondamento e overflow. Para o objetivo declarado, tipos aproximados como FLOAT não devem ser usados nos valores financeiros.
2.5. Stories 56–60 — Falta uma política de fechamento e reabertura de período
A Story 59 diz que o mesmo período consultado duas vezes deve devolver o mesmo número.

Isso não é garantido apenas por SCD2.

Um evento atrasado pode chegar depois do fechamento. Um estorno pode ser registrado posteriormente. Um evento CDC pode ser reprocessado. Uma correção operacional pode alterar a interpretação de um período passado.

O PRD não define:
- Quando o período é considerado fechado.
- Qual é o instante de corte dos dados.
- Se períodos fechados são imutáveis.
- Como tratar eventos atrasados.
- Se uma correção gera restatement do período anterior.
- Como distinguir valor original fechado de valor revisado.
- Como identificar a versão do fechamento consultada.
Falta: um identificador de fechamento ou watermark reproduzível, uma política para dados tardios e uma regra para reabrir ou restatar um período.

Sem isso, “mesmo período, mesmo número” é uma expectativa, não um contrato técnico.
2.6. Problem Statement / Stories 54–55 — O requisito D-1 até 08:00 desapareceu
No grill anterior, o requisito era disponibilizar o fechamento D-1 até as 08:00 de Brasília.

O PRD atual, porém:
- Mantém o gatilho diário desligado.
- Exclui operação agendada.
- Define uma a três cargas manuais no projeto inteiro.
- Não possui mecanismo de espera ou recuperação automática do Airbyte.
Isso não atende ao requisito D-1 das 08:00.

Pode ser uma mudança legítima de escopo, mas ela precisa ser explícita. Hoje o PRD parece preservar o problema de negócio de fechamento diário enquanto remove o mecanismo que sustentaria a disponibilidade diária.

Falta: registrar que o D-1 às 08:00 foi abandonado nesta entrega, ou incluir uma história e critérios que demonstrem como será cumprido. Com as restrições atuais, não se pode apresentar o resultado como um fechamento diário operacional.
2.7. Story 14 — O backup do Terraform state não tem procedimento de restauração
O state remoto terá lock, RBAC e versionamento do blob. Isso protege contra alguns tipos de erro, mas não define como recuperar o estado.

Falta testar:
- Restauração de uma versão anterior do blob.
- Recuperação após corrupção do state.
- Recuperação após perda do lock.
- Tratamento de state divergente da infraestrutura real.
- Procedimento para importar recurso criado fora do Terraform.
A Story 14 pede capacidade de recuperação, mas o critério de aceite não demonstra recuperação.
2.8. Stories 29 e 68 — A regra de não expor customers/drivers não tem teste de vazamento
O PRD determina que nenhum registro cru apareça em logs, documentos ou PRs, mas não define uma prova dessa garantia.

A Story 29 pede que a prova local guarde apenas estrutura e metadados CDC. A Story 68 proíbe registros crus em logs, docs e PRs. Nenhuma das duas especifica:
- Como inspecionar os artefatos gerados pelo Airbyte.
- Como testar os logs do processo.
- Como impedir que fixtures reais sejam adicionadas ao repositório.
- Como verificar os logs de atividades do ADF.
- Como verificar os outputs de CI.
Mesmo sendo sintéticos, são tratados como dados de produção. A política precisa de um teste negativo de exposição, não apenas de uma instrução ao agente.
2.9. Stories 67 e 69 — Falta um procedimento de encerramento
A Story 67 determina que a landing seja removida no fim do projeto. A Story 69 limita a autonomia do agente. Mas não há um critério de encerramento que verifique o estado final da assinatura.

Falta uma checklist para confirmar:
- Pool pausado.
- Recursos de compute não necessários removidos ou desativados.
- Acesso SAS revogado.
- Slots CDC removidos deliberadamente, se não houver mais sincronização.
- Landing removida conforme política.
- State remoto preservado ou removido conscientemente.
- Budget e alertas tratados.
- Nenhum recurso pago esquecido.
A remoção da landing não deveria ocorrer antes de decidir o destino das evidências e do state necessários ao portfólio.

3. Alternativas mais simples ou mais robustas que não foram consideradas
3.1. Testing Decisions, seam 2 — Separar testes de lógica de testes de plataforma
Em vez de tentar fazer o SQL Server local representar o Synapse, eu separaria o conjunto de testes em duas camadas.

Camada local, sem Azure:
- Fixtures JSONL.
- ISJSON e extração de campos.
- Validação de schema.
- Regras de rejeição.
- Reconciliação monetária com semântica explícita.
- Deduplicação determinística.
- Máquina de estados do ctl.
- Reexecução e recuperação após falhas simuladas.
- Scripts compatíveis com SQL Server quando a lógica não depender de sintaxe exclusiva do Synapse.
Camada Dedicated, depois da abertura da conta:
- DDL real com distribuição e HEAP.
- COPY INTO do ADLS.
- Comparação CSV-texto versus JSONL nativo.
- Parsing do envelope real do Airbyte.
- CTAS.
- MERGE, incluindo NOT MATCHED BY TARGET.
- Procedimentos com tabelas HASH e ROUND_ROBIN.
- Consultas que dependem de movimentação entre distribuições.
- Pausa com consultas e transações em andamento.
O SQL Server continua útil. Apenas deixa de servir como evidência de compatibilidade com a engine distribuída.
3.2. Story 35 — Testar os dois caminhos de ingestão em vez de fixar o workaround antecipadamente
Manteria o Dedicated e o Airbyte, mas usaria o primeiro teste real para comparar:
- COPY INTO com FILE_TYPE = 'JSONL' e JSON Path.
- COPY INTO como CSV/texto, preservando a linha inteira.
O caminho escolhido seria aquele que melhor atende aos requisitos de preservar payload, rejeitar JSON quebrado e manter o controle de arquivo.

Não há motivo para decidir essa questão somente com base no que o SQL Server local consegue fazer.
3.3. Stories 41, 42 e 48 — Deduplicar por evento e tornar o processamento repetível por lote
Uma forma mais robusta de implementar a lógica seria estabelecer duas chaves distintas:
- Chave do lote/arquivo: controla ingestão física e reprocessamento.
- Chave do evento: controla a aplicação lógica no dw.
A aplicação do lote deve ser determinística:
1. Identificar os arquivos do lote.
2. Verificar quais já foram carregados.
3. Carregar os ainda pendentes.
4. Validar contagens e rejeições.
5. Deduplicar eventos pela chave definida.
6. Aplicar as mudanças no dw.
7. Registrar o estado final no ctl.
O reprocessamento deve conseguir reconstruir o mesmo estado mesmo quando a execução tiver falhado entre as etapas 4 e 7.

Uma fixture útil é executar falhas artificiais em cada fronteira: após o COPY, após validação, durante o MERGE e antes de atualizar o ctl. Reexecutar e comparar o estado final é uma prova muito mais forte que executar o mesmo script duas vezes sem interrupção.
3.4. Stories 51 e 69 — Separar a pausa do pool da verificação da pausa
A regra de segurança não deveria depender exclusivamente da execução bem-sucedida de uma atividade no mesmo pipeline.

Uma implementação compatível com o desenho atual seria:
- O ADF tenta pausar o pool.
- O ADF consulta o estado até confirmar Paused, com timeout e tentativas.
- O resultado registra sucesso ou falha da pausa.
- O usuário executa uma verificação independente via Azure CLI ao fim da carga.
- Existe um comando manual documentado para pausa de emergência.
A verificação independente não precisa ser outro serviço pago. Pode ser um passo de operação local, desde que não dependa do mesmo caminho de execução que falhou.

Se a pausa falhar e não houver verificação independente, a garantia real é “ADF tenta pausar”, não “o pool nunca fica ligado”.
3.5. Stories 1 e 2 — Criar um gate de prontidão por projeto
Em vez de uma declaração genérica de que as três arquiteturas devem estar prontas, usaria uma matriz simples:
Projeto	Pronto sem conta	Depende de Azure
Warehouse	Terraform validado, SQL local, Airbyte local e pipeline declarado	Dedicated, ADLS, ADF e permissões reais
Lakehouse	Código, infraestrutura declarada e testes locais definidos	Integração com os serviços Azure
Kappa	Código, infraestrutura declarada e testes locais definidos	Event Hubs e conectores reais

A abertura da conta seria autorizada quando os itens da coluna sem conta estivessem concluídos e os testes com Azure estivessem planejados em uma sequência com orçamento e prioridade.

Isso preserva a intenção de não gastar os 30 dias desenvolvendo código, sem tornar a prontidão dependente de uma prova que só existe depois do cadastro.
3.6. Story 59 — Materializar a identidade do fechamento
Para garantir reprodutibilidade, o fechamento deveria guardar seu próprio contexto, por exemplo:
- Período de negócio.
- Watermark/posição de CDC usada.
- Momento do corte.
- Versão das regras.
- Identificador da execução.
- Estado do fechamento: aberto, fechado ou restatado.
Isso é mais confiável do que simplesmente repetir uma consulta sobre tabelas que continuam recebendo eventos.

4. Riscos concretos que o PRD ignora
4.1. Story 51 — “Pausa em qualquer desfecho” não é garantida pelo fluxo descrito
Risco alto
A implementação diz:

Web resume → Until Online → verificação de lote → procedures → Web pause

Há três problemas.

Primeiro: cancelamento. As dependências do ADF possuem as condições Succeeded, Failed, Skipped e Completed. Completed significa que a atividade anterior terminou em sucesso ou falha; Skipped é uma condição separada. Isso não estabelece uma garantia de que o caminho de pausa será executado quando o pipeline inteiro for cancelado manualmente. 
Microsoft Learn+1


Segundo: falha da própria pausa. Se a atividade Web pause falhar por timeout, indisponibilidade ou autorização, o próprio pipeline não pode garantir que conseguiu desligar o pool.

Terceiro: confirmação de estado. A resposta positiva da chamada de pausa não deve ser confundida com a confirmação de que o estado final já é Paused. A Microsoft documenta que pausa e retomada podem levar vários minutos e recomenda verificar o estado antes de seguir. 
Microsoft Learn+1


O Dedicated também cancela operações em andamento quando é pausado. Transações abertas são revertidas, e operações longas de UPDATE e DELETE podem tornar a pausa demorada. 
Microsoft Learn+1


O que precisa ser testado: falha do resume, timeout do Until, erro de procedure, atividade ignorada, cancelamento manual, timeout da pausa, erro da própria pausa e falha na confirmação do estado. A exigência atual testa apenas sucesso e erro forçado de execução, o que não cobre a garantia anunciada.
4.2. Story 52 — A ordem das atividades contradiz o critério de não ligar o pool sem lote
O pipeline descrito em Implementation Decisions faz:
1. Resume.
2. Aguarda Online.
3. Verifica lote novo.
4. Executa procedures.
Mas a Story 52 exige que, sem lote novo, a execução termine sem ligar o pool.

Na ordem atual, o pool já foi retomado antes da verificação.

Isso não é uma lacuna de teste: é uma contradição direta entre implementação e requisito.

Correção: verificar a existência de lote novo antes do Web resume. Só depois de confirmar lote elegível deve solicitar a retomada.
4.3. Story 20 — RBAC não contempla claramente a consulta do estado do pool
A Story 20 cita permissões para resume e pause, além do acesso como usuário do banco.

Mas as Stories 50 e 51 também exigem consultar o estado do pool para aguardar Online e confirmar Paused.

Essa consulta precisa de permissão de leitura do recurso. Um papel personalizado com somente ações de retomada e pausa pode não ser suficiente para a implementação descrita.

A lista de operações disponíveis deve incluir a leitura do recurso, além de pause e resume. 
Microsoft Learn+1

4.4. Stories 7, 8, 11, 12 e 70 — O teto de US$ 20 não tem mecanismo de controle verificável
O PRD tem uma meta de custo de US$ 20 para o Warehouse e reserva de 25% do crédito para os outros projetos.

Mas a Story 8 não define como comprovar essa meta.

O budget gera alertas; ele não bloqueia automaticamente o consumo. O próprio PRD reconhece atraso de atualização dos custos. Portanto, não existe uma garantia de que o usuário será avisado antes de passar de US$ 20.

Também não há uma metodologia de alocação do crédito compartilhado entre Warehouse, Lakehouse e Kappa.

Falta operacional:
- Delimitar os recursos incluídos no custo do Warehouse.
- Definir como identificar o custo desses recursos, por exemplo, por resource group ou tags.
- Incluir armazenamento do Dedicated mesmo durante a pausa.
- Incluir ADLS, ADF e recursos auxiliares.
- Definir o momento de consulta do custo efetivo.
- Definir como demonstrar que a reserva dos outros projetos foi preservada.
O valor da hora do pool não representa o custo total da solução. A Microsoft confirma que a computação deixa de ser cobrada durante a pausa, mas o armazenamento permanece. 
Microsoft Learn

4.5. Story 19 — “Zero segredos na nuvem” contradiz a senha guardada no state
A Story 17 afirma que não haverá segredos na nuvem.

A Story 19 diz que o Synapse será criado com senha SQL aleatória, armazenada somente no Terraform state, e depois passará para autenticação exclusivamente Entra.

Mas o state é remoto e fica em armazenamento na nuvem. Além disso, marcar um valor como sensitive não significa removê-lo do state.

A própria história declara que a senha será guardada no state.

Isso é uma contradição documental e de segurança.

Ajuste: distinguir claramente:
- Segredos de aplicação em runtime.
- Credencial temporária de provisionamento.
- Valores sensíveis persistidos no state.
E definir o que acontece com a senha depois da migração para Entra: revogação, rotação ou manutenção desabilitada. “Não usar para conexão” não é o mesmo que “não existir”.
4.6. Story 14 — O versionamento do state pode preservar justamente o segredo que se pretende eliminar
O versionamento do blob permite recuperar versões anteriores do state, mas também pode preservar versões antigas contendo a senha de administrador da Story 19.

Logo, não basta proteger a versão atual do state: é necessário considerar o histórico de versões e o prazo de retenção.

O PRD não define como um segredo que precise ser revogado será tratado nas versões antigas.

Isso se torna especialmente relevante porque a Story 19 coloca explicitamente a senha dentro do state.
4.7. Stories 31 e 48 — O estado do CDC e a deduplicação precisam sobreviver ao reprocessamento
A documentação do Airbyte informa que o estado de leitura do WAL é mantido entre sincronizações. 
Airbyte Docs


O PRD não define como esse estado é coordenado com:
- Reinício do container.
- Reexecução de uma sincronização.
- Falha de escrita no destino.
- Reprocessamento manual de um lote antigo.
- Reset de conexão.
- Invalidação de slot.
Se o Airbyte avançar seu estado, mas o lote correspondente não for efetivamente aplicado no dw, o reprocessamento precisa vir da landing, não depender de o Airbyte emitir novamente os eventos.

A landing inteira até o fim do projeto ajuda, mas a associação entre cada sync e seus arquivos precisa estar definida. A chave lote × tabela × arquivo ainda não diz como um lote é identificado a partir de uma execução concreta do Airbyte.
4.8. Stories 43 e 45 — A soma financeira pode gerar falsos positivos ou falsos negativos
O problema da comparação entre a soma da stg e a soma da origem é especialmente perigoso para CDC.

Se uma linha sofrer duas atualizações, o log carrega mudanças, enquanto a origem representa o estado final. Se uma linha for excluída, a origem já não contém seu valor, mas o log pode conter o evento de exclusão e a versão anterior.

A reconciliação precisa comparar grandezas semanticamente equivalentes.

Caso contrário, há risco de bloquear lotes corretos, aceitar lotes incorretos ou implementar uma regra de reconciliação que não consegue ser satisfeita em operação normal.
4.9. Stories 56–66 — O veredito do agente pode virar um critério subjetivo
A Story 66 transforma o veredito resolve do cliente-financeiro em critério de aceite da última task.

Mas o PRD não define como a avaliação será reproduzida nem o que separa resolve de resolve parcialmente.

A Story 60 menciona RN-33, e a Story 61 menciona chaves órfãs, mas não existe uma matriz que relacione cada pergunta do Financeiro com:
- Consulta de evidência.
- Resultado esperado.
- Tolerância permitida.
- Massa de teste.
- Critério de aprovação.
Sem isso, o agente pode produzir um parecer plausível sem que a conclusão seja reproduzível por outro avaliador.

5. Critérios de aceite que não são realmente testáveis, ou user stories sem critério correspondente
Stories	Problema no aceite atual	O que falta para ser testável
1–2	“Três arquiteturas prontas” e “lista verificável” não têm definição de pronto.	Checklist por projeto, responsável, evidência exigida e dependências externas.
3	“OPENJSON e autenticação testados” não define o resultado esperado.	Query de referência, payload conhecido, resultado exato e validação de autenticação sem SQL Login.
4	Contingência fala em chamado e decisão após três dias, mas não define quando a decisão é considerada concluída.	Critério de cota negada, registro do chamado e decisão formal. Remover a alternativa SQL Database se a restrição Dedicated for invariável.
5	“Pool nunca apagado” não tem teste de proteção contra destruição acidental.	Verificação do plano Terraform e regra de proteção contra destroy do recurso, com teste negativo.
6 e 11	Exibir plan e estimativa não prova que a estimativa está atualizada nem que o apply aguarda aprovação.	Fonte e data do preço, região, recurso, cálculo, artefato publicado e bloqueio sem aprovação.
8	Não existe critério mensurável para US$ 20 e reserva de 25%.	Relatório de custo por escopo, período e resource group, com método de atribuição.
9 e 12	A lista de recursos ao fim da sessão e o lembrete de cobrança por hora não possuem evidência de execução.	Checklist de sessão ou log de encerramento com estado do pool e custo estimado.
10	Não há critério que prove que o usuário só dispara ADF após a sincronização terminar.	Evidência da execução Airbyte concluída e identificação do lote passado ao pipeline.
13–14	terraform validate e plan não demonstram lock, RBAC ou recuperação do state.	Teste de lock concorrente, tentativa de acesso não autorizado e restauração de versão anterior.
15–16	plan com env=prd não prova isolamento entre estados ou ausência de colisão de nomes.	Backends distintos, nomes exclusivos e verificação de que o plano de prd não altera recursos de dsv.
17–19	Há contradição entre zero segredos na nuvem e senha armazenada no state.	Critério de rotação/revogação da senha e verificação do state, inclusive versões anteriores.
20	O papel lista pause/resume, mas o pipeline também consulta estado.	Teste de leitura de estado com a identidade do ADF e teste de negação para ações não necessárias.
22–26	Stub T1–T8 não comprova OIDC, aprovação, restrição por tag ou proteção de logs na esteira real.	Separar explicitamente “stub validado” de “deploy real validado”; evidência de cada gate depois da conta.
27	Uma execução sem exit 137 não prova estabilidade do Airbyte.	Limite de memória observado, duração, número de registros, arquivos gerados e resultado de uma nova execução.
28	Não há teste de que a geração do histórico terminou antes da prova.	Condição verificável de fim do simulador e evidência de que a sincronização ocorreu depois dela.
29 e 68	Não há teste que prove a ausência de registros crus nos artefatos.	Inspeção dos arquivos, logs e outputs, com busca por valores-sentinela conhecidos.
30	A troca para dlt entra em conflito com a restrição fixa de Airbyte local.	Substituir por critérios de recuperação do Airbyte, sem trocar o componente.
31	Não há critério para comprovar continuidade do slot entre duas sincronizações.	Executar duas syncs separadas, com alterações entre elas, e comprovar captura completa sem remover o slot.
32	“Checagem somente leitura do espaço livre” não define valor mínimo aceitável.	Limite mínimo, fonte da medição, comportamento abaixo do limite e prova de não alteração do volume Postgres.
33	A confirmação de DELETE no simulador não tem critério de aceite.	Fixture com exclusão e prova de como ela é refletida na origem incremental ou no snapshot.
34	O limite de memória do Docker é uma premissa, não um critério testável.	Pico de memória durante sync, limite de segurança e resultado com simulador desligado.
35	O workaround de CSV não tem critério para validar delimitadores, encoding e payload completo.	Testes de linha JSON válida, JSON inválida, caracteres especiais, UTF-8, terminadores e carga real no Dedicated.
37	O fallback JSON_VALUE não define quais propriedades precisam ser extraídas nem como lida com campos ausentes.	Payloads de referência e resultado esperado para cada caminho.
38	Mapeamento CDC não possui teste que cubra todas as operações e sua ordenação.	Fixtures de insert, update, delete, snapshot e reentrega, com operação, posição e sequência esperadas.
39	“UTC na stg e Brasília no dw” não define um teste de fronteira de data.	Casos próximos à meia-noite e verificação do identificador de fuso aceito pelo Synapse.
40	A chave do ctl é definida, mas não há teste de colisão entre arquivos ou lotes.	Duas syncs distintas da mesma tabela e arquivos com nomes semelhantes, verificando a chave de controle.
41–42	Repetir o mesmo lote e obter a mesma contagem não prova recuperação após falha parcial.	Injeção de falha entre COPY, validação, aplicação no dw e atualização do ctl.
43–45	O critério monetário não define qual agregado é comparável à origem quando a stg contém eventos CDC.	Reconciliação de estado ou delta, com regra de sinais, precisão decimal e resultado exato em centavos.
46	“Coluna removida” não cobre todos os tipos de mudança de schema.	Testes de coluna adicionada, removida, renomeada, tipo alterado e envelope alterado.
47	Aplicar scripts duas vezes no SQL Server local não comprova idempotência no Dedicated.	Aplicação real em Dedicated, incluindo procedimentos, CTAS e MERGE quando utilizados.
48	Não há teste que comprove deduplicação diante de reentrega e eventos fora de ordem.	Mesmo evento repetido, eventos distintos da mesma PK, posição repetida quando aplicável e replay do lote.
49–51	Os testes feliz/erro não cobrem falha da retomada, cancelamento, timeout e falha da pausa.	Matriz de falhas e verificação independente do estado final.
52	A ordem descrita retoma o pool antes de verificar lote novo.	Teste sem lote que prove ausência de chamada de resume.
53	Concorrência 1 não prova que duas execuções manuais não disputarão o mesmo lote.	Duas chamadas simultâneas e comprovação de serialização e ausência de dupla aplicação.
54–55	Gatilho desligado e limite de 1–3 cargas são controles operacionais sem evidência.	Verificação do estado desabilitado do trigger e registro de cada execução manual.
56–60	Critérios de negócio não definem massa de referência, corte, atraso de eventos e reabertura de períodos.	Casos de fechamento com valores conhecidos, watermark fixo e política de restatement.
61	“Chaves órfãs detectadas” não define se o teste deve falhar ou apenas registrar.	Resultado esperado, tolerância zero ou exceção documentada e critério de bloqueio.
62	“Modelagem feita antes da conta” não tem evidência objetiva de conclusão.	Aprovação do modelo, granularidade, chaves e regras de fatos/dimensões.
63	A granularidade de sync do SCD2 Oracle é declarada, mas não demonstrada.	Duas ou mais versões entre syncs e teste de que o resultado mantém apenas a versão efetivamente observável.
64	“Task de medição” não define o que será medido nem como dimensionará horas de DW100c.	Volume por tabela, quantidade de arquivos, duração, linhas/s e estimativa de carga.
65–66	Criação de agentes e veredito do cliente não possuem critérios de consistência.	Casos de avaliação e matriz pergunta de negócio → consulta → evidência → veredito.
67	Remover a landing no fim não define o que será preservado para auditoria e portfólio.	Checklist de encerramento e evidência de remoção/retention dos recursos.
69	Instrução de agente não prova restrição efetiva de permissões.	Teste negativo de escrita em prd, disparo de carga e pausa de pool pela identidade/ambiente do agente.
70	O lembrete de atraso de budget não comprova que o usuário compreendeu ou consegue controlar o gasto.	Procedimento de acompanhamento independente do custo, com frequência e responsável definidos.

Pontos que eu bloquearia antes de considerar o PRD pronto para virar tasks
1. Story 52: corrigir a ordem do pipeline; hoje contradiz o próprio critério de aceite.
2. Story 51: substituir a promessa absoluta de pausa por uma estratégia demonstrável, com tratamento de cancelamento e verificação independente.
3. Stories 41, 42 e 48: especificar a máquina de estados e os testes de recuperação/deduplicação.
4. Stories 43 e 45: corrigir a semântica da reconciliação monetária para dados CDC.
5. Testing Decisions: delimitar explicitamente o que o SQL Server local prova e o que somente o Dedicated pode validar.
6. Story 1: transformar a prontidão das três arquiteturas em gate objetivo, sem exigir antes da conta evidências que só podem ser produzidas depois dela.
7. Stories 17 e 19: resolver a contradição sobre segredos no Terraform state.