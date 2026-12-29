"""Database and dataset storage repositories (Local SQLite/CSV & SQL Server — Phase 9)."""

from src.database.connection import (
    DatabaseConnectionError,
    DatabaseConnectionManager,
    SQLServerConfig,
    load_env_file,
)
from src.database.migrations import (
    MIGRATION_STEPS,
    LocalMigrationRunner,
    SQLServerMigrationRunner,
)
from src.database.orm_models import ERD_MERMAID, SCHEMA_TABLES, build_orm_models
from src.database.service import DatabaseService
from src.database.sqlserver_repository import SQLServerDatasetRepository
from src.database.storage import (
    BaseDatasetRepository,
    LocalDatasetRepository,
    StorageError,
    get_repository,
    serialize_json,
)
from src.database.validation import (
    DataValidationError,
    validate_analysis_history_entry,
    validate_dataset_record,
    validate_etl_run_record,
    validate_identifier,
    validate_transaction_row,
)

__all__ = [
    "BaseDatasetRepository",
    "DataValidationError",
    "DatabaseConnectionError",
    "DatabaseConnectionManager",
    "DatabaseService",
    "ERD_MERMAID",
    "LocalDatasetRepository",
    "LocalMigrationRunner",
    "MIGRATION_STEPS",
    "SCHEMA_TABLES",
    "SQLServerConfig",
    "SQLServerDatasetRepository",
    "SQLServerMigrationRunner",
    "StorageError",
    "build_orm_models",
    "get_repository",
    "load_env_file",
    "serialize_json",
    "validate_analysis_history_entry",
    "validate_dataset_record",
    "validate_etl_run_record",
    "validate_identifier",
    "validate_transaction_row",
]
