"""Phase 10 Final QA, End-to-End Integration, Error Handling & Security Tests."""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

import config
from src.data.loader import DataLoadError, detect_csv_delimiter, detect_csv_encoding, validate_upload_file
from src.database.validation import DataValidationError, validate_identifier
from src.forecasting.evaluation import compute_error_metrics, rank_evaluated_models
from src.insights.generator import generate_insights_from_summaries
from src.reports.csv_export import build_forecast_csv_bytes, build_model_metrics_csv_bytes

ROOT = Path(__file__).resolve().parents[1]


def test_navigation_pages_and_unique_widget_keys() -> None:
    page_targets = {p.page_path for p in config.PAGES}
    actual_pages = {"app.py"} | {f"pages/{p.name}" for p in (ROOT / "pages").glob("*.py")}
    assert page_targets == actual_pages

    seen: dict[str, str] = {}
    for py_file in sorted(ROOT.rglob("*.py")):
        if "tests" in py_file.parts:
            continue
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                for kw in node.keywords:
                    if kw.arg == "key" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                        k = kw.value.value
                        assert k not in seen, f"Duplicate key '{k}' in {py_file} and {seen[k]}"
                        seen[k] = str(py_file)


def test_security_baseline_no_secrets_and_safe_config_files() -> None:
    assert (ROOT / ".env.example").exists()
    assert (ROOT / ".gitignore").exists()
    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert ".env" in gitignore

    secret_patterns = [
        re.compile(r"AIza[0-9A-Za-z\-_]{35}"),
        re.compile(r"sk-[0-9A-Za-z]{20,}"),
        re.compile(r"ghp_[0-9A-Za-z]{30,}"),
        re.compile(r"SQLSERVER_PASSWORD\s*=\s*['\"](?!YOUR_)[A-Za-z0-9!@#$%^&*]{6,}['\"]"),
    ]
    for py_file in sorted(ROOT.rglob("*.py")):
        if "tests" in py_file.parts:
            continue
        content = py_file.read_text(encoding="utf-8")
        for pat in secret_patterns:
            assert not pat.search(content), f"Potential hardcoded secret in {py_file}"

    # Verify SQL identifier injection attempt is blocked
    with pytest.raises(DataValidationError):
        validate_identifier("x'; DELETE FROM Datasets;--")


def test_error_handling_for_invalid_uploads_and_sample_dataset() -> None:
    with pytest.raises(DataLoadError):
        validate_upload_file("malware.exe", b"abc")
    with pytest.raises(DataLoadError):
        validate_upload_file("empty.csv", b"")
    assert validate_upload_file("sales.csv", b"a,b\n1,2\n") == "csv"

    sample_path = config.SAMPLE_DATA_PATH
    assert sample_path.exists()
    raw_bytes = sample_path.read_bytes()
    enc = detect_csv_encoding(raw_bytes)
    delim = detect_csv_delimiter(raw_bytes[:4096].decode(enc, errors="replace"))
    assert enc in ("utf-8", "utf-8-sig", "cp1258", "cp1252", "latin-1")
    assert delim in (",", ";", "\t", "|")


def test_full_end_to_end_pipeline_when_data_stack_installed() -> None:
    pd = pytest.importorskip("pandas")
    from src.analytics import analyze_categories, analyze_products, calculate_kpis, normalize_processed_dataframe
    from src.data.loader import load_dataset_bytes
    from src.data.mapping import suggest_column_mapping
    from src.data.models import CleaningConfig
    from src.data.pipeline import run_etl_pipeline
    from src.database.storage import LocalDatasetRepository
    from src.forecasting.pipeline import run_forecast_pipeline
    from src.insights import generate_business_insights
    from src.reports.context import build_report_context

    raw_bytes = config.SAMPLE_DATA_PATH.read_bytes()
    raw_df, insp = load_dataset_bytes(config.SAMPLE_DATA_PATH.name, raw_bytes)
    mapping, _ = suggest_column_mapping(list(raw_df.columns))
    assert {"InvoiceDate", "Product", "Quantity", "UnitPrice"}.issubset({k for k, v in mapping.items() if v})

    # ETL into isolated temp local repo
    import tempfile
    from src.data.models import DatasetRecord

    with tempfile.TemporaryDirectory() as td:
        repo = LocalDatasetRepository(
            db_path=Path(td) / "e2e.db",
            raw_dir=Path(td) / "raw",
            processed_dir=Path(td) / "proc",
        )
        ds = DatasetRecord(
            dataset_id="ds_e2e",
            dataset_name="E2E Sample",
            source_file_name=insp.file_name,
            file_type=insp.file_type,
            file_size_bytes=insp.file_size_bytes,
            encoding=insp.encoding,
            delimiter=insp.delimiter,
            selected_sheet=insp.selected_sheet,
            storage_mode="local",
            raw_path="",
            processed_path=None,
            content_hash=insp.content_hash,
            raw_row_count=insp.row_count,
            clean_row_count=0,
            column_count=insp.column_count,
            quality_score=None,
            revenue_mode="NET",
            date_start=None,
            date_end=None,
            month_count=0,
            has_category=bool(mapping.get("Category")),
            has_region=bool(mapping.get("Country")),
            has_customer=bool(mapping.get("CustomerID")),
            has_invoice_no=bool(mapping.get("InvoiceNo")),
            has_stock_code=bool(mapping.get("StockCode")),
            column_mapping_json="{}",
            cleaning_config_json="{}",
            created_at="2026-01-01T00:00:00+00:00",
            updated_at="2026-01-01T00:00:00+00:00",
        )
        repo.save_raw_dataset(ds, raw_bytes)
        etl_res = run_etl_pipeline("ds_e2e", raw_df, mapping, CleaningConfig(), repo)
        assert etl_res.success is True

        proc_df = normalize_processed_dataframe(repo.read_processed_df("ds_e2e"))
        kpis = calculate_kpis(proc_df)
        assert abs((kpis.gross_revenue - kpis.return_value) - kpis.net_revenue) < 0.05
        assert analyze_products(proc_df)["available"] is True
        assert isinstance(analyze_categories(proc_df)["available"], bool)

        fc_res = run_forecast_pipeline(
            dataset_id="ds_e2e",
            dataset_name="E2E Sample",
            processed_df=proc_df,
            selected_models=["naive", "moving_average", "ses"],
            horizon=3,
            validation_method="rolling_origin",
        )
        assert fc_res.best_model_id is not None
        assert build_forecast_csv_bytes(fc_res.future_forecasts).startswith(b"\xef\xbb\xbf")
        assert build_model_metrics_csv_bytes(fc_res.evaluations).startswith(b"\xef\xbb\xbf")

        insights = generate_business_insights(proc_df, forecast_run=fc_res)
        assert len(insights) >= 1

        ctx = build_report_context(
            dataset_record=repo.get_dataset("ds_e2e") or ds,
            processed_df=proc_df,
            raw_df=raw_df,
            etl_history=repo.list_etl_history("ds_e2e"),
            forecast_run=fc_res,
        )
        assert ctx.has_data is True


def test_pure_python_eval_insights_export_smoke() -> None:
    m = compute_error_metrics([100.0, 200.0], [110.0, 190.0], include_extended=True)
    assert m["mae"] == 10.0
    ranked = rank_evaluated_models([
        {"model_id": "ses", "model_name": "SES", "status": "SUCCESS", "mae": 10.0, "rmse": 10.0, "wape": 5.0, "smape": 5.0, "stability_score": 1.0, "folds": 2, "train_months": 12, "warnings": []}
    ])
    assert ranked[0]["rank_order"] == 1
    ins = generate_insights_from_summaries(total_rows=10, monthly_records=[{"Period": "2025-01", "NetRevenue": 100.0}, {"Period": "2025-02", "NetRevenue": 120.0}])
    assert any(i.severity == "POSITIVE" for i in ins)
