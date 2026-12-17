1. Suposições não verificadas ou provavelmente erradas
1.1. US5 — O budget de US$ 25 não é um limite mecânico de consumo
Problema crítico
O PRD atribui ao budget alert uma garantia que o recurso não oferece.

O Azure Cost Management deixa explícito que:
- O budget gera notificações quando os limites são ultrapassados.
- Não interrompe recursos.
- Não bloqueia consumo.
- Os dados de custo normalmente chegam com atraso de 8 a 24 horas.
- A avaliação dos budgets ocorre a cada 24 horas.
Portanto, criar um budget de US$ 25 com alertas em 50%, 80% e 100% não transforma esse valor em teto de consumo. O mesmo problema afeta a regra de parada em US$ 15: quando o alerta chegar, o consumo real poderá já estar significativamente acima desse valor. 
Microsoft Learn+1


Correção necessária: US5 precisa ser descrita como mecanismo de monitoramento, não de contenção. O controle de gasto deve depender de uma política operacional adicional: orçamento prévio por execução, aprovação explícita, duração máxima, desligamento dos recursos e conferência do consumo antes de cada nova execução.
1.2. A premissa da conta gratuita precisa ser confrontada com a elegibilidade do Databricks
Possível bloqueador de implantação
Existe uma distinção importante que o PRD não faz:
- Azure Free Account / Free Trial Subscription.
- Azure Databricks Free Trial.
A documentação atual do Azure Databricks estabelece que a assinatura Azure utilizada para criar o workspace não pode ser uma Free Trial Subscription. Para uma conta gratuita Azure, a documentação orienta migrar a assinatura para Pay-As-You-Go, remover o spending limit e solicitar aumento de quota de vCPUs. Além disso, o trial de DBUs do Azure Databricks é de 14 dias, não 30 dias. 
Microsoft Learn+1


Isso não demonstra que o projeto seja impossível utilizando créditos promocionais Azure. Demonstra que a expressão "Databricks serverless dentro da free account de 30 dias" não é suficientemente precisa para ser considerada uma premissa validada.

O que falta: identificar explicitamente o tipo de assinatura, sua elegibilidade para criar workspace Premium, disponibilidade de quota e forma de cobrança após eventual conversão da assinatura.

Não deixaria a primeira execução consumir parte dos 30 dias antes de resolver essa compatibilidade.
1.3. Premium no workspace não resolve sozinho os requisitos do Lakeflow serverless
A implementação informa:
workspace Azure Databricks (Premium)

Mas a documentação de pipelines serverless estabelece também a necessidade da edição de produto ADVANCED, além de Unity Catalog e região compatível. 
Microsoft Learn+1


São configurações distintas:
Requisito	Aplicação
Workspace Premium	Plano do workspace
Unity Catalog	Governança e acesso aos dados
Lakeflow ADVANCED	Edição do pipeline
Serverless habilitado	Configuração de compute do pipeline
Região compatível	Disponibilidade do serviço

A região eastus2 aparece como compatível com serverless para notebooks, jobs, pipelines e SQL warehouses na documentação regional atual. Portanto, a região não parece ser o principal impedimento. 
Microsoft Learn


O PRD precisa especificar a edição ADVANCED no bundle e incluí-la no cálculo de custo. A tarifa por DBU apresentada na seção 274 não substitui essa definição.
1.4. US3 — O fallback para cluster clássico não é uma contingência automática
A proposta diz:
serverless em tudo; falha → Lakeflow em cluster clássico de uma máquina.

A documentação descreve serverless e classic como configurações diferentes de compute por pipeline. A mudança depende de reconfigurar o pipeline; o classic exige configuração e gerenciamento de infraestrutura, incluindo permissões e definição de instâncias. O modo single-node é suportado nesse modelo. 
Microsoft Learn+2


Logo, o fallback não é simplesmente uma segunda opção que passa a funcionar quando o primeiro compute falha.

Falta definir:
- Qual tipo de falha permite migrar.
- Quem altera a configuração.
- Se a edição ADVANCED continua disponível.
- Se existe quota de VM na assinatura.
- Qual o custo estimado desse fallback.
- Qual o limite de gasto que autoriza tentar novamente.
Também existe uma inconsistência de ordem: a seção 286 coloca a prova do serverless antes do apply, mas o workspace que possibilita executar essa prova é criado pelo próprio Terraform. Ou existe um workspace temporário anterior, ou a ordem está errada. O PRD não descreve essa dependência.
1.5. A referência congelada não é necessariamente um juiz independente
Problema crítico
Seção 187–213, 253–272, US31–32 e A1–A9.

O PRD confunde independência de execução com independência de lógica.

A referência é calculada no PostgreSQL local, enquanto a Gold é calculada no Databricks. Isso é bom para detectar divergências de implementação, mas não garante que a regra de negócio esteja correta.

Há pelo menos quatro situações em que o mesmo erro pode passar pelos dois lados:
Critério	Possível vazamento de lógica
A1	Mesma interpretação dos status terminais e do atendimento encerrado
A3	Mesma tabela de mapeamento motivo → causa → responsável
A6	Mesma fórmula normal, mesmo p e mesmo z
A7	Mesma interpretação das RN-38 e RN-39 para reconstrução do estoque

O caso A6 é particularmente explícito: a seção 264–268 determina que a Gold e a referência utilizem a mesma aproximação normal justamente para evitar divergências.

Isso transforma a conferência em um teste de equivalência entre duas implementações da mesma fórmula. Não valida a correção estatística da fórmula.

Existe ainda uma inconsistência objetiva no A5:
- A classificação da janela depende de restaurant_profiles, proveniente do MongoDB.
- A referência descrita na seção 203–206 é calculada diretamente no PostgreSQL.
- Não existe uma fonte independente especificada para produzir o resultado esperado da posição na janela.
Portanto, a referência descrita não consegue, por si só, validar o A5.

Minha conclusão: a referência é um bom mecanismo de reconciliação entre implementações, mas o PRD ainda não demonstra que ela é um oráculo independente de negócio.

A independência precisa ser estabelecida por critério, não apenas por banco de origem diferente.
1.6. B — A exigência de zero divergência é possível, mas o contrato CDC está incompleto
Há uma distinção importante: não considero que JSONL, ausência de operações r/c ou at-least-once tornem automaticamente inviável a igualdade exata.

A documentação do Airbyte esclarece que os registros de INSERT, UPDATE e DELETE não recebem necessariamente representações diferentes no protocolo. Para CDC, são adicionados metadados como _ab_cdc_lsn, _ab_cdc_cursor, _ab_cdc_updated_at e _ab_cdc_deleted_at. O primeiro sync também faz uma fotografia inicial da fonte. 
Airbyte Docs+1


Assim, esta regra:
deleted_at preenchido → d
caso contrário → u


é uma estratégia defensável para alimentar uma tabela de estado atual.

O problema está nos detalhes que ainda não foram contratados.

a) cdc_sequence não está suficientemente especificado.

O Lakeflow atual documenta AUTO CDC INTO, com chaves e ordenação dos eventos por SEQUENCE BY. Quando uma coluna não é suficiente para determinar a ordem, é possível utilizar uma estrutura STRUCT, que desempata sequencialmente pelos campos. 
Microsoft Learn+1


O PRD declara apenas:
cdc_sequence = _ab_cdc_lsn ou _ab_cdc_cursor


Não declara:
- Tipo físico de cada sequência depois da leitura JSONL.
- Regra de conversão do LSN para um valor ordenável.
- Comportamento quando duas alterações da mesma chave possuem a mesma sequência.
- Critério secundário de desempate.
- Como comprovar que o último evento vence, inclusive quando os arquivos chegam fora de ordem.
Não estou afirmando que o Airbyte necessariamente produz empates problemáticos. Estou afirmando que o contrato não demonstra como eles são resolvidos.

b) O significado de cutoff_ts muda entre as fontes.

Este é um ponto especialmente importante.

Na documentação do conector MongoDB, _ab_cdc_updated_at possui significados diferentes:
- Em eventos de change stream, representa o momento da alteração.
- Em registros do snapshot inicial, representa o horário de sincronização.
O _ab_cdc_cursor também representa posições diferentes conforme se trate de evento ou snapshot. 
Airbyte Docs


Consequentemente, aplicar:
WHERE cdc_commit_ts <= :cutoff_ts


não significa necessariamente selecionar o mesmo conceito temporal nas duas fontes.

Se o snapshot do Mongo acontecer depois do corte, os registros podem ficar excluídos, mesmo que representem configurações válidas antes do corte. Se acontecer antes, o horário da sincronização não será o horário histórico de alteração do perfil.

Isso é particularmente relevante para o A5 e para qualquer tentativa de reconstruir janelas historicamente.

c) DELETE físico pode destruir informação necessária.

O PRD reconhece o risco de DELETE inesperado, mas a implementação proposta não apresenta uma política de quarentena suficientemente clara.

O AUTO CDC permite interpretar um evento como DELETE. Em SCD Type 1, isso remove o registro do estado atual. Em SCD Type 2, existe retenção de tombstones para tratamento de alterações fora de ordem. 
Microsoft Learn+1


Considere:
- Um registro de restaurant_order_status_transitions.
- Um registro de stock_movements.
- Um registro histórico necessário para reconstruir um atendimento.
Se algum deles receber d, emitir um aviso e continuar processando não é suficiente. A aplicação do DELETE pode remover justamente a evidência necessária para G1, G3 ou A8.

A regra deve ser explícita: quais tabelas admitem exclusão física, quais apenas registram tombstones e quais devem falhar diante de qualquer DELETE.

d) O mapeamento DECIMAL é uma mitigação válida, mas não está terminado.

O Azure Blob Storage da Airbyte documenta saída JSONL com _airbyte_data e metadados do registro. O conector também permite saída sem flattening ou com flattening. 
GitHub+1


A US13 é uma boa direção, mas não basta afirmar DECIMAL.

É necessário definir a precisão e a escala exatas de cada coluna monetária, e garantir que a conversão aconteça no primeiro parsing do JSON.

Converter posteriormente um DOUBLE para DECIMAL não recupera precisão perdida.

Também faltam testes de overflow, arredondamento e consistência da escala nas agregações.

Meu veredito sobre B: igualdade monetária de R$ 0,00 e igualdade de linhas são alcançáveis. O problema não é a exigência de zero divergência em si. É considerar que o contrato atual de sequência, corte temporal e exclusões já é suficiente para sustentá-la.
1.7. C — A fórmula de "acima do acaso" não sustenta a interpretação de 99,9% para 235 restaurantes
A expressão apresentada é:
\[
L=np+3{,}0902\sqrt{np(1-p)}
\]

O quantil \(z=3{,}0902\) é aproximadamente compatível com um teste unilateral de 99,9%, assumindo a aproximação normal.

Mas existe um erro de interpretação estatística.

O limite de 99,9% é aplicado individualmente a cada restaurante. Não significa que a probabilidade de haver algum falso positivo entre os 235 restaurantes seja 0,1%.

Sob a hipótese simplificadora de testes independentes:
\[
P(\text{pelo menos um falso positivo})
=1-(1-0{,}001)^{235}
\]

Resultado:
≈ 20,9%
Probabilidade de pelo menos um falso positivo

Para 235 testes individuais com significância de 0,1%, assumindo independência.

Isso contradiz a interpretação de que existe um limite global de 99,9% para o conjunto de restaurantes.

Outros três problemas:
1. Restaurantes pequenos: a aproximação normal pode ser ruim quando \(np\) é pequeno. A distribuição binomial é discreta e pode apresentar comportamento muito diferente da aproximação utilizada.
2. p estimado: o PRD calcula p na própria população analisada. Portanto, não está utilizando uma probabilidade nula conhecida e fixa. A incerteza dessa estimativa não aparece na fórmula.
3. Hipótese de homogeneidade: a fórmula pressupõe que as oportunidades de perda sejam comparáveis e que cada atendimento possa ser modelado como um ensaio Bernoulli com probabilidade comum. Dependência entre atendimentos, composição dos restaurantes e diferentes probabilidades de ocorrência podem invalidar essa hipótese.
Alternativa estatística:
- Calcular a probabilidade com teste binomial unilateral exato.
- Definir se o objetivo é controle de erro familiar (Holm/Bonferroni) ou descoberta exploratória (Benjamini-Hochberg).
- Se a probabilidade verdadeira do simulador for conhecida, utilizá-la como hipótese nula, em vez de estimá-la da própria população.
- Se não for conhecida, explicitar as limitações de utilizar a taxa global observada como referência.
A observação de nenhum restaurante acima do acaso continua sendo um resultado válido. Não estou questionando essa premissa de negócio. Estou questionando a interpretação do nível de confiança da marcação.
Texto colado(1).txt

2. Lacunas — o que o PRD não cobre mas deveria
2.1. G3 — A reconstrução de estoque ainda não é uma especificação implementável
US27, RN-38, RN-39 e RN-40.

Esta é provavelmente a maior lacuna funcional do documento.

A regra informa que o saldo vem da soma dos movimentos até a rejeição e que o comprometido é calculado com pedidos aceitos ainda fora de preparo.

Mas não define suficientemente os componentes da operação.

Saldo disponível

Qual é exatamente a fórmula?

Uma possibilidade seria:
\[
SaldoDisponível(t)=SaldoFísico(t)-Comprometido(t)
\]

Mas como calcular SaldoFísico(t)?

A frase "soma dos movimentos até o instante" depende de uma quantidade inicial conhecida. O PRD inclui stock_items.quantity_on_hand, mas não informa se essa quantidade é:
- O saldo inicial do histórico.
- O saldo atual da tabela de origem.
- Um saldo calculado pelo simulador em outro instante.
- Uma fotografia independente dos movimentos.
Sem conhecer essa semântica, somar os movimentos históricos não garante o saldo correto.

Estoque comprometido

Também faltam definições:
- Quais status representam reserva efetiva?
- Um pedido aceito que foi posteriormente cancelado ainda compromete estoque?
- Quando o comprometimento é liberado?
- Como tratar pedidos que mudam de status no mesmo instante da rejeição?
- O próprio atendimento rejeitado participa do cálculo?
- Como evitar contar duas vezes pedidos que compartilham o mesmo item de estoque?
Fichas técnicas

A tabela product_recipes parece ser tratada como se a ficha técnica atual representasse qualquer momento histórico.

Isso é uma suposição perigosa.

Se a composição de um produto mudar durante o ano, a ficha atual não necessariamente representa o consumo de ingredientes de um pedido antigo.

O modelo precisa definir se as fichas são imutáveis durante o histórico ou se será necessária uma reconstrução temporal das suas versões.

Unidades de medida

product_recipes.quantity e stock_items.unit não são suficientes para inferir compatibilidade de unidades.

É necessário especificar conversões, precisão e o tratamento de unidades incompatíveis.

Item faltante

Um produto pode ter vários ingredientes insuficientes simultaneamente. O PRD não determina se G3 deve produzir:
- Todos os itens insuficientes.
- Apenas o primeiro.
- O item mais crítico.
- Uma escolha baseada em prioridade.
Isso altera a cardinalidade da Gold.

Reposição

A regra RN-40 também precisa especificar:
- Quais valores de movement_type representam reposição.
- Se reposição parcial conta.
- Se uma devolução conta como reposição.
- O que acontece quando não existe reposição posterior.
- Como tratar reposições com o mesmo timestamp da rejeição.
O resultado sem reposição deveria ser claramente distinguido de zero minutos ou dado ausente.
Texto colado(1).txt
Texto colado(1).txt
2.2. RN-34 — A cascata possui ambiguidades de cardinalidade
US18 e US19.

A regra diz que other_restaurant_dropped herda a causa do outro atendimento do mesmo pedido.

Mas considere um pedido com três atendimentos:
Atendimento	Resultado
A	Rejeitado por falta de estoque
B	other_restaurant_dropped
C	Rejeitado por atraso

Qual causa B herda?

O PRD não esclarece:
- Qual atendimento é considerado o causador.
- O que acontece quando existem múltiplos candidatos.
- O que acontece quando todos os outros atendimentos foram cancelados.
- O que acontece quando nenhum outro atendimento possui causa válida.
- Qual regra prevalece quando uma cascata e uma falha de entrega coexistem.
A regra também precisa impedir ciclos de dependência, ainda que o modelo atual normalmente não os produza.

Recomendação: transformar RN-34 em uma árvore de decisão com precedência explícita e exemplos de pedidos com dois, três e múltiplos atendimentos.
2.3. Reconstrução temporal e horário de Brasília
US20–22 e seção 217–229.

O documento mistura três conceitos temporais:
1. Momento de alteração na fonte.
2. Momento de ingestão pelo Airbyte.
3. Momento de ocorrência do evento de negócio.
Eles não são intercambiáveis.

A situação é especialmente delicada porque a implementação prevê TIMESTAMP_NTZ e afirma que os valores já representam horário de Brasília.

Entretanto, o serverless do Azure Databricks utiliza Etc/UTC como fuso padrão da sessão. É necessário configurar explicitamente spark.sql.session.timeZone quando se deseja outro fuso. 
Microsoft Learn


O PRD precisa declarar como cada campo é interpretado e convertido.

Eu manteria o instante de origem em UTC e faria a conversão para America/Sao_Paulo na regra de negócio, ou documentaria rigorosamente quais colunas já são horários locais sem fuso.

Além disso, as janelas precisam de regras para:
- Intervalos que atravessam meia-noite.
- Horários exatamente iguais ao início ou fim.
- Duas janelas sobrepostas.
- Horários de fechamento e reabertura.
- Perfil inexistente.
Sem essas definições, A5 pode divergir mesmo com os mesmos dados.
2.4. Segurança — A Silver pode estar correta, mas a arquitetura continua permitindo acesso aos dados excluídos
US14, US36, T2 e módulos de infraestrutura.

A T2 realmente exclui customer_id de orders e endereço/coordenadas de deliveries na Silver.

Isso responde parcialmente à pergunta F.

Mas a situação real é:
Camada	customer_id	Endereço/coordenadas
Landing	Permanece nos registros originais	Permanece nos registros originais
Bronze	Permanece	Permanece
Silver	Excluído de orders	Excluído de deliveries
Gold	Não previsto diretamente	Não previsto diretamente

O problema é que o PRD não especifica as permissões que impedem consumidores e agentes de consultar Bronze.

A identidade gerenciada e a external location não estabelecem automaticamente a política de acesso desejada. O Unity Catalog exige concessões de privilégios para controlar quais usuários e grupos podem utilizar os caminhos e objetos. 
Microsoft Learn+1


Também existe um caminho indireto:

restaurant_order_id → Bronze → orders.customer_id.

Ou seja, retirar customer_id da Silver não elimina a possibilidade de associação quando alguém tem acesso às duas camadas.

Outros campos precisam de inspeção: actor, reason, end_reason e failure_reason.

Se algum deles contiver texto livre ou identificadores de pessoas, também pode haver vazamento.

Como todos os dados são sintéticos, o risco de privacidade real é reduzido. Isso, porém, não valida a arquitetura de segurança que o PRD pretende demonstrar.

Falta definir:
- Bronze acessível exclusivamente ao pipeline e ao operador.
- Consumidores com acesso somente à Silver/Gold.
- Ausência de permissões excessivas na external location.
- Separação e controle de acesso aos caminhos de reference/.
- Verificação de que logs, evidências e exemplos não carreguem dados identificáveis.
- Política de tratamento para SAS do Airbyte, incluindo escopo, validade e armazenamento local.
2.5. A referência congelada não possui contrato de consistência de origem
A seção 203–206 determina que cada consulta execute em transação somente leitura.

Isso não garante que todas as consultas da referência observem exatamente o mesmo snapshot do PostgreSQL.

No isolamento padrão READ COMMITTED, duas consultas dentro de uma mesma transação podem observar snapshots diferentes.

O documento precisa definir a estratégia de consistência: por exemplo, uma transação REPEATABLE READ, READ ONLY para toda a geração da referência.

Também precisa guardar:
- cutoff_ts.
- Identificação do snapshot de origem.
- Versão/hash das consultas.
- Hash dos arquivos exportados.
- Identificação das sincronizações que produziram a landing.
- Versão do código e das regras utilizadas.
Sem isso, o termo "referência congelada" pode significar apenas arquivos congelados de uma execução cuja consistência temporal não foi comprovada.
2.6. O PRD não define suficientemente a recuperação de falhas
A seção de implementação explica como iniciar o pipeline, mas não o que fazer quando uma execução falha parcialmente.

Faltam procedimentos para:
- Falha durante a leitura de JSONL.
- Arquivo incompleto ou malformado.
- Falha durante a Silver depois da Bronze concluída.
- Reset de checkpoint.
- Reexecução de um pipeline após alteração de código.
- Mudança do schema de uma stream.
- Reprocessamento de uma tabela sem afetar as demais.
- Falha da tarefa de conferências depois da Gold atualizada.
O problema não é ter uma arquitetura complexa. É que A9 exige reprodutibilidade enquanto o mecanismo de recuperação e reprocessamento não está descrito.

3. Alternativas mais simples ou mais robustas que não foram consideradas
3.1. Separar referência de implementação e referência de verdade
Não é necessário abandonar a referência congelada.

Eu dividiria seu papel em dois:

Referência de reconciliação

Calculada localmente e enviada ao ADLS. Serve para comparar as saídas do Databricks com os resultados obtidos diretamente na origem.

Casos de referência independentes

Pequeno conjunto de exemplos com resultados determinados independentemente, especialmente para:
- Cascata RN-34.
- Reconstrução de estoque G3.
- Status em instantes específicos.
- Janelas de funcionamento.
- Classificação de causas.
- Limites estatísticos.
Para os casos de negócio, os resultados esperados deveriam ser definidos sem reutilizar a transformação que está sendo validada.

Isso evita criar uma segunda implementação extensa de todo o pipeline e, ao mesmo tempo, reduz o risco de erro compartilhado.
3.2. Não utilizar a aproximação normal como árbitro estatístico
A aproximação normal pode permanecer como indicador exploratório, caso exista uma razão para priorizar simplicidade.

Mas não deveria ser apresentada como garantia de 99,9% para todos os restaurantes.

Minha preferência seria:
1. Definir a hipótese nula.
2. Calcular o teste binomial unilateral exato.
3. Aplicar correção para múltiplas comparações.
4. Armazenar a probabilidade calculada e o resultado do teste.
5. Manter a ausência de restaurantes sinalizados como resultado válido.
Isso também permite que a referência calcule o resultado por um método diferente daquele utilizado pela Gold.
3.3. Separar eventos históricos de estado atual
A utilização de APPLY CHANGES/AUTO CDC como mecanismo único para todos os conjuntos pode ser inadequada.

Eu distinguiria:
Tipo de dado	Comportamento desejado
Cadastro atual de restaurantes	Estado atual, com upsert
Perfil de funcionamento	Estado atual ou histórico versionado
Transições de status	Histórico imutável de eventos
Movimentações de estoque	Histórico imutável de eventos
Fichas técnicas	Estado atual ou histórico temporal, conforme o simulador

A diferença importa porque um DELETE de cadastro pode ser aceitável, enquanto um DELETE de movimentação histórica pode invalidar a reconstrução de estoque.

Para os conjuntos históricos, uma tabela de eventos append-only ou SCD Type 2 pode ser mais apropriada.

A documentação do AUTO CDC INTO oferece suporte às estratégias SCD Type 1, Type 2 e bitemporal. 
Microsoft Learn+1

3.4. Fazer uma prova vertical menor, mas representativa
A restrição de não validar código antes da conta está mantida.

Não estou propondo executar Spark localmente.

Estou propondo que a primeira prova na conta não seja apenas uma demonstração genérica de disponibilidade do serverless.

Ela deveria demonstrar uma fatia real do caminho:

ADLS JSONL → Bronze → Silver com CDC → Gold mínima → Job → conferência

Com um conjunto representativo de dados e pelo menos:
- Um registro inicial.
- Uma atualização.
- Uma duplicação de evento.
- Uma exclusão.
- Um valor monetário decimal.
- Um timestamp.
- Uma chave composta.
Isso fornece evidência de compatibilidade arquitetural, em vez de demonstrar apenas que um notebook executa.
3.5. Simplificar a governança do contrato
O ODCS da Silver é útil, mas C1 não deveria ser apenas uma comparação de colunas.

Uma alternativa é estabelecer duas verificações:
- Estrutural: nome, tipo, precisão, escala, nulabilidade e chave.
- Semântica: descrição, classificação, regras de qualidade e compatibilidade com o consumidor Gold.
Isso evita que um contrato formalmente igual, mas semanticamente incompleto, seja considerado aprovado.


4. Riscos concretos que o PRD ignora ou subestima
4.1. US2 — Meio dia de prova não valida a viabilidade econômica
A prova de serverless pode confirmar que os componentes funcionam. Não necessariamente confirma que o projeto inteiro cabe em US$ 25.

A estimativa por amostragem precisa considerar pelo menos:
- Leitura de todas as 11 streams.
- Escrita e materialização da Bronze.
- Deduplicação e CDC na Silver.
- Joins e reconstruções temporais da Gold.
- Conferências A1–A9.
- Segunda execução exigida por A9.
- Eventuais atualizações, retries e reprocessamentos.
Além disso, existem compute de pipeline, compute de Job e SQL warehouse. Não são necessariamente a mesma unidade operacional ou o mesmo perfil de consumo.

O documento apresenta preços por DBU, mas não fornece uma estimativa de quantidade de DBUs nem um limite de consumo por etapa.

A recomendação de medir uma amostra é correta, mas precisa definir como a amostra representa o processamento integral.
4.2. D4 — O prazo de 30 dias está excessivamente dependente de uma primeira execução bem-sucedida
O plano possui uma sequência bastante arriscada:
1. Abrir a conta.
2. Provar serverless.
3. Criar infraestrutura.
4. Executar sincronização.
5. Desenvolver Bronze.
6. Desenvolver Silver.
7. Desenvolver Gold.
8. Desenvolver conferências.
9. Corrigir divergências.
10. Entregar o veredito.
11. Destruir recursos.
Tudo isso sem executar previamente o código Databricks.

A restrição é fixa, portanto não proponho adicionar testes locais de Spark.

O problema é a ausência de contingência temporal.

Por exemplo, imagine que a primeira implementação da Silver descubra que o cursor do Mongo não é interpretado como esperado. Isso pode exigir alterações na Bronze, no contrato ODCS, nas transformações e nas conferências.

O cronograma não possui uma reserva explícita para esse tipo de descoberta.

Sugestão: estabelecer um ponto de decisão após a prova vertical. Se a leitura, CDC e escrita de uma fatia representativa não funcionarem, interromper o desenvolvimento e reavaliar o escopo técnico antes de consumir mais crédito.
4.3. A ingestão MongoDB possui um risco operacional adicional
A documentação do Airbyte informa que o CDC do MongoDB utiliza change streams baseados no oplog, cujo histórico possui retenção limitada.

Quando a posição salva deixa de existir no oplog, o sync pode falhar ou reiniciar conforme a configuração escolhida. 
Airbyte Docs+1


Como o projeto utiliza sincronização manual, isso precisa ser considerado.

O relatório da prova local deveria registrar:
- Tempo necessário para o snapshot inicial.
- Volume do oplog.
- Comportamento após interrupção.
- Comportamento após expiração da posição salva.
- Tratamento de DELETE.
- Estrutura efetiva do JSONL.
Não basta comprovar que o conector consegue fazer uma primeira sincronização.
4.4. A retenção da landing não possui política de segurança nem custo documentado
O PRD determina que a landing inteira permaneça até o final do projeto.

Isso tem duas consequências:

Segurança: endereço, coordenadas e identificadores continuam armazenados, mesmo quando não chegam à Silver.

Custo: o armazenamento continua existindo independentemente da destruição dos recursos de compute.

O custo de storage não está incluído explicitamente na projeção de US$ 25.

A proposta precisa estabelecer se o valor inclui somente Databricks ou toda a infraestrutura específica do Lakehouse.
4.5. O teardown não cobre todos os resíduos possíveis
A US9 fala em destruir o workspace no final do build.

Mas os recursos necessários não se limitam ao workspace:
- Access Connector.
- Storage Credential no Unity Catalog.
- External Location.
- Recursos de metastore eventualmente criados.
- SQL warehouse.
- Pipeline.
- Job.
- Budget.
- Eventuais configurações de identidade e permissões no ADLS.
Alguns desses recursos podem ter ciclo de vida independente do workspace.

Também existe a questão da landing e referência, que não devem ser removidas porque pertencem a uma arquitetura compartilhada.

Falta um inventário explícito de recursos pertencentes ao Lakehouse e dos recursos compartilhados que não podem ser destruídos.
4.6. Segurança por exclusão de colunas não é segurança por controle de acesso
Este risco merece destaque separado porque o projeto pretende demonstrar governança com Unity Catalog.

A separação Bronze/Silver/Gold só entrega o benefício de segurança esperado se os privilégios forem implementados e testados.

Caso o consumidor tenha acesso amplo à external location ou à Bronze, a exclusão de customer_id da Silver oferece pouca proteção efetiva.

Também não existe critério que verifique vazamentos por joins ou campos alternativos.

5. Critérios de aceite que não são realmente testáveis e user stories sem critério correspondente
5.1. Análise individual de A1–A9 e C1
Critério	Problema identificado	O que falta testar
A1	Confere chaves, não necessariamente a integridade dos registros.	Campos obrigatórios, cardinalidade e completude de G1.
A2	R$ 0,00 é mensurável, mas depende de escala e arredondamento definidos.	Precisão, escala, overflow e totais por dimensão.
A3	Ausência de causa não significa causa correta. Uma amostra de cascata é insuficiente.	Correção do mapeamento em todas as perdas e todas as cascatas.
A4	A igualdade de somas pode ocorrer mesmo com classificações incorretas que se compensam.	Exclusividade e exaustividade das categorias, por atendimento.
A5	Contradiz a US22 quanto a sem janela.	Separar janela ausente de erro de cálculo e validar a fonte Mongo.
A6	Confere implementação da fórmula, não validade estatística.	Testes independentes da hipótese nula e das múltiplas comparações.
A7	Compara item faltante, mas não necessariamente a reconstrução do estoque.	Saldo, comprometido, quantidade requerida e próxima reposição.
A8	Uma amostra fixa não comprova reconstrução em qualquer instante.	Casos-limite, transições simultâneas, sequência e limites temporais.
A9	Hash não está definido de forma canônica.	Ordenação, representação de valores, nulos, timestamps e exclusão de metadados voláteis.
C1	Igualdade estrutural do esquema não valida todo o ODCS.	Tipos, nulabilidade, qualidade, descrições, classificação e SLA.

Texto colado(1).txt
Alguns pontos merecem tratamento específico.

A3: contar perdas sem causa igual a zero não prova que a causa atribuída está correta. Seria possível classificar todas as perdas com uma causa válida, porém incorreta.

A4: duas classificações equivocadas podem produzir uma soma correta. A validação deve acontecer por registro, além da reconciliação agregada.

A5: existe uma contradição entre duas histórias:
- US22 solicita que sem janela fique visível quando não existir perfil.
- A5 considera qualquer sem janela uma falha.
Essas condições não podem ser consideradas simultaneamente satisfatórias sem uma regra adicional.

Minha proposta é aceitar sem janela como resultado válido, mas medir sua incidência separadamente. A5 deve falhar quando uma janela existente tiver sido calculada incorretamente, não simplesmente porque o perfil não existe.

A7: mesmo que o item identificado coincida com a referência, o saldo disponível pode estar errado. Por exemplo, o item pode ser o correto por coincidência, apesar de o comprometido ter sido calculado incorretamente.

A9: o hash precisa ser definido sobre uma representação canônica das linhas. Caso contrário, diferenças de ordenação ou serialização podem produzir resultados diferentes sem alterações reais nos dados.
5.2. User stories sem critérios de aceite correspondentes
O problema não é a ausência de uma tabela específica para cada história. É a ausência de condições observáveis que determinem quando as histórias estão concluídas.

Identifiquei estas lacunas:
User stories	O que falta
US1–US3	Verificação de que nada foi provisionado prematuramente, prova mínima do serverless e comportamento do fallback.
US4	Evidência de aprovação explícita após apresentação do plan e estimativa.
US5	Teste de criação dos alertas e distinção entre monitoramento e limite efetivo.
US6–US8	Testes que comprovem que o agente não dispara operações proibidas nem altera o PRD.
US9	Inventário de recursos antes e depois do teardown.
US10	Testes de snapshot, update, delete e retomada do MongoDB.
US11–US12	Verificação dos 11 conjuntos e do contrato CDC efetivamente produzido.
US13	Testes de precisão decimal com valores representativos e extremos.
US14–US15	Verificação de ausência de colunas e de acesso indevido, inclusive ao Oracle.
US17–US19	Cobertura completa das regras de causa, cascata e falha de entrega.
US20–US22	Testes temporais com sequências, limites de janela e ausência de perfil.
US23	Verificação de preservação dos nulos e das contagens de avisos.
US27	Critério para tempo até reposição, além da identificação do item.
US28	Verificação de existência e cobertura dos comentários de catálogo.
US29	Verificação de que causas sorteadas sem culpado não recebem atribuição indevida de responsabilidade.
US30	Testes que confirmem quais expectativas bloqueiam e quais apenas alertam.
US34–US35	Validação do veredito contra a evidência e do contrato completo, não apenas do schema.
US36–US37	Teste de permissões, varredura de evidências e detecção de segredos no Git.

Texto colado(1).txt
5.3. Um problema específico na definição de C1
C1 diz:
esquema da Silver real = ODCS.

Mas a especificação ODCS descrita na seção 207–209 contém mais informações que o esquema:
- Qualidade.
- SLA.
- Classificação.
- Consumidores.
- Descrição de campos.
Se C1 verificar somente as colunas, será possível aprovar um contrato cujo tipo esteja correto, mas cuja nulabilidade ou regra de qualidade esteja incompatível.

Eu dividiria C1 em:
Subcritério	Verificação
C1.1	Nome e quantidade de colunas
C1.2	Tipo e precisão
C1.3	Nulabilidade
C1.4	Chaves e restrições
C1.5	Regras de qualidade
C1.6	Descrições e classificação


Os 5 problemas que mais mudariam o PRD
1. Viabilidade real da conta e controle de custos
Crítico

A assinatura gratuita, a elegibilidade do Databricks, a edição ADVANCED, a ordem de provisionamento e o budget precisam ser reconciliados. Hoje existe possibilidade de bloqueio antes mesmo do início da implementação, além de ausência de teto mecânico.

2. Independência da referência congelada
Crítico

A1–A9 podem demonstrar equivalência entre duas implementações com erros compartilhados. A6 é o exemplo mais evidente; A5 sequer possui referência independente claramente definida para os dados MongoDB.

3. Reconstrução de estoque e RN-34

G3 ainda não tem especificação suficiente para implementação determinística. Falta definir saldo inicial, movimentos, comprometimento, versionamento de fichas técnicas, multiplicidade de itens faltantes e regras de reposição. A cascata também precisa de precedência para múltiplos atendimentos.


4. Validade estatística do G2

O limite de 99,9% individual não representa 99,9% global para 235 restaurantes. A aproximação normal, o p estimado e a ausência de correção para múltiplas comparações comprometem a interpretação dos resultados.


5. Contrato temporal e CDC

O PRD ainda não resolve integralmente sequência de eventos, DELETE, snapshots, cutoff, histórico de perfis e conversão de timestamps. Esses problemas podem comprometer G1, G3 e A5 mesmo que a arquitetura Bronze/Silver/Gold esteja funcionando.


Minha recomendação como revisor adversarial: não considero o PRD pronto para ser congelado como especificação de implementação. Eu manteria as decisões arquiteturais fixas, mas exigiria resolver primeiro os itens 1, 2 e 3. São os que podem tornar o projeto inviável economicamente, invalidar seu mecanismo de verificação ou produzir uma Gold tecnicamente executável, mas sem resultado de negócio confiável.