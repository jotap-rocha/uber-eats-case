-- 013_ctl_run_batch.sql
-- Pergunta que responde: "qual é o ÚNICO caminho que leva um lote da landing ao dw sem pular conferência?"
-- ctl.sp_run_batch @batch_id é o que o ADF chama (azure/docs/ADF_PIPELINE_CARGA.md). Ordem fixa, por lote:
--   1) para cada arquivo pendente (descoberto, carregando, falhou, rejeitado): stg.sp_copy_file -> stg.sp_load_file;
--   2) dw.sp_reconcile_batch (soma monetária da stg x origem congelada; sem soma registrada, falha);
--   3) dw.sp_load_ledger (só lote completo);
--   4) dw.sp_build_model (dimensões SCD2, fatos; chave órfã falha);
--   5) ctl.sp_mark_applied (o arquivo só vira `aplicado` depois do dw).
-- Falha em qualquer passo interrompe a cadeia e NÃO marca `aplicado`; a execução seguinte recupera o pendente (idempotente).
-- A URL base da landing vem de ctl.config (chave `landing_base_url`: https://<conta>.dfs.core.windows.net/<container>/<prefixo>),
-- gravada no provisionamento. Arquivo já `carregado`/`aplicado` não é copiado de novo.
-- Concorrência 1 (ADF, US 53): uma execução por vez. O COPY INTO só roda no Synapse (task 18); no SQL Server local o teste
-- pré-carrega os arquivos (estado `carregado`) e a cadeia segue dali.
-- Erros (THROW): 50050 landing_base_url ausente.
-- Falha em sp_copy_file/sp_load_file não grava `falhou` aqui: o arquivo fica no estado anterior (`descoberto`/`carregando`),
-- que a execução seguinte trata como pendente; conferir no teste do Synapse (task 18) se o sp_copy_file já grava `falhou`.
-- A confirmar no teste do Synapse (D19): SELECT ... INTO #pending e WHILE sobre tabela temporária no Dedicated.

IF OBJECT_ID('ctl.sp_run_batch', 'P') IS NOT NULL DROP PROCEDURE ctl.sp_run_batch;
GO
CREATE PROCEDURE ctl.sp_run_batch
    @batch_id VARCHAR(64)
AS
BEGIN
    DECLARE @base NVARCHAR(500);
    DECLARE @url NVARCHAR(1000);
    DECLARE @table_name VARCHAR(128);
    DECLARE @file_name VARCHAR(400);

    SET @base = (SELECT config_value FROM ctl.config WHERE config_key = 'landing_base_url');

    SELECT table_name, file_name
    INTO #pending
    FROM ctl.load_file
    WHERE batch_id = @batch_id AND state IN ('descoberto', 'carregando', 'falhou', 'rejeitado');

    IF @base IS NULL AND EXISTS (SELECT 1 FROM #pending)
        THROW 50050, 'landing_base_url ausente em ctl.config', 1;

    WHILE EXISTS (SELECT 1 FROM #pending)
    BEGIN
        SET @table_name = (SELECT TOP 1 table_name FROM #pending ORDER BY table_name);
        SET @file_name = (SELECT TOP 1 file_name FROM #pending WHERE table_name = @table_name ORDER BY file_name);
        SET @url = @base + N'/' + @file_name;
        EXEC stg.sp_copy_file @url;
        EXEC stg.sp_load_file @batch_id, @table_name, @file_name;
        DELETE FROM #pending WHERE table_name = @table_name AND file_name = @file_name;
    END;

    EXEC dw.sp_reconcile_batch @batch_id;
    EXEC dw.sp_load_ledger @batch_id;
    EXEC dw.sp_build_model;
    EXEC ctl.sp_mark_applied @batch_id;
END;
GO
