-- 004_stg_tables.sql
-- Pergunta que responde: "onde o JSONL do Airbyte pousa e como cada tabela de origem é descrita?"
-- `stg` em HEAP com ROUND_ROBIN (carga rápida; NVARCHAR(MAX) não cabe em columnstore). Tudo em UTC.
--   stg.raw_line  = destino do COPY INTO: uma linha de texto por linha do arquivo (um arquivo por vez).
--   stg.event     = uma linha por evento, já com o contrato canônico cdc_* e o documento `_airbyte_data`.
--   stg.rejected  = linhas que não viraram evento (JSON quebrado, PK nula, cdc inválido), com o motivo.
--   ctl.table_contract / ctl.table_column = o que se espera de cada tabela (colunas, tipo JSON, PK, valor monetário).
-- Nome de tabela no contrato e no ctl = `<source_system>.<stream>` (ex.: postgres-ubereats.cities), porque
-- `cities` (Postgres) e `CITIES` (Oracle) são o mesmo nome na collation padrão.
-- stg.rejected.raw_json guarda a linha inteira rejeitada (em customers/drivers isso é dado de pessoa, sintético):
-- a tabela nunca é impressa nem sai em relatório; só `rows_rejected` (contagem) sai.
-- Idempotente: só cria o que não existe e nunca apaga dado.

IF OBJECT_ID('stg.raw_line', 'U') IS NULL
CREATE TABLE stg.raw_line
(
    raw_json NVARCHAR(MAX) NOT NULL
)
WITH (DISTRIBUTION = ROUND_ROBIN, HEAP);
GO

IF OBJECT_ID('stg.event', 'U') IS NULL
CREATE TABLE stg.event
(
    batch_id          VARCHAR(64)    NOT NULL,
    table_name        VARCHAR(128)   NOT NULL,
    file_name         VARCHAR(400)   NOT NULL,
    cdc_source_system VARCHAR(32)    NOT NULL,
    cdc_operation     CHAR(1)        NOT NULL,
    cdc_commit_ts     DATETIME2(6)   NOT NULL,
    cdc_sequence      DECIMAL(20, 0) NOT NULL,
    pk_value          NVARCHAR(400)  NOT NULL,
    payload           NVARCHAR(MAX)  NOT NULL,
    loaded_at         DATETIME2(3)   NOT NULL
)
WITH (DISTRIBUTION = ROUND_ROBIN, HEAP);
GO

IF OBJECT_ID('stg.rejected', 'U') IS NULL
CREATE TABLE stg.rejected
(
    batch_id    VARCHAR(64)   NOT NULL,
    table_name  VARCHAR(128)  NOT NULL,
    file_name   VARCHAR(400)  NOT NULL,
    reason      VARCHAR(32)   NOT NULL,
    raw_json    NVARCHAR(MAX) NOT NULL,
    rejected_at DATETIME2(3)  NOT NULL
)
WITH (DISTRIBUTION = ROUND_ROBIN, HEAP);
GO

IF OBJECT_ID('ctl.table_contract', 'U') IS NULL
CREATE TABLE ctl.table_contract
(
    table_name    VARCHAR(128) NOT NULL,
    amount_column VARCHAR(128) NULL,
    CONSTRAINT pk_table_contract PRIMARY KEY NONCLUSTERED (table_name) NOT ENFORCED
)
WITH (DISTRIBUTION = REPLICATE, HEAP);
GO

-- json_type: o tipo JSON esperado do valor (string, number, bool); `null` é sempre aceito.
-- pk_order: posição da coluna na chave primária (NULL = não é PK).
IF OBJECT_ID('ctl.table_column', 'U') IS NULL
CREATE TABLE ctl.table_column
(
    table_name  VARCHAR(128) NOT NULL,
    column_name VARCHAR(128) NOT NULL,
    json_type   VARCHAR(8)   NOT NULL,
    pk_order    TINYINT      NULL,
    CONSTRAINT pk_table_column PRIMARY KEY NONCLUSTERED (table_name, column_name) NOT ENFORCED
)
WITH (DISTRIBUTION = REPLICATE, HEAP);
GO
