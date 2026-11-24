-- 008_dw_reconcile.sql
-- Pergunta que responde: "a soma monetária que chegou à stg é a mesma que está na origem, ao centavo?"
-- Regra (US 45): reduzir a stg à ÚLTIMA versão de cada PK (maior cdc_sequence), descartar os deletes, somar a coluna
-- monetária do contrato e comparar com a soma da ORIGEM CONGELADA (simulador desligado, mesmo corte do sync), que o
-- orquestrador registra com ctl.sp_register_source_sum (valor lido por warehouse_tools.source_sum, só agregado).
-- A redução usa os eventos de TODOS os arquivos `carregado`/`aplicado` da tabela (não só os do lote): o sync incremental
-- traz só as mudanças e a origem é a tabela inteira.
--
-- Valor monetário sempre DECIMAL(38,2), lido do TEXTO do JSON (nunca FLOAT). Diferença de 1 centavo já falha.
-- Falha = arquivos `carregado` da tabela no lote vão para `falhou` (com as duas somas na mensagem) e a procedure faz
-- THROW 50031; nada é marcado `aplicado`. 50032: tabela monetária do lote sem soma da origem registrada (não se
-- pula a conferência por esquecimento). A reexecução recarrega os arquivos (falhou -> carregando) e confere de novo.
-- Ordem da cadeia por lote (a procedure que orquestra é a task 15): sp_load_file -> dw.sp_reconcile_batch ->
-- dw.sp_apply_batch. Tabela do contrato sem `amount_column` (ex.: cidades) não entra na conferência.
-- Premissa de retencao: a soma usa os eventos que a stg RETEM (todos os lotes carregados/aplicados). Expurgar a stg
-- depois de `aplicado` faria a proxima conferencia divergir sem erro real; se a retencao mudar, a base da soma deve
-- passar a ser dw.event_ledger. O desempate de ROW_NUMBER (mesma PK e mesma sequencia) e arbitrario e so importa se
-- houver payloads diferentes com a mesma sequencia.
-- Origem congelada = simulador e gerador desligados durante o sync E na leitura da soma (ordem do orquestrador:
-- desligar -> sync -> soma); warehouse_tools.source_sum so verifica o momento da leitura.
-- A confirmar no teste do Synapse (D19): OPENJSON correlacionado, ROW_NUMBER sobre NVARCHAR(MAX), WHILE com #temp.

IF OBJECT_ID('ctl.source_sum', 'U') IS NULL
CREATE TABLE ctl.source_sum
(
    batch_id   VARCHAR(64)    NOT NULL,
    table_name VARCHAR(128)   NOT NULL,
    amount_sum DECIMAL(38, 2) NOT NULL,
    frozen_at  DATETIME2(3)   NOT NULL,
    CONSTRAINT pk_source_sum PRIMARY KEY NONCLUSTERED (batch_id, table_name) NOT ENFORCED
)
WITH (DISTRIBUTION = REPLICATE, HEAP);
GO

IF OBJECT_ID('ctl.sp_register_source_sum', 'P') IS NOT NULL DROP PROCEDURE ctl.sp_register_source_sum;
GO
-- Repetir o registro do mesmo lote e tabela atualiza o valor (a origem foi relida), sem duplicar.
CREATE PROCEDURE ctl.sp_register_source_sum
    @batch_id   VARCHAR(64),
    @table_name VARCHAR(128),
    @amount_sum DECIMAL(38, 2)
AS
BEGIN
    IF NOT EXISTS (SELECT 1 FROM ctl.source_sum WHERE batch_id = @batch_id AND table_name = @table_name)
        INSERT INTO ctl.source_sum (batch_id, table_name, amount_sum, frozen_at)
        VALUES (@batch_id, @table_name, @amount_sum, SYSUTCDATETIME());
    ELSE
        UPDATE ctl.source_sum
        SET amount_sum = @amount_sum, frozen_at = SYSUTCDATETIME()
        WHERE batch_id = @batch_id AND table_name = @table_name;
END;
GO

IF OBJECT_ID('dw.sp_reconcile_batch', 'P') IS NOT NULL DROP PROCEDURE dw.sp_reconcile_batch;
GO
CREATE PROCEDURE dw.sp_reconcile_batch
    @batch_id VARCHAR(64)
AS
BEGIN
    DECLARE @table_name VARCHAR(128);
    DECLARE @file_name VARCHAR(400);
    DECLARE @msg NVARCHAR(2000);
    DECLARE @missing INT;
    DECLARE @bad INT;

    -- Tabelas monetárias do lote (têm arquivo carregado e `amount_column` no contrato).
    SELECT c.table_name, c.amount_column
    INTO #monetary
    FROM ctl.table_contract AS c
    WHERE c.amount_column IS NOT NULL
      AND EXISTS (
          SELECT 1 FROM ctl.load_file AS f
          WHERE f.batch_id = @batch_id AND f.table_name = c.table_name AND f.state IN ('carregado', 'aplicado')
      );

    -- Sem soma da origem registrada não há conferência: falha, não pula.
    SET @missing = (
        SELECT COUNT(*) FROM #monetary AS m
        WHERE NOT EXISTS (
            SELECT 1 FROM ctl.source_sum AS s WHERE s.batch_id = @batch_id AND s.table_name = m.table_name
        )
    );
    IF @missing > 0
        THROW 50032, 'tabela monetaria sem soma da origem registrada', 1;

    -- Última versão de cada PK (todos os arquivos carregados/aplicados da tabela), sem deletes.
    SELECT m.table_name, SUM(TRY_CAST(a.value AS DECIMAL(38, 2))) AS stg_sum
    INTO #stg_sum
    FROM (
        SELECT e.table_name, e.cdc_operation, e.payload,
               ROW_NUMBER() OVER (PARTITION BY e.table_name, e.pk_value ORDER BY e.cdc_sequence DESC) AS rn
        FROM stg.event AS e
        JOIN ctl.load_file AS f
          ON f.batch_id = e.batch_id AND f.table_name = e.table_name AND f.file_name = e.file_name
         AND f.state IN ('carregado', 'aplicado')
        WHERE e.table_name IN (SELECT table_name FROM #monetary)
    ) AS last_version
    JOIN #monetary AS m ON m.table_name = last_version.table_name
    CROSS APPLY OPENJSON(last_version.payload) AS a
    WHERE last_version.rn = 1 AND last_version.cdc_operation <> 'd'
      AND a.[key] = m.amount_column COLLATE Latin1_General_100_BIN2
    GROUP BY m.table_name;

    SELECT m.table_name, COALESCE(s.stg_sum, 0) AS stg_sum, o.amount_sum AS source_sum
    INTO #diff
    FROM #monetary AS m
    JOIN ctl.source_sum AS o ON o.batch_id = @batch_id AND o.table_name = m.table_name
    LEFT JOIN #stg_sum AS s ON s.table_name = m.table_name
    WHERE COALESCE(s.stg_sum, 0) <> o.amount_sum;

    SET @bad = (SELECT COUNT(*) FROM #diff);
    IF @bad = 0
        RETURN;

    -- Diverge: os arquivos `carregado` das tabelas com diferença vão para `falhou` (nada fica `aplicado`).
    SELECT d.table_name, f.file_name,
           CONCAT('soma monetaria diverge: stg ', CAST(d.stg_sum AS VARCHAR(40)),
                  ' origem ', CAST(d.source_sum AS VARCHAR(40))) AS message
    INTO #to_fail
    FROM #diff AS d
    JOIN ctl.load_file AS f ON f.batch_id = @batch_id AND f.table_name = d.table_name AND f.state = 'carregado';

    WHILE EXISTS (SELECT 1 FROM #to_fail)
    BEGIN
        SET @table_name = (SELECT TOP 1 table_name FROM #to_fail ORDER BY table_name);
        SET @file_name = (SELECT TOP 1 file_name FROM #to_fail WHERE table_name = @table_name ORDER BY file_name);
        SET @msg = (SELECT TOP 1 message FROM #to_fail WHERE table_name = @table_name AND file_name = @file_name);
        EXEC ctl.sp_set_state @batch_id, @table_name, @file_name, 'falhou', @error_message = @msg;
        DELETE FROM #to_fail WHERE table_name = @table_name AND file_name = @file_name;
    END;

    THROW 50031, 'soma monetaria da stg diverge da origem', 1;
END;
GO
