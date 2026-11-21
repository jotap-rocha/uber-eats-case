---
name: azure-warehouse-encerrar-sessao
description: Procedimento de fim de sessão do Warehouse da Azure (azure-warehouse) com recurso pago possivelmente ligado. Confere o estado do pool do Synapse, do ADF e do budget, lista o que está rodando, registra o estado e PERGUNTA ao usuário se pausa ou destrói, sem nunca agir em silêncio. Use no fim de toda sessão em que houve conta Azure, pool, ADF ou apply, quando o usuário disser "vou encerrar", "fim da sessão", "terminei por hoje", "tem algo ligado?", ou ao fechar o projeto (checklist de encerramento).
---

# Encerrar sessão do Warehouse Azure

Responde: **"o que ficou ligado, quanto custa e o que o usuário decide fazer com isso?"**
Cobre as US 9, 70, 71 e 77 do PRD (`.claude/projetos/azure-warehouse/02-prd.md`).

## Regras que este procedimento não quebra

- O agente **só lê**. Ligar o pool e disparar o ADF são bloqueados pelo hook; pausar pede "ok" do usuário.
- `terraform destroy` e pausa **nunca** são automáticos. Pergunte sempre, mesmo que tudo pareça pausado.
- O pool **nunca é apagado** durante o projeto (a free account pode não permitir recriá-lo).
- Nada de segredo, ID real de assinatura nem registro cru nas saídas: use placeholders e contagens.

## Passos

1. **Estado do pool** (leitura): `az synapse sql pool show` do pool do ambiente e leia o `status`
   (`Online`/`Paused`/`Pausing`/`Resuming`). `Online` fora de uma carga em andamento é problema.
2. **Último pipeline do ADF** (leitura): `az datafactory pipeline-run query-by-factory` (ou o portal) e confira
   se a última execução terminou e se o `Until Paused` confirmou. Execução ainda em andamento: avise e pare.
3. **O que mais cobra** (leitura): conferir ADLS e o budget. Lembrar que os alertas têm 8 a 24 h de atraso e
   que o pool cobra por **hora ativa** (ligar por minutos paga a hora cheia).
4. **Registrar** o estado encontrado (pool, ADF, hora, ambiente) em `evidencias/` da task em andamento ou no
   `STATUS.md`, sem segredo.
5. **Listar ao usuário**, em uma tabela curta, o que está rodando e o custo por hora estimado.
6. **Perguntar** (`AskUserQuestion`): pausar, destruir, ou deixar ligado de propósito. Recomendar **pausar**
   quando o pool estiver `Online` sem carga. Executar a pausa **só** depois do "ok" e mostrar o comando.
   Se o ADF falhou ou foi cancelado e deixou o pool ligado, o comando de pausa de emergência está em `azure/docs/PAUSA_DE_EMERGENCIA.md` (executado só pelo usuário). Para registrar o estado sem IDs, use `python -m warehouse_tools.pool_state` (somente leitura).
7. **Reverificar** o estado após a ação do usuário (`Paused`) e registrar.

## Checklist de encerramento do projeto (US 77, só no fim)

- [ ] Pool `Paused` (e o usuário decidiu o destino dele)
- [ ] SAS do Airbyte revogado
- [ ] Slot e publicação do Postgres removidos (cada remoção com "ok" na hora)
- [ ] Landing removida (só no fim; durante o projeto ela é mantida inteira)
- [ ] Destino do state remoto e das evidências decidido
- [ ] Custo medido por resource group, com o método de atribuição e o aviso de atraso de até 24 h
- [ ] Gasto do Warehouse ≤ US$ 20 e reserva de 25% do crédito intocada
- [ ] Nenhum recurso pago esquecido
- [ ] Levar a ADR 014 à main e avisar o usuário de que ele deve voltar à janela do regeracao-f5
      (ver `.claude/projetos/azure-warehouse/PENDENCIA-REGERACAO.md`; o `regeracao-f5` está pausado nas tasks 17 a 20)

> Este último item também entra no checklist de encerramento dos projetos `azure-lakehouse` e `azure-kappa`
> quando forem abertos.

## Saída

Uma mensagem curta: estado de cada recurso, custo/hora, a pergunta ao usuário e, depois da resposta, o estado final
verificado. Nunca diga "tudo pausado" sem ter lido o estado.
