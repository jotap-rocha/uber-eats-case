# Pausa de emergência do pool do Synapse

**Quem executa: o usuário.** O agente nunca liga nem pausa o pool por conta própria (o hook de políticas bloqueia o
resume e pede o seu "ok" para a pausa). Esta página existe para o caso em que o ADF **não** pausou o pool:
cancelamento manual do pipeline, timeout do pipeline ou falha da própria atividade de pausa (US 71).

O pool dedicado cobra **por hora ativa**; ligado por minutos, paga a hora cheia (DW100c: cerca de US$ 1,20/h em
`eastus2`, a reconfirmar antes do `apply`). Pause assim que perceber.

## 1. Pausar

Substitua os valores entre `< >` pelos do seu ambiente (não cole IDs reais em documento versionado):

```bash
az synapse sql pool pause --name <pool> --workspace-name <workspace> --resource-group <resource-group>
```

A pausa é assíncrona. Aguarde o estado final antes de considerar resolvido.

## 2. Confirmar que ficou `Paused`

```bash
az synapse sql pool show --name <pool> --workspace-name <workspace> --resource-group <resource-group> --query status --output tsv
```

Esperado: `Paused`. Se vier `Pausing`, repita em instantes; se vier `Online`, repita o comando do passo 1.

Para registrar a evidência sem IDs (checagem de fim de sessão), use o utilitário somente leitura:

```bash
# na raiz do repositório (o pacote fica em azure/src)
PYTHONPATH=azure/src python -m warehouse_tools.pool_state --env dsv --workspace <workspace> --pool <pool> --resource-group <resource-group>
```

No PowerShell: `$env:PYTHONPATH = "azure/src"` antes do mesmo comando `python -m ...`.

Ele imprime só estado, ambiente, hora e `needs_attention`; sai com código 1 se o pool estiver ligado fora de uma
carga ou em estado incerto (inclusive quando o `az` falha, sem login ou sem o pool: nesse caso o estado é
`Unknown` e nenhum nome de recurso é impresso).

## 3. Quando o ADF não consegue pausar

- O resume de um DW100c leva alguns minutos. Se a carga falhou **durante** a subida (pool em `Resuming`), a pausa do ADF
  pode ser recusada: o pipeline termina FALHO (`FalhaPausa`) com o pool ligado. A pausa do ADF tem 3 tentativas (60 s), mas
  se ainda assim falhar, pause à mão (passo 1) assim que o estado sair de `Resuming`.

## 4. Depois

- O ADF só é a pausa automática no fim de uma carga que **você** disparou. Cancelamento e timeout ficam por sua conta.
- O budget tem alertas, mas com 8 a 24 horas de atraso: a proteção real é esta pausa e a checagem de fim de sessão
  (skill `azure-warehouse-encerrar-sessao`).
- O pool nunca é apagado durante o projeto, só pausado.
