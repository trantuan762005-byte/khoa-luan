-- ============================================================================
-- SalesInsight — Read-Only SQL Verification & Reconciliation Queries
-- Use after running ETL / Forecasting to audit accounting integrity.
-- ============================================================================

-- 1. Row count overview across all 10 tables
SELECT 'Datasets' AS TableName, COUNT(*) AS RowCount FROM dbo.Datasets
UNION ALL SELECT 'Categories', COUNT(*) FROM dbo.Categories
UNION ALL SELECT 'Products', COUNT(*) FROM dbo.Products
UNION ALL SELECT 'Customers', COUNT(*) FROM dbo.Customers
UNION ALL SELECT 'SalesTransactions', COUNT(*) FROM dbo.SalesTransactions
UNION ALL SELECT 'ETLHistory', COUNT(*) FROM dbo.ETLHistory
UNION ALL SELECT 'ModelEvaluations', COUNT(*) FROM dbo.ModelEvaluations
UNION ALL SELECT 'ForecastResults', COUNT(*) FROM dbo.ForecastResults
UNION ALL SELECT 'AnalysisHistory', COUNT(*) FROM dbo.AnalysisHistory
UNION ALL SELECT 'SchemaMigrations', COUNT(*) FROM dbo.SchemaMigrations;

-- 2. Reconcile Gross Revenue - Return Value = Net Revenue (excluding cancelled invoices)
SELECT
    dataset_id,
    year_month,
    SUM(CASE WHEN is_cancelled = 0 AND is_return = 0 AND line_revenue > 0 THEN line_revenue ELSE 0 END) AS GrossRevenue,
    SUM(CASE WHEN is_cancelled = 0 AND is_return = 1 THEN ABS(line_revenue) ELSE 0 END) AS ReturnValue,
    SUM(CASE WHEN is_cancelled = 0 THEN
            CASE WHEN is_return = 1 THEN -ABS(line_revenue)
                 WHEN line_revenue > 0 THEN line_revenue ELSE 0 END
        ELSE 0 END) AS NetRevenue,
    COUNT(DISTINCT CASE WHEN is_cancelled = 0 AND is_return = 0 THEN invoice_no END) AS ValidOrders
FROM dbo.SalesTransactions
GROUP BY dataset_id, year_month
ORDER BY dataset_id, year_month;

-- 3. Applied schema migration versions
SELECT version, description, applied_at
FROM dbo.SchemaMigrations
ORDER BY version ASC;
