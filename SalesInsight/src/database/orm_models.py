"""Relational schema specification & lazy SQLAlchemy 2.0 ORM Models for SQL Server (Phase 9).

9 core business tables + 1 schema migration tracking table:
    1. Datasets
    2. Categories
    3. Products
    4. Customers
    5. SalesTransactions
    6. ETLHistory
    7. ModelEvaluations
    8. ForecastResults
    9. AnalysisHistory
    + SchemaMigrations
"""

from __future__ import annotations

from typing import Any, Dict, Tuple

SCHEMA_TABLES: Tuple[str, ...] = (
    "Datasets",
    "Categories",
    "Products",
    "Customers",
    "SalesTransactions",
    "ETLHistory",
    "ModelEvaluations",
    "ForecastResults",
    "AnalysisHistory",
    "SchemaMigrations",
)

ERD_MERMAID = """erDiagram
    Datasets ||--o{ SalesTransactions : contains
    Datasets ||--o{ ETLHistory : audits
    Datasets ||--o{ ModelEvaluations : evaluates
    Datasets ||--o{ ForecastResults : forecasts
    Datasets ||--o{ AnalysisHistory : logs
    Categories ||--o{ Products : classifies
    Products ||--o{ SalesTransactions : sold_in
    Customers ||--o{ SalesTransactions : places
    ModelEvaluations ||--o{ ForecastResults : produces

    Datasets {
        nvarchar dataset_id PK
        nvarchar dataset_name
        nvarchar source_file_name
        nvarchar content_hash
        int raw_row_count
        int clean_row_count
        float quality_score
        nvarchar revenue_mode
    }
    Categories {
        int category_id PK
        nvarchar category_name UK
    }
    Products {
        int product_id PK
        nvarchar stock_code
        nvarchar product_name
        int category_id FK
    }
    Customers {
        int customer_id PK
        nvarchar external_customer_id UK
        nvarchar country
    }
    SalesTransactions {
        bigint transaction_id PK
        nvarchar dataset_id FK
        nvarchar invoice_no
        datetime2 invoice_date
        int product_id FK
        int customer_id FK
        nvarchar country
        float quantity
        float unit_price
        float line_revenue
        bit is_cancelled
        bit is_return
        bit is_outlier
        nvarchar year_month
    }
    ETLHistory {
        nvarchar processing_id PK
        nvarchar dataset_id FK
        nvarchar status
        int input_rows
        int output_rows
        int dropped_rows
        float quality_score
    }
    ModelEvaluations {
        int eval_id PK
        nvarchar run_id
        nvarchar dataset_id FK
        nvarchar model_id
        float mae
        float rmse
        float wape
        float mape
        float smape
        float bias
        int rank_order
        bit is_recommended
    }
    ForecastResults {
        bigint forecast_id PK
        nvarchar run_id
        nvarchar dataset_id FK
        int eval_id FK
        nvarchar model_id
        nvarchar target_period
        float actual_revenue
        float predicted_revenue
        float lower_bound
        float upper_bound
        bit is_holdout
    }
    AnalysisHistory {
        nvarchar history_id PK
        nvarchar dataset_id FK
        nvarchar action_type
        nvarchar export_format
        nvarchar summary
        nvarchar created_at
    }
"""


def build_orm_models() -> Tuple[Any, Dict[str, Any]]:
    """Build SQLAlchemy 2.0 Declarative ORM classes lazily (safe when sqlalchemy is absent)."""
    import sqlalchemy as sa
    from sqlalchemy.orm import DeclarativeBase, relationship

    class Base(DeclarativeBase):
        pass

    class DatasetORM(Base):
        __tablename__ = "Datasets"

        dataset_id = sa.Column(sa.String(128), primary_key=True)
        dataset_name = sa.Column(sa.Unicode(255), nullable=False)
        source_file_name = sa.Column(sa.Unicode(255), nullable=False)
        file_type = sa.Column(sa.String(16), nullable=False)
        file_size_bytes = sa.Column(sa.BigInteger, nullable=False, default=0)
        encoding = sa.Column(sa.String(32), nullable=True)
        delimiter = sa.Column(sa.String(8), nullable=True)
        selected_sheet = sa.Column(sa.Unicode(128), nullable=True)
        storage_mode = sa.Column(sa.String(32), nullable=False, default="sql_server")
        raw_path = sa.Column(sa.Unicode(512), nullable=False, default="")
        processed_path = sa.Column(sa.Unicode(512), nullable=True)
        content_hash = sa.Column(sa.String(64), nullable=False, index=True)
        raw_row_count = sa.Column(sa.Integer, nullable=False, default=0)
        clean_row_count = sa.Column(sa.Integer, nullable=False, default=0)
        column_count = sa.Column(sa.Integer, nullable=False, default=0)
        quality_score = sa.Column(sa.Float, nullable=True)
        revenue_mode = sa.Column(sa.String(32), nullable=False, default="NET")
        date_start = sa.Column(sa.String(32), nullable=True)
        date_end = sa.Column(sa.String(32), nullable=True)
        month_count = sa.Column(sa.Integer, nullable=False, default=0)
        has_category = sa.Column(sa.Boolean, nullable=False, default=False)
        has_region = sa.Column(sa.Boolean, nullable=False, default=False)
        has_customer = sa.Column(sa.Boolean, nullable=False, default=False)
        has_invoice_no = sa.Column(sa.Boolean, nullable=False, default=False)
        has_stock_code = sa.Column(sa.Boolean, nullable=False, default=False)
        column_mapping_json = sa.Column(sa.UnicodeText, nullable=False, default="{}")
        cleaning_config_json = sa.Column(sa.UnicodeText, nullable=False, default="{}")
        latest_processing_id = sa.Column(sa.String(128), nullable=True)
        created_at = sa.Column(sa.String(40), nullable=False)
        updated_at = sa.Column(sa.String(40), nullable=False, index=True)

        transactions = relationship("SalesTransactionORM", back_populates="dataset", cascade="all, delete-orphan")
        etl_runs = relationship("ETLHistoryORM", back_populates="dataset", cascade="all, delete-orphan")

    class CategoryORM(Base):
        __tablename__ = "Categories"

        category_id = sa.Column(sa.Integer, primary_key=True, autoincrement=True)
        category_name = sa.Column(sa.Unicode(150), nullable=False, unique=True, index=True)
        created_at = sa.Column(sa.String(40), nullable=False)

    class ProductORM(Base):
        __tablename__ = "Products"
        __table_args__ = (
            sa.UniqueConstraint("stock_code", "product_name", name="uq_products_sku_name"),
        )

        product_id = sa.Column(sa.Integer, primary_key=True, autoincrement=True)
        stock_code = sa.Column(sa.Unicode(64), nullable=False, default="", index=True)
        product_name = sa.Column(sa.Unicode(255), nullable=False, index=True)
        category_id = sa.Column(sa.Integer, sa.ForeignKey("Categories.category_id", ondelete="SET NULL"), nullable=True, index=True)
        created_at = sa.Column(sa.String(40), nullable=False)

    class CustomerORM(Base):
        __tablename__ = "Customers"

        customer_id = sa.Column(sa.Integer, primary_key=True, autoincrement=True)
        external_customer_id = sa.Column(sa.Unicode(128), nullable=False, unique=True, index=True)
        country = sa.Column(sa.Unicode(128), nullable=True, index=True)
        created_at = sa.Column(sa.String(40), nullable=False)

    class SalesTransactionORM(Base):
        __tablename__ = "SalesTransactions"
        __table_args__ = (
            sa.Index("ix_sales_ds_date", "dataset_id", "invoice_date"),
            sa.Index("ix_sales_ds_yearmonth", "dataset_id", "year_month"),
            sa.Index("ix_sales_ds_product", "dataset_id", "product_id"),
            sa.Index("ix_sales_ds_country", "dataset_id", "country"),
        )

        transaction_id = sa.Column(sa.BigInteger, primary_key=True, autoincrement=True)
        dataset_id = sa.Column(sa.String(128), sa.ForeignKey("Datasets.dataset_id", ondelete="CASCADE"), nullable=False, index=True)
        invoice_no = sa.Column(sa.Unicode(64), nullable=True, index=True)
        invoice_date = sa.Column(sa.DateTime, nullable=False)
        product_id = sa.Column(sa.Integer, sa.ForeignKey("Products.product_id"), nullable=True)
        customer_id = sa.Column(sa.Integer, sa.ForeignKey("Customers.customer_id"), nullable=True)
        country = sa.Column(sa.Unicode(128), nullable=True)
        quantity = sa.Column(sa.Float, nullable=False)
        unit_price = sa.Column(sa.Float, nullable=False)
        line_revenue = sa.Column(sa.Float, nullable=False)
        is_cancelled = sa.Column(sa.Boolean, nullable=False, default=False)
        is_return = sa.Column(sa.Boolean, nullable=False, default=False)
        record_status = sa.Column(sa.String(32), nullable=False, default="SALE")
        is_outlier = sa.Column(sa.Boolean, nullable=False, default=False)
        year = sa.Column(sa.Integer, nullable=False)
        month = sa.Column(sa.Integer, nullable=False)
        quarter = sa.Column(sa.Integer, nullable=False)
        year_month = sa.Column(sa.String(7), nullable=False)
        day_of_week = sa.Column(sa.String(16), nullable=True)
        is_weekend = sa.Column(sa.Boolean, nullable=False, default=False)

        dataset = relationship("DatasetORM", back_populates="transactions")

    class ETLHistoryORM(Base):
        __tablename__ = "ETLHistory"
        __table_args__ = (
            sa.Index("ix_etl_ds_started", "dataset_id", "started_at"),
        )

        processing_id = sa.Column(sa.String(128), primary_key=True)
        dataset_id = sa.Column(sa.String(128), sa.ForeignKey("Datasets.dataset_id", ondelete="CASCADE"), nullable=False, index=True)
        status = sa.Column(sa.String(24), nullable=False)
        started_at = sa.Column(sa.String(40), nullable=False)
        finished_at = sa.Column(sa.String(40), nullable=False)
        duration_ms = sa.Column(sa.Integer, nullable=False, default=0)
        input_rows = sa.Column(sa.Integer, nullable=False, default=0)
        output_rows = sa.Column(sa.Integer, nullable=False, default=0)
        dropped_rows = sa.Column(sa.Integer, nullable=False, default=0)
        warning_rows = sa.Column(sa.Integer, nullable=False, default=0)
        rules_json = sa.Column(sa.UnicodeText, nullable=False, default="{}")
        mapping_json = sa.Column(sa.UnicodeText, nullable=False, default="{}")
        quality_score = sa.Column(sa.Float, nullable=True)
        error_message = sa.Column(sa.UnicodeText, nullable=True)
        log_json = sa.Column(sa.UnicodeText, nullable=False, default="[]")

        dataset = relationship("DatasetORM", back_populates="etl_runs")

    class ModelEvaluationORM(Base):
        __tablename__ = "ModelEvaluations"
        __table_args__ = (
            sa.Index("ix_modeleval_ds_run", "dataset_id", "run_id"),
        )

        eval_id = sa.Column(sa.Integer, primary_key=True, autoincrement=True)
        run_id = sa.Column(sa.String(128), nullable=False, index=True)
        dataset_id = sa.Column(sa.String(128), sa.ForeignKey("Datasets.dataset_id", ondelete="CASCADE"), nullable=False, index=True)
        model_id = sa.Column(sa.String(64), nullable=False)
        model_name = sa.Column(sa.Unicode(128), nullable=False)
        status = sa.Column(sa.String(24), nullable=False)
        skip_reason = sa.Column(sa.UnicodeText, nullable=True)
        validation_method = sa.Column(sa.String(40), nullable=False, default="rolling_origin")
        horizon = sa.Column(sa.Integer, nullable=False, default=3)
        confidence_level = sa.Column(sa.Float, nullable=False, default=0.95)
        gap_strategy = sa.Column(sa.String(40), nullable=False, default="missing_review")
        training_period_start = sa.Column(sa.String(16), nullable=True)
        training_period_end = sa.Column(sa.String(16), nullable=True)
        validation_period_start = sa.Column(sa.String(16), nullable=True)
        validation_period_end = sa.Column(sa.String(16), nullable=True)
        total_months = sa.Column(sa.Integer, nullable=False, default=0)
        mae = sa.Column(sa.Float, nullable=True)
        rmse = sa.Column(sa.Float, nullable=True)
        wape = sa.Column(sa.Float, nullable=True)
        mape = sa.Column(sa.Float, nullable=True)
        smape = sa.Column(sa.Float, nullable=True)
        bias = sa.Column(sa.Float, nullable=True)
        stability_score = sa.Column(sa.Float, nullable=True)
        composite_score = sa.Column(sa.Float, nullable=True)
        rank_order = sa.Column(sa.Integer, nullable=True)
        is_recommended = sa.Column(sa.Boolean, nullable=False, default=False)
        folds = sa.Column(sa.Integer, nullable=False, default=0)
        train_months = sa.Column(sa.Integer, nullable=False, default=0)
        metric_flags_json = sa.Column(sa.UnicodeText, nullable=False, default="{}")
        selection_scores_json = sa.Column(sa.UnicodeText, nullable=False, default="{}")
        selection_rationale = sa.Column(sa.UnicodeText, nullable=False, default="")
        parameters_json = sa.Column(sa.UnicodeText, nullable=False, default="{}")
        warnings_json = sa.Column(sa.UnicodeText, nullable=False, default="[]")
        created_at = sa.Column(sa.String(40), nullable=False)

    class ForecastResultORM(Base):
        __tablename__ = "ForecastResults"
        __table_args__ = (
            sa.Index("ix_fc_ds_run_period", "dataset_id", "run_id", "target_period"),
        )

        forecast_id = sa.Column(sa.BigInteger, primary_key=True, autoincrement=True)
        run_id = sa.Column(sa.String(128), nullable=False, index=True)
        dataset_id = sa.Column(sa.String(128), sa.ForeignKey("Datasets.dataset_id", ondelete="CASCADE"), nullable=False, index=True)
        eval_id = sa.Column(sa.Integer, sa.ForeignKey("ModelEvaluations.eval_id"), nullable=True)
        model_id = sa.Column(sa.String(64), nullable=False)
        model_name = sa.Column(sa.Unicode(128), nullable=False)
        step = sa.Column(sa.Integer, nullable=True)
        target_period = sa.Column(sa.String(16), nullable=False)
        actual_revenue = sa.Column(sa.Float, nullable=True)
        predicted_revenue = sa.Column(sa.Float, nullable=False)
        lower_bound = sa.Column(sa.Float, nullable=True)
        upper_bound = sa.Column(sa.Float, nullable=True)
        residual = sa.Column(sa.Float, nullable=True)
        confidence_level = sa.Column(sa.Float, nullable=True)
        is_holdout = sa.Column(sa.Boolean, nullable=False, default=False)
        created_at = sa.Column(sa.String(40), nullable=False)

    class AnalysisHistoryORM(Base):
        __tablename__ = "AnalysisHistory"
        __table_args__ = (
            sa.Index("ix_ah_ds_created", "dataset_id", "created_at"),
        )

        history_id = sa.Column(sa.String(128), primary_key=True)
        dataset_id = sa.Column(sa.String(128), sa.ForeignKey("Datasets.dataset_id", ondelete="CASCADE"), nullable=False, index=True)
        dataset_name = sa.Column(sa.Unicode(255), nullable=False)
        action_type = sa.Column(sa.String(32), nullable=False, index=True)
        export_format = sa.Column(sa.String(32), nullable=True)
        date_range = sa.Column(sa.Unicode(80), nullable=True)
        summary = sa.Column(sa.Unicode(1000), nullable=False)
        details_json = sa.Column(sa.UnicodeText, nullable=False, default="{}")
        created_at = sa.Column(sa.String(40), nullable=False)

    class SchemaMigrationORM(Base):
        __tablename__ = "SchemaMigrations"

        version = sa.Column(sa.String(64), primary_key=True)
        description = sa.Column(sa.Unicode(255), nullable=False)
        checksum = sa.Column(sa.String(64), nullable=False)
        applied_at = sa.Column(sa.String(40), nullable=False)

    models = {
        "Datasets": DatasetORM,
        "Categories": CategoryORM,
        "Products": ProductORM,
        "Customers": CustomerORM,
        "SalesTransactions": SalesTransactionORM,
        "ETLHistory": ETLHistoryORM,
        "ModelEvaluations": ModelEvaluationORM,
        "ForecastResults": ForecastResultORM,
        "AnalysisHistory": AnalysisHistoryORM,
        "SchemaMigrations": SchemaMigrationORM,
    }
    return Base, models
