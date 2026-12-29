-- ============================================================================
-- SalesInsight — Additive, Non-Destructive SQL Server Migration (v002 & v003)
-- Safely upgrades earlier databases WITHOUT dropping tables or losing data.
-- ============================================================================

IF COL_LENGTH(N'dbo.ModelEvaluations', N'smape') IS NULL
    ALTER TABLE dbo.ModelEvaluations ADD smape FLOAT NULL;
GO

IF COL_LENGTH(N'dbo.ModelEvaluations', N'bias') IS NULL
    ALTER TABLE dbo.ModelEvaluations ADD bias FLOAT NULL;
GO

IF COL_LENGTH(N'dbo.ModelEvaluations', N'validation_period_start') IS NULL
    ALTER TABLE dbo.ModelEvaluations ADD validation_period_start VARCHAR(16) NULL;
GO

IF COL_LENGTH(N'dbo.ModelEvaluations', N'validation_period_end') IS NULL
    ALTER TABLE dbo.ModelEvaluations ADD validation_period_end VARCHAR(16) NULL;
GO

IF COL_LENGTH(N'dbo.ModelEvaluations', N'metric_flags_json') IS NULL
    ALTER TABLE dbo.ModelEvaluations ADD metric_flags_json NVARCHAR(MAX) NOT NULL CONSTRAINT DF_ME_MetricFlags DEFAULT N'{}';
GO

IF COL_LENGTH(N'dbo.ModelEvaluations', N'selection_scores_json') IS NULL
    ALTER TABLE dbo.ModelEvaluations ADD selection_scores_json NVARCHAR(MAX) NOT NULL CONSTRAINT DF_ME_SelScores DEFAULT N'{}';
GO

IF COL_LENGTH(N'dbo.ModelEvaluations', N'selection_rationale') IS NULL
    ALTER TABLE dbo.ModelEvaluations ADD selection_rationale NVARCHAR(MAX) NOT NULL CONSTRAINT DF_ME_SelRat DEFAULT N'';
GO

-- Record migration versions safely
IF OBJECT_ID(N'dbo.SchemaMigrations', N'U') IS NOT NULL
BEGIN
    IF NOT EXISTS (SELECT 1 FROM dbo.SchemaMigrations WHERE version = 'v001_initial_schema')
        INSERT INTO dbo.SchemaMigrations (version, description, checksum, applied_at)
        VALUES ('v001_initial_schema', N'Initial 9-table schema', 'sql_script_v001', CONVERT(VARCHAR(40), SYSUTCDATETIME(), 127));

    IF NOT EXISTS (SELECT 1 FROM dbo.SchemaMigrations WHERE version = 'v002_phase6_eval_columns')
        INSERT INTO dbo.SchemaMigrations (version, description, checksum, applied_at)
        VALUES ('v002_phase6_eval_columns', N'Phase 6 sMAPE, Bias & 5D selection columns', 'sql_script_v002', CONVERT(VARCHAR(40), SYSUTCDATETIME(), 127));

    IF NOT EXISTS (SELECT 1 FROM dbo.SchemaMigrations WHERE version = 'v003_analysis_history_indexes')
        INSERT INTO dbo.SchemaMigrations (version, description, checksum, applied_at)
        VALUES ('v003_analysis_history_indexes', N'AnalysisHistory & Forecast indexes', 'sql_script_v003', CONVERT(VARCHAR(40), SYSUTCDATETIME(), 127));
END;
GO
