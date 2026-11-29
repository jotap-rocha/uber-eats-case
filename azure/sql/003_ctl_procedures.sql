-- 003_ctl_procedures.sql
-- Pergunta que responde: "como o controle muda de estado sem duplicar nem pular etapa?"
-- Toda mudança de estado passa por ctl.sp_set_state (valida a transição, registra contagens e grava o log).
-- Idempotente: recria procedures e view; nunca toca nas tabelas nem nos dados.
--
-- Erros (THROW): 50001 arquivo nao descoberto; 50002 estado ou transicao invalida; 50003 aplicado sem contagem
-- (defesa em profundidade: hoje inalcancavel, pois `aplicado` so vem de `carregado`, que exige rows_loaded);
-- 50004 carregado sem rows_loaded. Mensagens em ASCII de proposito (sqlcmd e drivers divergem em acentos).
--
-- Premissas (documentadas, nao impostas pelo banco):
--   * Concorrencia 1 no ADF (US 53): so um orquestrador escreve por vez. No Synapse as chaves sao NOT ENFORCED,
--     entao a unicidade lote x tabela x arquivo vive SO nestes procedures (NOT EXISTS + INSERT, sem transacao).
--   * "O arquivo so vira aplicado depois do dw" e premissa do orquestrador: este procedure so garante a ORDEM
--     carregado -> aplicado, nao que o dw tenha sido gravado.
--   * A ordem do log nao e garantida (IDENTITY no Synapse nao e contiguo nem ordenado): use changed_at e a
--     sequencia de estados, nao log_id.
--
-- A confirmar no teste do Synapse (D19): THROW; SET variavel = (subconsulta); valores padrao de parametros;
-- RETURN dentro do procedure; IDENTITY em tabela ROUND_ROBIN HEAP; INSERT ... SELECT ... UNION ALL ... WHERE NOT
-- EXISTS em tabela REPLICATE; DROP/CREATE de procedures e views (alternativa: CREATE OR ALTER, que evita a janela
-- entre DROP e CREATE e preserva GRANTs); ROW_COUNT() no lugar de @@ROWCOUNT, se algum dia for preciso.

IF OBJECT_ID('ctl.sp_discover_file', 'P') IS NOT NULL DROP PROCEDURE ctl.sp_discover_file;
GO
CREATE PROCEDURE ctl.sp_discover_file
    @batch_id   VARCHAR(64),
    @table_name VARCHAR(128),
    @file_name  VARCHAR(400)
AS
BEGIN
    -- Recarga do mesmo lote: se a chave ja existe, nao faz nada (nao duplica e nao reseta o estado).
    IF NOT EXISTS (
        SELECT 1 FROM ctl.load_file
        WHERE batch_id = @batch_id AND table_name = @table_name AND file_name = @file_name
    )
    BEGIN
        DECLARE @now DATETIME2(3);
        SET @now = SYSUTCDATETIME();

        INSERT INTO ctl.load_file (batch_id, table_name, file_name, state, discovered_at, updated_at)
        VALUES (@batch_id, @table_name, @file_name, 'descoberto', @now, @now);

        INSERT INTO ctl.load_file_log (batch_id, table_name, file_name, from_state, to_state, changed_at, error_message)
        VALUES (@batch_id, @table_name, @file_name, NULL, 'descoberto', @now, NULL);
    END
END;
GO

IF OBJECT_ID('ctl.sp_set_state', 'P') IS NOT NULL DROP PROCEDURE ctl.sp_set_state;
GO
CREATE PROCEDURE ctl.sp_set_state
    @batch_id      VARCHAR(64),
    @table_name    VARCHAR(128),
    @file_name     VARCHAR(400),
    @new_state     VARCHAR(16),
    @rows_loaded   BIGINT = NULL,
    @rows_rejected BIGINT = NULL,
    @amount_sum    DECIMAL(38,2) = NULL,
    @error_message NVARCHAR(2000) = NULL
AS
BEGIN
    DECLARE @current_state VARCHAR(16);
    DECLARE @target_state VARCHAR(16);
    DECLARE @now DATETIME2(3);

    -- Subconsulta escalar: se a chave estivesse duplicada (chave nao imposta), falha em vez de escolher uma linha.
    SET @current_state = (
        SELECT state FROM ctl.load_file
        WHERE batch_id = @batch_id AND table_name = @table_name AND file_name = @file_name
    );

    IF @current_state IS NULL
        THROW 50001, 'arquivo nao descoberto no ctl', 1;

    -- Grava sempre a grafia canonica do estado (a collation padrao nao diferencia maiusculas de minusculas).
    -- Estados conhecidos = origens e destinos da tabela (`descoberto` so aparece como origem).
    SET @target_state = (
        SELECT TOP 1 s.state_name
        FROM (
            SELECT from_state AS state_name FROM ctl.state_transition
            UNION
            SELECT to_state FROM ctl.state_transition
        ) AS s
        WHERE s.state_name = @new_state
    );

    IF @target_state IS NULL
        THROW 50002, 'estado invalido', 1;

    -- Repetir o estado atual (retry do ADF) nao muda nada nem polui o log.
    IF @current_state = @target_state
        RETURN;

    IF NOT EXISTS (
        SELECT 1 FROM ctl.state_transition
        WHERE from_state = @current_state AND to_state = @target_state
    )
        THROW 50002, 'transicao de estado invalida', 1;

    IF @target_state = 'carregado' AND @rows_loaded IS NULL
        THROW 50004, 'carregado exige rows_loaded', 1;

    IF @target_state = 'aplicado' AND NOT EXISTS (
        SELECT 1 FROM ctl.load_file
        WHERE batch_id = @batch_id AND table_name = @table_name AND file_name = @file_name
          AND rows_loaded IS NOT NULL
    )
        THROW 50003, 'aplicado exige contagem registrada', 1;

    SET @now = SYSUTCDATETIME();

    -- Voltar a `carregando` (retry ou reprocesso) zera as contagens e o erro da tentativa anterior.
    -- O filtro por state = @current_state evita sobrescrever uma mudanca feita entre a leitura e o UPDATE.
    UPDATE ctl.load_file
    SET state         = @target_state,
        rows_loaded   = CASE WHEN @target_state = 'carregando' THEN NULL ELSE COALESCE(@rows_loaded, rows_loaded) END,
        rows_rejected = CASE WHEN @target_state = 'carregando' THEN NULL ELSE COALESCE(@rows_rejected, rows_rejected) END,
        amount_sum    = CASE WHEN @target_state = 'carregando' THEN NULL ELSE COALESCE(@amount_sum, amount_sum) END,
        error_message = CASE WHEN @target_state IN ('falhou', 'rejeitado') THEN @error_message ELSE NULL END,
        updated_at    = @now
    WHERE batch_id = @batch_id AND table_name = @table_name AND file_name = @file_name
      AND state = @current_state;

    INSERT INTO ctl.load_file_log (batch_id, table_name, file_name, from_state, to_state, changed_at, error_message)
    VALUES (
        @batch_id, @table_name, @file_name, @current_state, @target_state, @now,
        CASE WHEN @target_state IN ('falhou', 'rejeitado') THEN @error_message ELSE NULL END
    );
END;
GO

-- Arquivos que ainda nao foram aplicados ao dw: e o que uma carga nova recupera (US 42).
IF OBJECT_ID('ctl.v_pending_files', 'V') IS NOT NULL DROP VIEW ctl.v_pending_files;
GO
CREATE VIEW ctl.v_pending_files
AS
SELECT batch_id, table_name, file_name, state, updated_at
FROM ctl.load_file
WHERE state <> 'aplicado';
GO
