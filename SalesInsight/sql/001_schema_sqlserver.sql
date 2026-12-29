-- ============================================================================
-- SalesInsight — SQL Server Relational Schema (Phase 9)
-- Target: Microsoft SQL Server 2019 / 2022 / Azure SQL
-- Covers all 9 core tables + SchemaMigrations tracking table
-- Idempotent: uses IF OBJECT_ID(...) IS NULL before CREATE TABLE
-- ============================================================================

IF OBJECT_ID(N'dbo.SchemaMigrations', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.SchemaMigrations (
        version      VARCHAR(64)    NOT NULL PRIMARY KEY,
        description  NVARCHAR(255)  NOT NULL,
        checksum     VARCHAR(64)    NOT NULL,
        applied_at   VARCHAR(40)    NOT NULL
    );
END;
GO

IF OBJECT_ID(N'dbo.Datasets', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.Datasets (
        dataset_id            VARCHAR(128)   NOT NULL PRIMARY KEY,
        dataset_name          NVARCHAR(255)  NOT NULL,
        source_file_name      NVARCHAR(255)  NOT NULL,
        file_type             VARCHAR(16)    NOT NULL,
        file_size_bytes       BIGINT         NOT NULL DEFAULT 0 CHECK (file_size_bytes >= 0),
        encoding              VARCHAR(32)    NULL,
        delimiter             VARCHAR(8)     NULL,
        selected_sheet        NVARCHAR(128)  NULL,
        storage_mode          VARCHAR(32)    NOT NULL DEFAULT 'sql_server',
        raw_path              NVARCHAR(512)  NOT NULL DEFAULT N'',
        processed_path        NVARCHAR(512)  NULL,
        content_hash          VARCHAR(64)    NOT NULL,
        raw_row_count         INT            NOT NULL DEFAULT 0 CHECK (raw_row_count >= 0),
        clean_row_count       INT            NOT NULL DEFAULT 0 CHECK (clean_row_count >= 0),
        column_count          INT            NOT NULL DEFAULT 0 CHECK (column_count >= 0),
        quality_score         FLOAT          NULL CHECK (quality_score IS NULL OR (quality_score >= 0 AND quality_score <= 100)),
        revenue_mode          VARCHAR(32)    NOT NULL DEFAULT 'NET' CHECK (revenue_mode IN ('NET', 'GROSS', 'EXCLUDE_AND_LOG')),
        date_start            VARCHAR(32)    NULL,
        date_end              VARCHAR(32)    NULL,
        month_count           INT            NOT NULL DEFAULT 0,
        has_category          BIT            NOT NULL DEFAULT 0,
        has_region            BIT            NOT NULL DEFAULT 0,
        has_customer          BIT            NOT NULL DEFAULT 0,
        has_invoice_no        BIT            NOT NULL DEFAULT 0,
        has_stock_code        BIT            NOT NULL DEFAULT 0,
        column_mapping_json   NVARCHAR(MAX)  NOT NULL DEFAULT N'{}',
        cleaning_config_json  NVARCHAR(MAX)  NOT NULL DEFAULT N'{}',
        latest_processing_id  VARCHAR(128)   NULL,
        created_at            VARCHAR(40)    NOT NULL,
        updated_at            VARCHAR(40)    NOT NULL
    );
    CREATE INDEX IX_Datasets_ContentHash ON dbo.Datasets(content_hash);
    CREATE INDEX IX_Datasets_UpdatedAt ON dbo.Datasets(updated_at DESC);
END;
GO

IF OBJECT_ID(N'dbo.Categories', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.Categories (
        category_id    INT            IDENTITY(1,1) NOT NULL PRIMARY KEY,
        category_name  NVARCHAR(150)  NOT NULL UNIQUE,
        created_at     VARCHAR(40)    NOT NULL
    );
END;
GO

IF OBJECT_ID(N'dbo.Products', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.Products (
        product_id    INT            IDENTITY(1,1) NOT NULL PRIMARY KEY,
        stock_code    NVARCHAR(64)   NOT NULL DEFAULT N'',
        product_name  NVARCHAR(255)  NOT NULL,
        category_id   INT            NULL,
        created_at    VARCHAR(40)    NOT NULL,
        CONSTRAINT UQ_Products_SKU_Name UNIQUE (stock_code, product_name),
        CONSTRAINT FK_Products_Categories FOREIGN KEY (category_id)
            REFERENCES dbo.Categories(category_id) ON DELETE SET NULL
    );
    CREATE INDEX IX_Products_Name ON dbo.Products(product_name);
    CREATE INDEX IX_Products_CategoryId ON dbo.Products(category_id);
END;
GO

IF OBJECT_ID(N'dbo.Customers', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.Customers (
        customer_id           INT            IDENTITY(1,1) NOT NULL PRIMARY KEY,
        external_customer_id  NVARCHAR(128)  NOT NULL UNIQUE,
        country               NVARCHAR(128)  NULL,
        created_at            VARCHAR(40)    NOT NULL
    );
    CREATE INDEX IX_Customers_Country ON dbo.Customers(country);
END;
GO

IF OBJECT_ID(N'dbo.SalesTransactions', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.SalesTransactions (
        transaction_id  BIGINT         IDENTITY(1,1) NOT NULL PRIMARY KEY,
        dataset_id      VARCHAR(128)   NOT NULL,
        invoice_no      NVARCHAR(64)   NULL,
        invoice_date    DATETIME2      NOT NULL,
        product_id      INT            NULL,
        customer_id     INT            NULL,
        country         NVARCHAR(128)  NULL,
        quantity        FLOAT          NOT NULL,
        unit_price      FLOAT          NOT NULL,
        line_revenue    FLOAT          NOT NULL,
        is_cancelled    BIT            NOT NULL DEFAULT 0,
        is_return       BIT            NOT NULL DEFAULT 0,
        record_status   VARCHAR(32)    NOT NULL DEFAULT 'SALE',
        is_outlier      BIT            NOT NULL DEFAULT 0,
        [year]          INT            NOT NULL,
        [month]         INT            NOT NULL CHECK ([month] BETWEEN 1 AND 12),
        [quarter]       INT            NOT NULL CHECK ([quarter] BETWEEN 1 AND 4),
        year_month      CHAR(7)        NOT NULL,
        day_of_week     VARCHAR(16)    NULL,
        is_weekend      BIT            NOT NULL DEFAULT 0,
        CONSTRAINT FK_SalesTransactions_Datasets FOREIGN KEY (dataset_id)
            REFERENCES dbo.Datasets(dataset_id) ON DELETE CASCADE,
        CONSTRAINT FK_SalesTransactions_Products FOREIGN KEY (product_id)
            REFERENCES dbo.Products(product_id),
        CONSTRAINT FK_SalesTransactions_Customers FOREIGN KEY (customer_id)
            REFERENCES dbo.Customers(customer_id)
    );
    CREATE INDEX IX_SalesTransactions_DS_Date ON dbo.SalesTransactions(dataset_id, invoice_date);
    CREATE INDEX IX_SalesTransactions_DS_YM ON dbo.SalesTransactions(dataset_id, year_month);
    CREATE INDEX IX_SalesTransactions_DS_Product ON dbo.SalesTransactions(dataset_id, product_id);
    CREATE INDEX IX_SalesTransactions_DS_Country ON dbo.SalesTransactions(dataset_id, country);
    CREATE INDEX IX_SalesTransactions_InvoiceNo ON dbo.SalesTransactions(invoice_no);
END;
GO

IF OBJECT_ID(N'dbo.ETLHistory', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.ETLHistory (
        processing_id   VARCHAR(128)   NOT NULL PRIMARY KEY,
        dataset_id      VARCHAR(128)   NOT NULL,
        status          VARCHAR(24)    NOT NULL CHECK (status IN ('SUCCESS', 'FAILED', 'RUNNING')),
        started_at      VARCHAR(40)    NOT NULL,
        finished_at     VARCHAR(40)    NOT NULL,
        duration_ms     INT            NOT NULL DEFAULT 0 CHECK (duration_ms >= 0),
        input_rows      INT            NOT NULL DEFAULT 0 CHECK (input_rows >= 0),
        output_rows     INT            NOT NULL DEFAULT 0 CHECK (output_rows >= 0),
        dropped_rows    INT            NOT NULL DEFAULT 0 CHECK (dropped_rows >= 0),
        warning_rows    INT            NOT NULL DEFAULT 0 CHECK (warning_rows >= 0),
        rules_json      NVARCHAR(MAX)  NOT NULL DEFAULT N'{}',
        mapping_json    NVARCHAR(MAX)  NOT NULL DEFAULT N'{}',
        quality_score   FLOAT          NULL,
        error_message   NVARCHAR(MAX)  NULL,
        log_json        NVARCHAR(MAX)  NOT NULL DEFAULT N'[]',
        CONSTRAINT FK_ETLHistory_Datasets FOREIGN KEY (dataset_id)
            REFERENCES dbo.Datasets(dataset_id) ON DELETE CASCADE
    );
    CREATE INDEX IX_ETLHistory_DS_Started ON dbo.ETLHistory(dataset_id, started_at DESC);
END;
GO

IF OBJECT_ID(N'dbo.ModelEvaluations', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.ModelEvaluations (
        eval_id                  INT            IDENTITY(1,1) NOT NULL PRIMARY KEY,
        run_id                   VARCHAR(128)   NOT NULL,
        dataset_id               VARCHAR(128)   NOT NULL,
        model_id                 VARCHAR(64)    NOT NULL,
        model_name               NVARCHAR(128)  NOT NULL,
        status                   VARCHAR(24)    NOT NULL,
        skip_reason              NVARCHAR(MAX)  NULL,
        validation_method        VARCHAR(40)    NOT NULL DEFAULT 'rolling_origin',
        horizon                  INT            NOT NULL DEFAULT 3,
        confidence_level         FLOAT          NOT NULL DEFAULT 0.95,
        gap_strategy             VARCHAR(40)    NOT NULL DEFAULT 'missing_review',
        training_period_start    VARCHAR(16)    NULL,
        training_period_end      VARCHAR(16)    NULL,
        validation_period_start  VARCHAR(16)    NULL,
        validation_period_end    VARCHAR(16)    NULL,
        total_months             INT            NOT NULL DEFAULT 0,
        mae                      FLOAT          NULL,
        rmse                     FLOAT          NULL,
        wape                     FLOAT          NULL,
        mape                     FLOAT          NULL,
        smape                    FLOAT          NULL,
        bias                     FLOAT          NULL,
        stability_score          FLOAT          NULL,
        composite_score          FLOAT          NULL,
        rank_order               INT            NULL,
        is_recommended           BIT            NOT NULL DEFAULT 0,
        folds                    INT            NOT NULL DEFAULT 0,
        train_months             INT            NOT NULL DEFAULT 0,
        metric_flags_json        NVARCHAR(MAX)  NOT NULL DEFAULT N'{}',
        selection_scores_json    NVARCHAR(MAX)  NOT NULL DEFAULT N'{}',
        selection_rationale      NVARCHAR(MAX)  NOT NULL DEFAULT N'',
        parameters_json          NVARCHAR(MAX)  NOT NULL DEFAULT N'{}',
        warnings_json            NVARCHAR(MAX)  NOT NULL DEFAULT N'[]',
        created_at               VARCHAR(40)    NOT NULL,
        CONSTRAINT FK_ModelEvaluations_Datasets FOREIGN KEY (dataset_id)
            REFERENCES dbo.Datasets(dataset_id) ON DELETE CASCADE
    );
    CREATE INDEX IX_ModelEvaluations_DS_Run ON dbo.ModelEvaluations(dataset_id, run_id);
    CREATE INDEX IX_ModelEvaluations_RunId ON dbo.ModelEvaluations(run_id);
END;
GO

IF OBJECT_ID(N'dbo.ForecastResults', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.ForecastResults (
        forecast_id        BIGINT         IDENTITY(1,1) NOT NULL PRIMARY KEY,
        run_id             VARCHAR(128)   NOT NULL,
        dataset_id         VARCHAR(128)   NOT NULL,
        eval_id            INT            NULL,
        model_id           VARCHAR(64)    NOT NULL,
        model_name         NVARCHAR(128)  NOT NULL,
        step               INT            NULL,
        target_period      VARCHAR(16)    NOT NULL,
        actual_revenue     FLOAT          NULL,
        predicted_revenue  FLOAT          NOT NULL,
        lower_bound        FLOAT          NULL,
        upper_bound        FLOAT          NULL,
        residual           FLOAT          NULL,
        confidence_level   FLOAT          NULL,
        is_holdout         BIT            NOT NULL DEFAULT 0,
        created_at         VARCHAR(40)    NOT NULL,
        CONSTRAINT FK_ForecastResults_Datasets FOREIGN KEY (dataset_id)
            REFERENCES dbo.Datasets(dataset_id) ON DELETE CASCADE,
        CONSTRAINT FK_ForecastResults_ModelEvaluations FOREIGN KEY (eval_id)
            REFERENCES dbo.ModelEvaluations(eval_id)
    );
    CREATE INDEX IX_ForecastResults_DS_Run_Period ON dbo.ForecastResults(dataset_id, run_id, target_period);
END;
GO

IF OBJECT_ID(N'dbo.AnalysisHistory', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.AnalysisHistory (
        history_id     VARCHAR(128)    NOT NULL PRIMARY KEY,
        dataset_id     VARCHAR(128)    NOT NULL,
        dataset_name   NVARCHAR(255)   NOT NULL,
        action_type    VARCHAR(32)     NOT NULL,
        export_format  VARCHAR(32)     NULL,
        date_range     NVARCHAR(80)    NULL,
        summary        NVARCHAR(1000)  NOT NULL,
        details_json   NVARCHAR(MAX)   NOT NULL DEFAULT N'{}',
        created_at     VARCHAR(40)     NOT NULL,
        CONSTRAINT FK_AnalysisHistory_Datasets FOREIGN KEY (dataset_id)
            REFERENCES dbo.Datasets(dataset_id) ON DELETE CASCADE
    );
    CREATE INDEX IX_AnalysisHistory_DS_Created ON dbo.AnalysisHistory(dataset_id, created_at DESC);
    CREATE INDEX IX_AnalysisHistory_ActionType ON dbo.AnalysisHistory(action_type);
END;
GO
