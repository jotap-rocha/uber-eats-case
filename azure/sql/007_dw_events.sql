-- 007_dw_events.sql
-- Pergunta que responde: "como o dw recebe o evento uma única vez, mesmo com reentrega, fora de ordem e falha no meio?"
-- O dw nunca lê o formato do Airbyte: lê só a stg.event (contrato canônico cdc_*). Este script cria o LEDGER de
-- eventos (a base das dimensões SCD2 e dos fatos da task 15) e as procedures que o alimentam.
--
--   dw.event_ledger        = um registro por evento, chave determinística (fonte + tabela + PK + cdc_sequence).
--   dw.v_event_version     = marca `is_new_version`: 1 só quando o hash dos atributos de negócio mudou em relação à
--                            versão anterior da mesma PK (um UPDATED_AT mexido sem mudança de atributo não abre versão).
--   dw.v_current_state     = a versão mais nova de cada PK (maior cdc_sequence), sem as apagadas.
--   ctl.batch_expected_table = streams que o orquestrador declarou para o lote (ver "lote completo").
--   ctl.table_hash_exclusion = colunas de controle fora do hash (datas de criação/atualização, `_ab_cdc_*` e `LAST_LOGIN` de DRIVERS/CUSTOMERS).
--
-- Lote completo (dw.sp_load_ledger só aplica lote completo; se não, THROW 50030 e nada é gravado):
--   1) todo arquivo descoberto do lote está `carregado` ou `aplicado`;
--   2) todo stream declarado com registros (ctl.sp_expect_table ..., @has_records = 1) tem ao menos um arquivo.
--   O Airbyte NAO grava arquivo para stream sem registro novo (visto na prova, task 09): por isso "stream ausente"
--   só é erro se o orquestrador declarou que havia registro; stream declarado sem registros (@has_records = 0) passa.
--
-- Idempotência e falha no meio: sp_load_ledger insere só o que falta (NOT EXISTS na chave do evento) e
-- sp_mark_applied só atua em arquivo `carregado`; repetir qualquer passo, ou a cadeia toda, chega ao mesmo estado final.
-- Sem cursor (o Dedicated não tem): laço com tabela temporária.
--
-- Concorrencia 1 (ADF, US 53): o NOT EXISTS nao e atomico e as chaves sao NOT ENFORCED; duas execucoes simultaneas
-- do mesmo lote duplicariam o ledger. So um orquestrador roda por vez.
-- Lote sem nenhum arquivo e sem nenhum stream declarado tambem e incompleto (erro de digitacao no id do lote nao
-- pode virar sucesso silencioso com zero linhas).
--
-- Erros (THROW): 50030 lote incompleto. Mensagens em ASCII de proposito.
-- Versao nova tambem quando o evento E um delete (com REPLICA IDENTITY FULL o hash seria igual ao da versao anterior e
-- o delete nao fecharia a vigencia na dimensao) e quando a anterior foi um delete (a linha voltou a existir).
-- A confirmar no teste do Synapse (D19): HASHBYTES com entrada acima de 8000 bytes (limite do Dedicated; os atributos
-- de uma linha cabem), LAG, STRING_AGG ... WITHIN GROUP, WHILE com tabela temporária, THROW.

IF OBJECT_ID('ctl.batch_expected_table', 'U') IS NULL
CREATE TABLE ctl.batch_expected_table
(
    batch_id    VARCHAR(64)  NOT NULL,
    table_name  VARCHAR(128) NOT NULL,
    has_records BIT          NOT NULL,
    declared_at DATETIME2(3) NOT NULL,
    CONSTRAINT pk_batch_expected_table PRIMARY KEY NONCLUSTERED (batch_id, table_name) NOT ENFORCED
)
WITH (DISTRIBUTION = REPLICATE, HEAP);
GO

IF OBJECT_ID('ctl.table_hash_exclusion', 'U') IS NULL
CREATE TABLE ctl.table_hash_exclusion
(
    table_name  VARCHAR(128) NOT NULL,
    column_name VARCHAR(128) NOT NULL,
    CONSTRAINT pk_table_hash_exclusion PRIMARY KEY NONCLUSTERED (table_name, column_name) NOT ENFORCED
)
WITH (DISTRIBUTION = REPLICATE, HEAP);
GO

IF OBJECT_ID('dw.event_ledger', 'U') IS NULL
CREATE TABLE dw.event_ledger
(
    cdc_source_system VARCHAR(32)    NOT NULL,
    table_name        VARCHAR(128)   NOT NULL,
    pk_value          NVARCHAR(400)  NOT NULL,
    cdc_sequence      DECIMAL(20, 0) NOT NULL,
    cdc_operation     CHAR(1)        NOT NULL,
    cdc_commit_ts     DATETIME2(6)   NOT NULL,
    attr_hash         VARBINARY(32)  NOT NULL,
    payload           NVARCHAR(MAX)  NOT NULL,
    batch_id          VARCHAR(64)    NOT NULL,
    applied_at        DATETIME2(3)   NOT NULL
)
WITH (DISTRIBUTION = ROUND_ROBIN, HEAP);
GO

-- Colunas de controle de cada tabela da semente (task 10): ficam fora do hash dos atributos de negócio.
-- O attr_hash é gravado no ledger na carga: mudar esta exclusão depois não recalcula as linhas antigas (só vale para ledger
-- vazio; senão, reprocessar o ledger).
INSERT INTO ctl.table_hash_exclusion (table_name, column_name)
SELECT c.table_name, c.column_name
FROM ctl.table_column AS c
WHERE (c.column_name COLLATE Latin1_General_100_BIN2 IN ('created_at', 'updated_at', 'CREATED_AT', 'UPDATED_AT')
       OR c.column_name LIKE '\_ab\_cdc\_%' ESCAPE '\'
       OR (c.table_name IN ('oracle-ubereats.DRIVERS', 'oracle-ubereats.CUSTOMERS')
           AND c.column_name COLLATE Latin1_General_100_BIN2 = 'LAST_LOGIN'))
  AND NOT EXISTS (
      SELECT 1 FROM ctl.table_hash_exclusion AS x
      WHERE x.table_name = c.table_name AND x.column_name = c.column_name
  );
GO

IF OBJECT_ID('dw.v_event_version', 'V') IS NOT NULL DROP VIEW dw.v_event_version;
GO
CREATE VIEW dw.v_event_version
AS
SELECT
    l.cdc_source_system, l.table_name, l.pk_value, l.cdc_sequence, l.cdc_operation, l.cdc_commit_ts,
    l.attr_hash, l.payload, l.batch_id,
    CASE
        WHEN LAG(l.attr_hash) OVER (PARTITION BY l.table_name, l.pk_value ORDER BY l.cdc_sequence) IS NULL THEN 1
        WHEN l.cdc_operation = 'd' THEN 1
        WHEN LAG(l.cdc_operation) OVER (PARTITION BY l.table_name, l.pk_value ORDER BY l.cdc_sequence) = 'd' THEN 1
        WHEN LAG(l.attr_hash) OVER (PARTITION BY l.table_name, l.pk_value ORDER BY l.cdc_sequence) <> l.attr_hash
            THEN 1
        ELSE 0
    END AS is_new_version
FROM dw.event_ledger AS l;
GO

IF OBJECT_ID('dw.v_current_state', 'V') IS NOT NULL DROP VIEW dw.v_current_state;
GO
CREATE VIEW dw.v_current_state
AS
SELECT r.cdc_source_system, r.table_name, r.pk_value, r.cdc_sequence, r.cdc_commit_ts, r.payload
FROM (
    SELECT l.*, ROW_NUMBER() OVER (PARTITION BY l.table_name, l.pk_value ORDER BY l.cdc_sequence DESC) AS rn
    FROM dw.event_ledger AS l
) AS r
WHERE r.rn = 1 AND r.cdc_operation <> 'd';
GO

IF OBJECT_ID('ctl.sp_expect_table', 'P') IS NOT NULL DROP PROCEDURE ctl.sp_expect_table;
GO
-- O orquestrador declara, por lote, os streams do sync e se cada um teve registros. Repetir não duplica.
CREATE PROCEDURE ctl.sp_expect_table
    @batch_id    VARCHAR(64),
    @table_name  VARCHAR(128),
    @has_records BIT
AS
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM ctl.batch_expected_table WHERE batch_id = @batch_id AND table_name = @table_name
    )
        INSERT INTO ctl.batch_expected_table (batch_id, table_name, has_records, declared_at)
        VALUES (@batch_id, @table_name, @has_records, SYSUTCDATETIME());
    ELSE
        UPDATE ctl.batch_expected_table
        SET has_records = @has_records
        WHERE batch_id = @batch_id AND table_name = @table_name;
END;
GO

IF OBJECT_ID('dw.sp_load_ledger', 'P') IS NOT NULL DROP PROCEDURE dw.sp_load_ledger;
GO
CREATE PROCEDURE dw.sp_load_ledger
    @batch_id VARCHAR(64)
AS
BEGIN
    IF NOT EXISTS (SELECT 1 FROM ctl.load_file WHERE batch_id = @batch_id)
        AND NOT EXISTS (SELECT 1 FROM ctl.batch_expected_table WHERE batch_id = @batch_id)
        THROW 50030, 'lote incompleto: sem arquivo nem stream declarado', 1;

    -- Lote incompleto não é aplicado: arquivo ainda não carregado, ou stream declarado com registros sem arquivo.
    IF EXISTS (
        SELECT 1 FROM ctl.load_file
        WHERE batch_id = @batch_id AND state NOT IN ('carregado', 'aplicado')
    )
    OR EXISTS (
        SELECT 1 FROM ctl.batch_expected_table AS e
        WHERE e.batch_id = @batch_id AND e.has_records = 1
          AND NOT EXISTS (
              SELECT 1 FROM ctl.load_file AS f
              WHERE f.batch_id = e.batch_id AND f.table_name = e.table_name
                AND f.state IN ('carregado', 'aplicado')
          )
    )
        THROW 50030, 'lote incompleto: nao aplicado ao dw', 1;

    -- Mesmo evento duas vezes no lote (dois arquivos): fica um só (menor loaded_at).
    SELECT ev.*
    INTO #novo
    FROM (
        SELECT s.*, ROW_NUMBER() OVER (
                   PARTITION BY s.cdc_source_system, s.table_name, s.pk_value, s.cdc_sequence
                   ORDER BY s.loaded_at, s.file_name) AS rn
        FROM stg.event AS s
        WHERE s.batch_id = @batch_id
    ) AS ev
    WHERE ev.rn = 1;

    DECLARE @now DATETIME2(3);
    SET @now = SYSUTCDATETIME();

    INSERT INTO dw.event_ledger
        (cdc_source_system, table_name, pk_value, cdc_sequence, cdc_operation, cdc_commit_ts, attr_hash,
         payload, batch_id, applied_at)
    SELECT
        n.cdc_source_system, n.table_name, n.pk_value, n.cdc_sequence, n.cdc_operation, n.cdc_commit_ts,
        HASHBYTES('SHA2_256', COALESCE((
            SELECT STRING_AGG(CONCAT(d.[key], '=', COALESCE(d.value, '<null>')), '|') WITHIN GROUP (ORDER BY d.[key])
            FROM OPENJSON(n.payload) AS d
            WHERE NOT EXISTS (
                SELECT 1 FROM ctl.table_hash_exclusion AS x
                WHERE x.table_name = n.table_name AND x.column_name COLLATE Latin1_General_100_BIN2 = d.[key]
            )
        ), '')),
        n.payload, n.batch_id, @now
    FROM #novo AS n
    WHERE NOT EXISTS (
        SELECT 1 FROM dw.event_ledger AS l
        WHERE l.cdc_source_system = n.cdc_source_system AND l.table_name = n.table_name
          AND l.pk_value = n.pk_value AND l.cdc_sequence = n.cdc_sequence
    );
END;
GO

IF OBJECT_ID('ctl.sp_mark_applied', 'P') IS NOT NULL DROP PROCEDURE ctl.sp_mark_applied;
GO
-- Só depois do dw: marca `aplicado` os arquivos `carregado` do lote. Repetir não faz nada.
CREATE PROCEDURE ctl.sp_mark_applied
    @batch_id VARCHAR(64)
AS
BEGIN
    DECLARE @table_name VARCHAR(128);
    DECLARE @file_name VARCHAR(400);

    SELECT table_name, file_name INTO #todo
    FROM ctl.load_file
    WHERE batch_id = @batch_id AND state = 'carregado';

    WHILE EXISTS (SELECT 1 FROM #todo)
    BEGIN
        SET @table_name = (SELECT TOP 1 table_name FROM #todo ORDER BY table_name);
        SET @file_name = (SELECT TOP 1 file_name FROM #todo WHERE table_name = @table_name ORDER BY file_name);
        EXEC ctl.sp_set_state @batch_id, @table_name, @file_name, 'aplicado';
        DELETE FROM #todo WHERE table_name = @table_name AND file_name = @file_name;
    END
END;
GO

IF OBJECT_ID('dw.sp_apply_batch', 'P') IS NOT NULL DROP PROCEDURE dw.sp_apply_batch;
GO
-- stg -> dw -> ctl, nesta ordem: o arquivo só vira `aplicado` depois do ledger.
CREATE PROCEDURE dw.sp_apply_batch
    @batch_id VARCHAR(64)
AS
BEGIN
    EXEC dw.sp_load_ledger @batch_id;
    EXEC ctl.sp_mark_applied @batch_id;
END;
GO
