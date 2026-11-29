-- 002_ctl_tables.sql
-- Pergunta que responde: "em que ponto está cada arquivo de cada lote?"
-- Chave de controle = lote x tabela x arquivo (o Airbyte grava uma pasta por stream).
-- Estados: descoberto, carregando, carregado, rejeitado, aplicado, falhou. O arquivo só vira `aplicado`
-- depois do dw (ver ctl.sp_set_state). No Synapse as chaves não são impostas (NOT ENFORCED): a unicidade e as
-- transições são garantidas pelos procedures de 003_ctl_procedures.sql. Concorrência 1 no ADF (US 53).
-- Idempotente: só cria o que não existe e nunca apaga dado.

IF OBJECT_ID('ctl.state_transition', 'U') IS NULL
CREATE TABLE ctl.state_transition
(
    from_state VARCHAR(16) NOT NULL,
    to_state   VARCHAR(16) NOT NULL,
    CONSTRAINT pk_state_transition PRIMARY KEY NONCLUSTERED (from_state, to_state) NOT ENFORCED
)
WITH (DISTRIBUTION = REPLICATE, HEAP);
GO

IF OBJECT_ID('ctl.load_file', 'U') IS NULL
CREATE TABLE ctl.load_file
(
    batch_id      VARCHAR(64)   NOT NULL,
    table_name    VARCHAR(128)  NOT NULL,
    file_name     VARCHAR(400)  NOT NULL,
    state         VARCHAR(16)   NOT NULL,
    rows_loaded   BIGINT        NULL,
    rows_rejected BIGINT        NULL,
    amount_sum    DECIMAL(38,2) NULL,
    error_message NVARCHAR(2000) NULL,
    discovered_at DATETIME2(3)  NOT NULL,
    updated_at    DATETIME2(3)  NOT NULL,
    CONSTRAINT pk_load_file PRIMARY KEY NONCLUSTERED (batch_id, table_name, file_name) NOT ENFORCED
)
WITH (DISTRIBUTION = ROUND_ROBIN, HEAP);
GO

IF OBJECT_ID('ctl.load_file_log', 'U') IS NULL
CREATE TABLE ctl.load_file_log
(
    log_id        BIGINT IDENTITY(1, 1) NOT NULL,
    batch_id      VARCHAR(64)   NOT NULL,
    table_name    VARCHAR(128)  NOT NULL,
    file_name     VARCHAR(400)  NOT NULL,
    from_state    VARCHAR(16)   NULL,
    to_state      VARCHAR(16)   NOT NULL,
    changed_at    DATETIME2(3)  NOT NULL,
    error_message NVARCHAR(2000) NULL
)
WITH (DISTRIBUTION = ROUND_ROBIN, HEAP);
GO

-- Transições permitidas (semeadas sem duplicar). `falhou` e `rejeitado` voltam a `carregando` para o reprocesso.
INSERT INTO ctl.state_transition (from_state, to_state)
SELECT v.from_state, v.to_state
FROM (
    SELECT 'descoberto' AS from_state, 'carregando' AS to_state
    UNION ALL SELECT 'descoberto', 'falhou'
    UNION ALL SELECT 'carregando', 'carregado'
    UNION ALL SELECT 'carregando', 'falhou'
    UNION ALL SELECT 'carregado', 'aplicado'
    UNION ALL SELECT 'carregado', 'rejeitado'
    UNION ALL SELECT 'carregado', 'falhou'
    UNION ALL SELECT 'falhou', 'carregando'
    UNION ALL SELECT 'rejeitado', 'carregando'
) AS v
WHERE NOT EXISTS (
    SELECT 1 FROM ctl.state_transition AS t
    WHERE t.from_state = v.from_state AND t.to_state = v.to_state
);
GO
