-- 001_schemas.sql
-- Pergunta que responde: "onde vive cada coisa no Warehouse?" Três schemas, sem medalhão (D6):
--   stg = eventos como chegaram da landing; dw = modelo Kimball; ctl = controle de lote e arquivo.
-- Idempotente: aplicar de novo não muda nada. Alvo: Synapse Dedicated SQL Pool (aplicar com sqlcmd).
-- CREATE SCHEMA precisa ser o único comando do lote, por isso o EXEC dinâmico dentro do IF.

IF NOT EXISTS (SELECT 1 FROM sys.schemas WHERE name = 'stg') EXEC('CREATE SCHEMA stg');
GO
IF NOT EXISTS (SELECT 1 FROM sys.schemas WHERE name = 'dw') EXEC('CREATE SCHEMA dw');
GO
IF NOT EXISTS (SELECT 1 FROM sys.schemas WHERE name = 'ctl') EXEC('CREATE SCHEMA ctl');
GO
