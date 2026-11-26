-- 010_dw_model.sql
-- Pergunta que responde: "que tabelas do dw guardam dimensões e fatos, e com que tipo?" (modelo: azure/docs/MODELAGEM_DW.md)
-- Dimensões SCD2 (restaurante, produto, motorista, cliente) e SCD1 (cidade) + `dim_date`; fatos na granularidade do modelo
-- físico. Valor monetário SEMPRE DECIMAL(12,2); taxas DECIMAL(5,4); nunca FLOAT. Instantes em UTC (`*_utc`); o dia de
-- negócio (`date_key`, AAAAMMDD) é o dia de Brasília calculado com AT TIME ZONE 'E. South America Standard Time'.
-- As dimensões guardam só atributos de negócio sem dado pessoal (sem nome, e-mail, telefone ou placa): minimização LGPD.
-- A reconstrução (010 -> 011) apaga e recria o conteúdo das tabelas a partir do ledger: o mesmo ledger gera o mesmo modelo.
-- Chaves substitutas deterministas (ROW_NUMBER sobre chave natural + início da vigência), não IDENTITY.
-- Idempotente: só cria o que não existe.

IF OBJECT_ID('ctl.config', 'U') IS NULL
CREATE TABLE ctl.config
(
    config_key   VARCHAR(64)    NOT NULL,
    config_value NVARCHAR(500)  NOT NULL,
    CONSTRAINT pk_config PRIMARY KEY NONCLUSTERED (config_key) NOT ENFORCED
)
WITH (DISTRIBUTION = REPLICATE, HEAP);
GO

IF OBJECT_ID('dw.dim_date', 'U') IS NULL
CREATE TABLE dw.dim_date
(
    date_key    INT      NOT NULL,
    date_value  DATE     NOT NULL,
    year_num    SMALLINT NOT NULL,
    month_num   TINYINT  NOT NULL,
    day_num     TINYINT  NOT NULL
)
WITH (DISTRIBUTION = REPLICATE, HEAP);
GO

IF OBJECT_ID('dw.dim_city', 'U') IS NULL
CREATE TABLE dw.dim_city
(
    city_id    INT           NOT NULL,
    name       NVARCHAR(100) NOT NULL,
    state_code CHAR(2)       NOT NULL
)
WITH (DISTRIBUTION = REPLICATE, HEAP);
GO

IF OBJECT_ID('dw.dim_restaurant', 'U') IS NULL
CREATE TABLE dw.dim_restaurant
(
    restaurant_key BIGINT        NOT NULL,
    restaurant_id  BIGINT        NOT NULL,
    name           NVARCHAR(200) NULL,
    cuisine_type   VARCHAR(40)   NULL,
    status         VARCHAR(20)   NULL,
    city_id        INT           NULL,
    attr_hash      VARBINARY(32) NOT NULL,
    valid_from     DATETIME2(6)  NOT NULL,
    valid_to       DATETIME2(6)  NULL,
    is_current     BIT           NOT NULL
)
WITH (DISTRIBUTION = REPLICATE, HEAP);
GO

IF OBJECT_ID('dw.dim_product', 'U') IS NULL
CREATE TABLE dw.dim_product
(
    product_key   BIGINT         NOT NULL,
    product_id    BIGINT         NOT NULL,
    restaurant_id BIGINT         NULL,
    name          NVARCHAR(200)  NULL,
    product_type  VARCHAR(40)    NULL,
    price         DECIMAL(12, 2) NULL,
    is_active     BIT            NULL,
    attr_hash     VARBINARY(32)  NOT NULL,
    valid_from    DATETIME2(6)   NOT NULL,
    valid_to      DATETIME2(6)   NULL,
    is_current    BIT            NOT NULL
)
WITH (DISTRIBUTION = REPLICATE, HEAP);
GO

-- SCD2 por sync (Oracle, cursor UPDATED_AT): a vigência é o UPDATED_AT da versão que chegou, não de cada alteração.
IF OBJECT_ID('dw.dim_driver', 'U') IS NULL
CREATE TABLE dw.dim_driver
(
    driver_key   BIGINT        NOT NULL,
    driver_id    BIGINT        NOT NULL,
    city_id      INT           NULL,
    status       VARCHAR(20)   NULL,
    vehicle_type VARCHAR(30)   NULL,
    attr_hash    VARBINARY(32) NOT NULL,
    valid_from   DATETIME2(6)  NOT NULL,
    valid_to     DATETIME2(6)  NULL,
    is_current   BIT           NOT NULL
)
WITH (DISTRIBUTION = REPLICATE, HEAP);
GO

IF OBJECT_ID('dw.dim_customer', 'U') IS NULL
CREATE TABLE dw.dim_customer
(
    customer_key BIGINT        NOT NULL,
    customer_id  BIGINT        NOT NULL,
    city_id      INT           NULL,
    status       VARCHAR(20)   NULL,
    attr_hash    VARBINARY(32) NOT NULL,
    valid_from   DATETIME2(6)  NOT NULL,
    valid_to     DATETIME2(6)  NULL,
    is_current   BIT           NOT NULL
)
WITH (DISTRIBUTION = REPLICATE, HEAP);
GO

IF OBJECT_ID('dw.fact_order', 'U') IS NULL
CREATE TABLE dw.fact_order
(
    order_id      BIGINT       NOT NULL,
    customer_id   BIGINT       NOT NULL,
    customer_key  BIGINT       NULL,
    city_id       INT          NOT NULL,
    status        VARCHAR(30)  NOT NULL,
    placed_at_utc DATETIME2(6) NOT NULL,
    date_key      INT          NOT NULL
)
WITH (DISTRIBUTION = ROUND_ROBIN, HEAP);
GO

IF OBJECT_ID('dw.fact_restaurant_order', 'U') IS NULL
CREATE TABLE dw.fact_restaurant_order
(
    restaurant_order_id BIGINT      NOT NULL,
    order_id            BIGINT      NOT NULL,
    restaurant_id       BIGINT      NOT NULL,
    restaurant_key      BIGINT      NULL,
    status              VARCHAR(20) NOT NULL,
    end_reason          VARCHAR(30) NULL
)
WITH (DISTRIBUTION = ROUND_ROBIN, HEAP);
GO

IF OBJECT_ID('dw.fact_order_item', 'U') IS NULL
CREATE TABLE dw.fact_order_item
(
    restaurant_order_id BIGINT         NOT NULL,
    line_number         SMALLINT       NOT NULL,
    product_id          BIGINT         NOT NULL,
    product_key         BIGINT         NULL,
    restaurant_key      BIGINT         NULL,
    product_name        NVARCHAR(200)  NOT NULL,
    unit_price          DECIMAL(12, 2) NOT NULL,
    quantity            INT            NOT NULL,
    total_amount        DECIMAL(12, 2) NOT NULL,
    placed_at_utc       DATETIME2(6)   NULL,
    date_key            INT            NULL
)
WITH (DISTRIBUTION = ROUND_ROBIN, HEAP);
GO

IF OBJECT_ID('dw.fact_payment', 'U') IS NULL
CREATE TABLE dw.fact_payment
(
    payment_id         BIGINT         NOT NULL,
    order_id           BIGINT         NOT NULL,
    total_amount       DECIMAL(12, 2) NOT NULL,
    tax_rate           DECIMAL(5, 4)  NOT NULL,
    service_fee_rate   DECIMAL(5, 4)  NOT NULL,
    payment_fee_rate   DECIMAL(5, 4)  NOT NULL,
    payment_fee_amount DECIMAL(12, 2) NOT NULL,
    paid_at_utc        DATETIME2(6)   NOT NULL,
    date_key           INT            NOT NULL
)
WITH (DISTRIBUTION = ROUND_ROBIN, HEAP);
GO

IF OBJECT_ID('dw.fact_payment_component', 'U') IS NULL
CREATE TABLE dw.fact_payment_component
(
    payment_id          BIGINT         NOT NULL,
    component_number    SMALLINT       NOT NULL,
    component_type      VARCHAR(20)    NOT NULL,
    restaurant_order_id BIGINT         NULL,
    line_number         SMALLINT       NULL,
    gross_amount        DECIMAL(12, 2) NOT NULL,
    tax_amount          DECIMAL(12, 2) NOT NULL,
    date_key            INT            NULL
)
WITH (DISTRIBUTION = ROUND_ROBIN, HEAP);
GO

IF OBJECT_ID('dw.fact_refund', 'U') IS NULL
CREATE TABLE dw.fact_refund
(
    refund_id           BIGINT         NOT NULL,
    payment_id          BIGINT         NOT NULL,
    origin_type         VARCHAR(20)    NOT NULL,
    restaurant_order_id BIGINT         NULL,
    incident_id         BIGINT         NULL,
    delivery_id         BIGINT         NULL,
    total_amount        DECIMAL(12, 2) NOT NULL,
    refunded_at_utc     DATETIME2(6)   NOT NULL,
    date_key            INT            NOT NULL
)
WITH (DISTRIBUTION = ROUND_ROBIN, HEAP);
GO

IF OBJECT_ID('dw.fact_refund_component', 'U') IS NULL
CREATE TABLE dw.fact_refund_component
(
    refund_id        BIGINT         NOT NULL,
    payment_id       BIGINT         NULL,
    component_number SMALLINT       NOT NULL,
    quantity         INT            NULL,
    gross_amount     DECIMAL(12, 2) NOT NULL,
    tax_amount       DECIMAL(12, 2) NOT NULL
)
WITH (DISTRIBUTION = ROUND_ROBIN, HEAP);
GO

IF OBJECT_ID('dw.fact_restaurant_payout', 'U') IS NULL
CREATE TABLE dw.fact_restaurant_payout
(
    restaurant_order_id BIGINT         NOT NULL,
    restaurant_id       BIGINT         NOT NULL,
    restaurant_key      BIGINT         NULL,
    items_amount        DECIMAL(12, 2) NOT NULL,
    commission_rate     DECIMAL(5, 4)  NOT NULL,
    commission_amount   DECIMAL(12, 2) NOT NULL,
    payout_amount       DECIMAL(12, 2) NOT NULL,
    due_at_utc          DATETIME2(6)   NOT NULL,
    date_key            INT            NOT NULL
)
WITH (DISTRIBUTION = ROUND_ROBIN, HEAP);
GO

IF OBJECT_ID('dw.fact_driver_payout', 'U') IS NULL
CREATE TABLE dw.fact_driver_payout
(
    delivery_id         BIGINT         NOT NULL,
    order_id            BIGINT         NULL,
    driver_id           BIGINT         NOT NULL,
    driver_key          BIGINT         NULL,
    delivery_fee_amount DECIMAL(12, 2) NOT NULL,
    driver_share_rate   DECIMAL(5, 4)  NOT NULL,
    payout_amount       DECIMAL(12, 2) NOT NULL,
    due_at_utc          DATETIME2(6)   NOT NULL,
    date_key            INT            NOT NULL
)
WITH (DISTRIBUTION = ROUND_ROBIN, HEAP);
GO

IF OBJECT_ID('dw.fact_tip', 'U') IS NULL
CREATE TABLE dw.fact_tip
(
    delivery_id BIGINT         NOT NULL,
    driver_id   BIGINT         NOT NULL,
    driver_key  BIGINT         NULL,
    amount      DECIMAL(12, 2) NOT NULL,
    paid_at_utc DATETIME2(6)   NOT NULL,
    date_key    INT            NOT NULL
)
WITH (DISTRIBUTION = ROUND_ROBIN, HEAP);
GO

-- Fechamento por dia de Brasília (ADR 018): uma linha por versão do período. `fechado` e `reaberto` guardam os totais
-- da versão; a consulta oficial lê a última versão `fechado` (dw.v_official_period).
IF OBJECT_ID('dw.period_close', 'U') IS NULL
CREATE TABLE dw.period_close
(
    date_key   INT            NOT NULL,
    version    INT            NOT NULL,
    status     VARCHAR(10)    NOT NULL,
    gmv        DECIMAL(38, 2) NOT NULL,
    refunds    DECIMAL(38, 2) NOT NULL,
    tips       DECIMAL(38, 2) NOT NULL,
    created_at DATETIME2(3)   NOT NULL,
    CONSTRAINT pk_period_close PRIMARY KEY NONCLUSTERED (date_key, version) NOT ENFORCED
)
WITH (DISTRIBUTION = REPLICATE, HEAP);
GO
