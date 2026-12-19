# Gate de abertura da conta Confluent Cloud (task 07 — `azure-kappa`)

**Status:** montado em 2026-12-19; **Etapa B pausada** (conta `confluent.io` ainda fechada, por decisão do usuário).  
**Fonte legível por máquina:** [`azure/kappa/gate/checklist.yaml`](../kappa/gate/checklist.yaml).  
**Testes:** `azure/kappa/tests/test_confluent_gate.py`.

## 1. Estado do Checklist

| Categoria | Itens | Estado |
|---|---|---|
| **Código sem conta (Etapa A)** | Tasks 01 a 06 (harness/freios, Avro, Terraform, Debezium 2 estágios, Flink SQL, matriz/referência) | **6/6 marcados (verdes)** |
| **Dependência externa (`regeracao-f5`)** | 2 cenários de falha dirigidos no simulador + `shm_size` do `postgres-ubereats` | aberto |
| **Decisões do usuário** | Região (`brazilsouth`/`eastus`), `max_cfu`, protocolo FinOps Dia 25, decisão de abrir trial em `confluent.io` | abertos |

## 2. Estimativa de Consumo no Trial Independente (US$ 400 / 30 dias)

- **Conta:** criada diretamente em `confluent.io` (**nunca** via Azure Marketplace — termos do Azure Free Account proíbem Marketplace). Não disputa crédito nem relógio com o `azure-warehouse`.
- **Kafka Cluster Basic (Azure):** 1º eCKU gratuito; ingress/egress ~US$ 0,05/GB; storage US$ 0,08/GB-mês pós-replicação (3×) → < US$ 2 para POC.
- **Stream Governance Essentials (Schema Registry):** gratuito até 100 schemas → US$ 0.
- **Apache Flink Serverless (`max_cfu = 5`):** ~US$ 0,21/CFU-hora; ~25–30 h de sessões ativas com `STOP` ao fim de cada sessão → ~US$ 26–32.
- **Managed Connectors:** **US$ 0** (proibidos; usamos Debezium Server local).
- **Total estimado:** **~US$ 35** (menos de 10% do trial de US$ 400).
- **Trava obrigatória:** coletar evidências e rodar `terraform destroy` (com confirmação) **até o Dia 25**.

## 3. Decisão de abertura da conta Confluent

_Pendente — Etapa B pausada até o usuário decidir iniciar a execução da arquitetura Kappa._
