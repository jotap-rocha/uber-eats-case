-- 005_stg_load.sql
-- Pergunta que responde: "como um arquivo do Airbyte vira eventos na stg sem deixar erro virar dado aceito?"
-- Fluxo por arquivo: sp_copy_file (COPY INTO, só no Synapse) -> sp_load_file (valida e grava) -> ctl.
-- A lógica de sp_load_file roda igual no SQL Server local (gate pesado); o COPY INTO real só se prova no Synapse
-- (task 18). Mensagens de erro em ASCII de proposito (sqlcmd e drivers divergem em acentos).
--
-- sp_load_file marca o ctl `carregado` SOMENTE se tudo passar. Qualquer falha marca `falhou` (com o motivo), apaga o
-- que tivesse gravado do arquivo e NUNCA chega a `carregado`/`aplicado`. Falhas controladas:
--   envelope diferente; coluna adicionada, removida, renomeada ou de outro tipo JSON; rejeitadas > 1% do arquivo;
--   landing diferente de stg + rejeitadas; tabela sem contrato.
-- Recarga: arquivo `carregado`/`aplicado` nao faz nada (idempotente); `falhou`/`rejeitado`/`descoberto` apagam o que
-- havia do arquivo na stg e recarregam (reprocessar = apagar o lote da stg e recarregar).
-- O limite de 1% e por arquivo (cada arquivo e uma linha do ctl); a soma por lote fica para ctl.sp_run_batch.
--
-- Concorrencia 1 (ADF, US 53): stg.raw_line e uma tabela unica, sem vinculo com o arquivo. sp_load_file assume que
-- ela tem EXATAMENTE as linhas do arquivo que sp_copy_file acabou de carregar, e que so um orquestrador roda por vez.
-- Duas cargas simultaneas, ou sp_load_file sem sp_copy_file imediatamente antes, gravariam um arquivo sob o nome
-- de outro. Quem chama (ctl.sp_run_batch) faz sempre o par copy -> load, em sequencia.
--
-- Premissas a confirmar no teste do Synapse (D19): DATEDIFF_BIG(MICROSECOND), TRY_CAST para DATETIME2 e DECIMAL,
-- FIELDQUOTE/FIELDTERMINATOR em hexadecimal (0x1f, 0x0b), conta do ADLS do projeto na URL (hoje so o padrao
-- *.dfs.core.windows.net e a Managed Identity limitam o alcance; fixar a conta quando ela existir), OPENJSON/JSON_QUERY/ISJSON (fallback JSON_VALUE), OPENJSON
-- correlacionado (CROSS APPLY), STRING_AGG ... WITHIN GROUP, SELECT ... INTO #temp, AT TIME ZONE com o nome Windows,
-- COLLATE Latin1_General_100_BIN2 em expressao, TRUNCATE dentro de procedure e o COPY INTO de JSONL como texto.
-- Premissa de dado: o `UPDATED_AT` do Oracle (sem fuso) e hora de Brasilia, como o `updated_at` do Postgres (que chega
-- 3 h antes do `_ab_cdc_updated_at` em UTC). Se o teste mostrar outra coisa, ajustar so o bloco do Oracle.
-- O `cdc_sequence` do Oracle (sem LSN/SCN no cursor) = microssegundos desde 1970 do commit em UTC; a task 11 refina.

IF OBJECT_ID('stg.sp_copy_file', 'P') IS NOT NULL DROP PROCEDURE stg.sp_copy_file;
GO
-- SO NO SYNAPSE (nao roda no SQL Server local). @file_url vem do ADF (https do ADLS); aspas e texto fora do
-- padrao sao recusados porque a URL entra num COPY INTO dinamico.
CREATE PROCEDURE stg.sp_copy_file
    @file_url NVARCHAR(1000)
AS
BEGIN
    IF @file_url NOT LIKE 'https://%.dfs.core.windows.net/%' OR @file_url LIKE '%''%' OR @file_url LIKE '%;%'
        THROW 50020, 'url de arquivo invalida', 1;

    TRUNCATE TABLE stg.raw_line;

    DECLARE @sql NVARCHAR(4000);
    -- JSONL lido como CSV de uma coluna: terminador de campo e aspas que nao ocorrem no JSON (VT e US).
    SET @sql = N'COPY INTO stg.raw_line (raw_json) FROM ''' + @file_url
        + N''' WITH (FILE_TYPE = ''CSV'', FIELDTERMINATOR = ''0x0b'', FIELDQUOTE = ''0x1f'','
        + N' ROWTERMINATOR = ''0x0a'', ENCODING = ''UTF8'', COMPRESSION = ''GZIP'','
        + N' CREDENTIAL = (IDENTITY = ''Managed Identity''))';
    EXEC (@sql);
END;
GO

IF OBJECT_ID('stg.sp_load_file', 'P') IS NOT NULL DROP PROCEDURE stg.sp_load_file;
GO
CREATE PROCEDURE stg.sp_load_file
    @batch_id   VARCHAR(64),
    @table_name VARCHAR(128),
    @file_name  VARCHAR(400)
AS
BEGIN
    DECLARE @state VARCHAR(16);
    DECLARE @source_system VARCHAR(32);
    DECLARE @amount_column VARCHAR(128);
    DECLARE @pk_count INT;
    DECLARE @total BIGINT;
    DECLARE @bad_json BIGINT;
    DECLARE @bad_rows BIGINT;
    DECLARE @loaded BIGINT;
    DECLARE @rejected BIGINT;
    DECLARE @amount DECIMAL(38, 2);
    DECLARE @err NVARCHAR(2000);
    DECLARE @now DATETIME2(3);

    SET @state = (
        SELECT state FROM ctl.load_file
        WHERE batch_id = @batch_id AND table_name = @table_name AND file_name = @file_name
    );
    IF @state IS NULL
        THROW 50001, 'arquivo nao descoberto no ctl', 1;

    -- Recarga do mesmo lote: ja carregado (ou aplicado) nao se repete e nao duplica.
    IF @state IN ('carregado', 'aplicado')
        RETURN;

    IF @state <> 'carregando'
        EXEC ctl.sp_set_state @batch_id, @table_name, @file_name, 'carregando';

    -- Reprocesso = apagar o que havia deste arquivo na stg.
    DELETE FROM stg.event WHERE batch_id = @batch_id AND table_name = @table_name AND file_name = @file_name;
    DELETE FROM stg.rejected WHERE batch_id = @batch_id AND table_name = @table_name AND file_name = @file_name;

    SET @source_system = LEFT(@table_name, CHARINDEX('.', @table_name + '.') - 1);
    SET @amount_column = (SELECT amount_column FROM ctl.table_contract WHERE table_name = @table_name);
    SET @pk_count = (SELECT COUNT(*) FROM ctl.table_column WHERE table_name = @table_name AND pk_order IS NOT NULL);

    IF NOT EXISTS (SELECT 1 FROM ctl.table_contract WHERE table_name = @table_name)
        SET @err = N'tabela sem contrato em ctl.table_contract';
    ELSE IF @pk_count = 0
        SET @err = N'contrato sem coluna de chave primaria';

    IF @err IS NOT NULL
    BEGIN
        EXEC ctl.sp_set_state @batch_id, @table_name, @file_name, 'falhou', @error_message = @err;
        RETURN;
    END

    -- Linhas em branco (fim de arquivo) nao sao registro.
    DELETE FROM stg.raw_line WHERE LTRIM(RTRIM(raw_json)) = '';
    SET @total = (SELECT COUNT(*) FROM stg.raw_line);

    SELECT raw_json INTO #valid FROM stg.raw_line WHERE ISJSON(raw_json) = 1;
    SET @bad_json = @total - (SELECT COUNT(*) FROM #valid);

    -- Envelope: exatamente as 5 chaves do Airbyte e `_airbyte_data` objeto.
    IF EXISTS (
        SELECT 1 FROM #valid AS v
        WHERE JSON_QUERY(v.raw_json, '$._airbyte_data') IS NULL
           OR (SELECT COUNT(*) FROM OPENJSON(v.raw_json)) <> 5
           OR (SELECT COUNT(*) FROM OPENJSON(v.raw_json)
               WHERE [key] COLLATE Latin1_General_100_BIN2 IN (
                   '_airbyte_raw_id', '_airbyte_extracted_at', '_airbyte_generation_id',
                   '_airbyte_meta', '_airbyte_data')) <> 5
    )
        SET @err = N'envelope diferente do esperado';

    SELECT raw_json, JSON_QUERY(raw_json, '$._airbyte_data') AS data
    INTO #env
    FROM #valid
    WHERE JSON_QUERY(raw_json, '$._airbyte_data') IS NOT NULL;

    -- Coluna adicionada ou renomeada: chave que o contrato nao conhece.
    IF @err IS NULL AND EXISTS (
        SELECT 1 FROM #env AS e CROSS APPLY OPENJSON(e.data) AS d
        WHERE NOT EXISTS (
            SELECT 1 FROM ctl.table_column AS c
            WHERE c.table_name = @table_name
              AND c.column_name COLLATE Latin1_General_100_BIN2 = d.[key]
        )
    )
        SET @err = N'coluna nao prevista no contrato (adicionada ou renomeada)';

    -- Tipo JSON diferente do contrato (null e sempre aceito).
    IF @err IS NULL AND EXISTS (
        SELECT 1 FROM #env AS e CROSS APPLY OPENJSON(e.data) AS d
        JOIN ctl.table_column AS c
          ON c.table_name = @table_name AND c.column_name COLLATE Latin1_General_100_BIN2 = d.[key]
        WHERE d.[type] <> 0
          AND d.[type] <> CASE c.json_type WHEN 'string' THEN 1 WHEN 'number' THEN 2 WHEN 'bool' THEN 3 ELSE -1 END
    )
        SET @err = N'tipo de coluna diferente do contrato';

    -- Coluna removida: o contrato espera a chave em todo registro (o Airbyte grava `null` explicito).
    IF @err IS NULL AND EXISTS (
        SELECT 1 FROM #env AS e
        CROSS JOIN ctl.table_column AS c
        WHERE c.table_name = @table_name
          AND NOT EXISTS (
              SELECT 1 FROM OPENJSON(e.data) AS d
              WHERE d.[key] = c.column_name COLLATE Latin1_General_100_BIN2
          )
    )
        SET @err = N'coluna do contrato ausente no arquivo';

    IF @err IS NOT NULL
    BEGIN
        EXEC ctl.sp_set_state @batch_id, @table_name, @file_name, 'falhou', @error_message = @err;
        RETURN;
    END

    -- Evento por linha: PK, operacao, instante UTC e sequencia (contrato canonico cdc_*).
    SELECT
        e.raw_json,
        e.data,
        (SELECT COUNT(*) FROM ctl.table_column AS c
         JOIN OPENJSON(e.data) AS d ON d.[key] = c.column_name COLLATE Latin1_General_100_BIN2
         WHERE c.table_name = @table_name AND c.pk_order IS NOT NULL AND d.value IS NOT NULL) AS pk_parts,
        (SELECT STRING_AGG(CAST(d.value AS NVARCHAR(200)), '|') WITHIN GROUP (ORDER BY c.pk_order)
         FROM ctl.table_column AS c
         JOIN OPENJSON(e.data) AS d ON d.[key] = c.column_name COLLATE Latin1_General_100_BIN2
         WHERE c.table_name = @table_name AND c.pk_order IS NOT NULL) AS pk_value,
        CASE WHEN @source_system = 'postgres-ubereats'
             THEN CASE WHEN JSON_VALUE(e.data, '$._ab_cdc_deleted_at') IS NOT NULL THEN 'd' ELSE 'u' END
             ELSE 'u' END AS op,
        CASE WHEN @source_system = 'postgres-ubereats'
             THEN TRY_CAST(LEFT(REPLACE(REPLACE(JSON_VALUE(e.data, '$._ab_cdc_updated_at'), 'T', ' '), 'Z', ''), 26)
                           AS DATETIME2(6))
             ELSE CAST(CAST(TRY_CAST(LEFT(REPLACE(JSON_VALUE(e.data, '$.UPDATED_AT'), 'T', ' '), 26) AS DATETIME2(6))
                            AT TIME ZONE 'E. South America Standard Time' AT TIME ZONE 'UTC' AS DATETIME2(6))
                       AS DATETIME2(6))
        END AS commit_ts,
        CASE WHEN @source_system = 'postgres-ubereats'
             THEN TRY_CAST(JSON_VALUE(e.data, '$._ab_cdc_lsn') AS DECIMAL(20, 0))
             ELSE CAST(NULL AS DECIMAL(20, 0)) END AS seq
    INTO #ev
    FROM #env AS e;

    -- Oracle: sequencia derivada do instante UTC (microssegundos desde 1970).
    IF @source_system <> 'postgres-ubereats'
        UPDATE #ev
        SET seq = CAST(DATEDIFF_BIG(MICROSECOND, CAST('1970-01-01' AS DATETIME2(6)), commit_ts) AS DECIMAL(20, 0))
        WHERE commit_ts IS NOT NULL;

    SET @bad_rows = (
        SELECT COUNT(*) FROM #ev
        WHERE pk_parts <> @pk_count OR pk_value IS NULL OR commit_ts IS NULL OR seq IS NULL
    );
    SET @rejected = @bad_json + @bad_rows;

    -- Limite de 1% do arquivo: acima disso a carga falha e nada fica na stg.
    IF @total > 0 AND @rejected * 100 > @total
    BEGIN
        SET @err = N'rejeitadas acima de 1% do arquivo';
        EXEC ctl.sp_set_state @batch_id, @table_name, @file_name, 'falhou', @error_message = @err;
        RETURN;
    END

    SET @now = SYSUTCDATETIME();

    INSERT INTO stg.event
        (batch_id, table_name, file_name, cdc_source_system, cdc_operation, cdc_commit_ts, cdc_sequence,
         pk_value, payload, loaded_at)
    SELECT @batch_id, @table_name, @file_name, @source_system, op, commit_ts, seq, pk_value, data, @now
    FROM #ev
    WHERE pk_parts = @pk_count AND pk_value IS NOT NULL AND commit_ts IS NOT NULL AND seq IS NOT NULL;

    INSERT INTO stg.rejected (batch_id, table_name, file_name, reason, raw_json, rejected_at)
    SELECT @batch_id, @table_name, @file_name, 'json_invalido', raw_json, @now
    FROM stg.raw_line
    WHERE ISJSON(raw_json) = 0;

    INSERT INTO stg.rejected (batch_id, table_name, file_name, reason, raw_json, rejected_at)
    SELECT @batch_id, @table_name, @file_name,
           CASE WHEN pk_parts <> @pk_count OR pk_value IS NULL THEN 'pk_nula' ELSE 'cdc_invalido' END,
           raw_json, @now
    FROM #ev
    WHERE pk_parts <> @pk_count OR pk_value IS NULL OR commit_ts IS NULL OR seq IS NULL;

    SET @loaded = (
        SELECT COUNT(*) FROM stg.event
        WHERE batch_id = @batch_id AND table_name = @table_name AND file_name = @file_name
    );
    SET @rejected = (
        SELECT COUNT(*) FROM stg.rejected
        WHERE batch_id = @batch_id AND table_name = @table_name AND file_name = @file_name
    );

    -- Landing = stg + rejeitadas, por arquivo.
    IF @total <> @loaded + @rejected
    BEGIN
        DELETE FROM stg.event WHERE batch_id = @batch_id AND table_name = @table_name AND file_name = @file_name;
        DELETE FROM stg.rejected WHERE batch_id = @batch_id AND table_name = @table_name AND file_name = @file_name;
        SET @err = N'landing diferente de stg + rejeitadas';
        EXEC ctl.sp_set_state @batch_id, @table_name, @file_name, 'falhou', @error_message = @err;
        RETURN;
    END

    IF @amount_column IS NOT NULL
        SET @amount = (
            SELECT SUM(TRY_CAST(a.value AS DECIMAL(38, 2)))
            FROM stg.event AS ev CROSS APPLY OPENJSON(ev.payload) AS a
            WHERE ev.batch_id = @batch_id AND ev.table_name = @table_name AND ev.file_name = @file_name
              AND a.[key] = @amount_column COLLATE Latin1_General_100_BIN2
        );

    EXEC ctl.sp_set_state @batch_id, @table_name, @file_name, 'carregado',
        @rows_loaded = @loaded, @rows_rejected = @rejected, @amount_sum = @amount;
END;
GO
