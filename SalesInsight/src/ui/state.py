"""Centralized Streamlit Session State manager for SalesInsight.

Keeps active dataset metadata, cross-page filters, UI view states, and cache
signatures synchronized across page navigation without unnecessary reprocessing.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, MutableMapping, Optional, Tuple

import streamlit as st

# Namespaced Session State keys
KEY_ACTIVE_DATASET_ID = "si_active_dataset_id"
KEY_ACTIVE_DATASET_META = "si_active_dataset_meta"
KEY_FILTERS = "si_filters"
KEY_FILTER_SIGNATURE = "si_filter_signature"
KEY_CACHE_VERSION = "si_cache_version"
KEY_PAGE_VIEW_STATE = "si_page_view_state"
KEY_PAGE_ERRORS = "si_page_errors"
KEY_FORECAST_CONFIG = "si_forecast_config"
KEY_REPORT_CONFIG = "si_report_config"
KEY_ANALYTICS_DRILLDOWN = "si_analytics_drilldown"


@dataclass
class DatasetMeta:
    """Lightweight metadata for the currently selected dataset (no raw rows)."""

    dataset_id: Optional[str] = None
    dataset_name: str = ""
    source_file_name: str = ""
    file_type: str = ""
    row_count: int = 0
    date_start: Optional[str] = None
    date_end: Optional[str] = None
    month_count: int = 0
    data_hash: str = ""
    revenue_mode: str = "NET"
    has_category: bool = False
    has_region: bool = False
    has_customer: bool = False
    has_invoice_no: bool = False
    has_stock_code: bool = False
    processing_id: Optional[str] = None
    quality_score: Optional[float] = None
    storage_mode: str = "local"
    categories: List[str] = field(default_factory=list)
    regions: List[str] = field(default_factory=list)
    products: List[str] = field(default_factory=list)

    @property
    def is_loaded(self) -> bool:
        return bool(self.dataset_id)


DEFAULT_FILTERS: Dict[str, Any] = {
    "date_start": None,
    "date_end": None,
    "categories": [],
    "regions": [],
    "products": [],
}

DEFAULT_FORECAST_CONFIG: Dict[str, Any] = {
    "horizon": 3,
    "validation_method": "rolling_origin",
    "selected_models": ["naive", "moving_average", "ses", "holt_linear", "arima"],
    "confidence_level": 0.95,
}

DEFAULT_REPORT_CONFIG: Dict[str, Any] = {
    "sections": [
        "executive_summary",
        "sales_performance",
        "revenue_analysis",
        "forecast_results",
        "model_evaluation",
        "business_recommendations",
    ],
    "author_name": "",
    "management_note": "",
}

VALID_VIEW_MODES = ("auto", "empty", "loading", "error")


def _get_store(store: Optional[MutableMapping[str, Any]] = None) -> MutableMapping[str, Any]:
    """Allow passing an explicit mapping for unit tests outside Streamlit runtime."""
    return store if store is not None else st.session_state


def compute_filter_signature(filters: Dict[str, Any]) -> str:
    """Create a deterministic SHA-256 prefix representing the active filter state."""
    normalized = {
        "date_start": str(filters.get("date_start") or ""),
        "date_end": str(filters.get("date_end") or ""),
        "categories": sorted(str(x) for x in filters.get("categories", [])),
        "regions": sorted(str(x) for x in filters.get("regions", [])),
        "products": sorted(str(x) for x in filters.get("products", [])),
    }
    payload = json.dumps(normalized, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:16]


def init_session_state(store: Optional[MutableMapping[str, Any]] = None) -> None:
    """Idempotently initialize all SalesInsight session state keys.

    Safe to call on every page rerun: existing values are never overwritten.
    """
    s = _get_store(store)
    if KEY_ACTIVE_DATASET_ID not in s:
        s[KEY_ACTIVE_DATASET_ID] = None
    if KEY_ACTIVE_DATASET_META not in s:
        s[KEY_ACTIVE_DATASET_META] = None
    if KEY_FILTERS not in s:
        s[KEY_FILTERS] = dict(DEFAULT_FILTERS)
    if KEY_FILTER_SIGNATURE not in s:
        s[KEY_FILTER_SIGNATURE] = compute_filter_signature(s[KEY_FILTERS])
    if KEY_CACHE_VERSION not in s:
        s[KEY_CACHE_VERSION] = 0
    if KEY_PAGE_VIEW_STATE not in s:
        s[KEY_PAGE_VIEW_STATE] = {}
    if KEY_PAGE_ERRORS not in s:
        s[KEY_PAGE_ERRORS] = {}
    if KEY_FORECAST_CONFIG not in s:
        s[KEY_FORECAST_CONFIG] = {
            **DEFAULT_FORECAST_CONFIG,
            "selected_models": list(DEFAULT_FORECAST_CONFIG["selected_models"]),
        }
    if KEY_REPORT_CONFIG not in s:
        s[KEY_REPORT_CONFIG] = {
            **DEFAULT_REPORT_CONFIG,
            "sections": list(DEFAULT_REPORT_CONFIG["sections"]),
        }
    if KEY_ANALYTICS_DRILLDOWN not in s:
        s[KEY_ANALYTICS_DRILLDOWN] = {"category": None, "product": None}


def get_active_dataset(store: Optional[MutableMapping[str, Any]] = None) -> Optional[DatasetMeta]:
    """Return active dataset metadata if loaded, otherwise None."""
    s = _get_store(store)
    init_session_state(s)
    raw = s.get(KEY_ACTIVE_DATASET_META)
    if isinstance(raw, DatasetMeta):
        return raw if raw.is_loaded else None
    if isinstance(raw, dict) and raw.get("dataset_id"):
        meta = DatasetMeta(**raw)
        return meta if meta.is_loaded else None
    return None


def set_active_dataset(
    meta: DatasetMeta,
    store: Optional[MutableMapping[str, Any]] = None,
) -> bool:
    """Set the active dataset and bump cache_version ONLY when the dataset changes.

    Returns True if the dataset changed (triggering dependent filter pruning).
    """
    s = _get_store(store)
    init_session_state(s)
    current = get_active_dataset(s)
    changed = (
        current is None
        or current.dataset_id != meta.dataset_id
        or current.data_hash != meta.data_hash
    )
    s[KEY_ACTIVE_DATASET_ID] = meta.dataset_id
    s[KEY_ACTIVE_DATASET_META] = asdict(meta)

    if changed:
        s[KEY_CACHE_VERSION] = int(s.get(KEY_CACHE_VERSION, 0)) + 1
        # Keep existing filter selections if still valid for the new dataset
        current_filters = dict(s[KEY_FILTERS])
        valid_categories = set(meta.categories)
        valid_regions = set(meta.regions)
        valid_products = set(meta.products)
        current_filters["categories"] = [
            c for c in current_filters.get("categories", []) if c in valid_categories
        ]
        current_filters["regions"] = [
            r for r in current_filters.get("regions", []) if r in valid_regions
        ]
        current_filters["products"] = [
            p for p in current_filters.get("products", []) if p in valid_products
        ]
        s[KEY_FILTERS] = current_filters
        s[KEY_FILTER_SIGNATURE] = compute_filter_signature(current_filters)
        s[KEY_ANALYTICS_DRILLDOWN] = {"category": None, "product": None}
    return changed


def clear_active_dataset(store: Optional[MutableMapping[str, Any]] = None) -> None:
    """Clear the selected dataset and reset dependent filter values cleanly."""
    s = _get_store(store)
    init_session_state(s)
    if s.get(KEY_ACTIVE_DATASET_ID) is not None:
        s[KEY_CACHE_VERSION] = int(s.get(KEY_CACHE_VERSION, 0)) + 1
    s[KEY_ACTIVE_DATASET_ID] = None
    s[KEY_ACTIVE_DATASET_META] = None
    s[KEY_FILTERS] = dict(DEFAULT_FILTERS)
    s[KEY_FILTER_SIGNATURE] = compute_filter_signature(DEFAULT_FILTERS)
    s[KEY_ANALYTICS_DRILLDOWN] = {"category": None, "product": None}


def get_filters(store: Optional[MutableMapping[str, Any]] = None) -> Dict[str, Any]:
    """Return a shallow copy of the current cross-page filter dictionary."""
    s = _get_store(store)
    init_session_state(s)
    filters = s[KEY_FILTERS]
    return {
        "date_start": filters.get("date_start"),
        "date_end": filters.get("date_end"),
        "categories": list(filters.get("categories", [])),
        "regions": list(filters.get("regions", [])),
        "products": list(filters.get("products", [])),
    }


def update_filters(
    updates: Dict[str, Any],
    store: Optional[MutableMapping[str, Any]] = None,
) -> bool:
    """Merge filter updates into Session State only if values actually changed.

    Returns True if the filter signature changed.
    """
    s = _get_store(store)
    init_session_state(s)
    merged = get_filters(s)
    for key in DEFAULT_FILTERS:
        if key in updates:
            val = updates[key]
            merged[key] = list(val) if isinstance(val, (list, tuple, set)) else val
    new_sig = compute_filter_signature(merged)
    old_sig = s.get(KEY_FILTER_SIGNATURE, "")
    if new_sig != old_sig:
        s[KEY_FILTERS] = merged
        s[KEY_FILTER_SIGNATURE] = new_sig
        return True
    return False


def reset_filters(store: Optional[MutableMapping[str, Any]] = None) -> None:
    """Reset all cross-page filters to defaults."""
    s = _get_store(store)
    init_session_state(s)
    s[KEY_FILTERS] = dict(DEFAULT_FILTERS)
    s[KEY_FILTER_SIGNATURE] = compute_filter_signature(DEFAULT_FILTERS)


def get_data_cache_key(store: Optional[MutableMapping[str, Any]] = None) -> Tuple[str, int, str]:
    """Return stable cache key tuple `(dataset_id, cache_version, filter_signature)`."""
    s = _get_store(store)
    init_session_state(s)
    dataset_id = str(s.get(KEY_ACTIVE_DATASET_ID) or "NONE")
    cache_version = int(s.get(KEY_CACHE_VERSION, 0))
    filter_sig = str(s.get(KEY_FILTER_SIGNATURE, ""))
    return (dataset_id, cache_version, filter_sig)


def get_dataset_capability_flags(store: Optional[MutableMapping[str, Any]] = None) -> Dict[str, bool]:
    """Expose honest schema capabilities of the active dataset."""
    meta = get_active_dataset(store)
    if meta is None:
        return {
            "is_loaded": False,
            "has_category": False,
            "has_region": False,
            "has_customer": False,
            "has_invoice_no": False,
        }
    return {
        "is_loaded": True,
        "has_category": meta.has_category,
        "has_region": meta.has_region,
        "has_customer": meta.has_customer,
        "has_invoice_no": meta.has_invoice_no,
    }


def set_page_view_mode(
    page_id: str,
    mode: str,
    store: Optional[MutableMapping[str, Any]] = None,
) -> None:
    """Persist per-page UI state mode ('auto', 'empty', 'loading', 'error')."""
    s = _get_store(store)
    init_session_state(s)
    if mode not in VALID_VIEW_MODES:
        raise ValueError(f"Unsupported view mode: {mode}")
    view_states = dict(s.get(KEY_PAGE_VIEW_STATE, {}))
    view_states[page_id] = mode
    s[KEY_PAGE_VIEW_STATE] = view_states


def get_page_view_mode(
    page_id: str,
    store: Optional[MutableMapping[str, Any]] = None,
) -> str:
    """Return active view mode for a given page (defaults to 'auto')."""
    s = _get_store(store)
    init_session_state(s)
    return str(s.get(KEY_PAGE_VIEW_STATE, {}).get(page_id, "auto"))


def resolve_effective_state(
    page_id: str,
    store: Optional[MutableMapping[str, Any]] = None,
) -> str:
    """Resolve what state a page should render: 'ready', 'empty', 'loading', or 'error'."""
    s = _get_store(store)
    init_session_state(s)
    # Explicit runtime error always takes precedence
    if page_id in s.get(KEY_PAGE_ERRORS, {}):
        return "error"
    override = get_page_view_mode(page_id, s)
    if override in ("empty", "loading", "error"):
        return override
    return "ready" if get_active_dataset(s) is not None else "empty"


def set_page_error(
    page_id: str,
    title: str,
    message: str,
    error_code: Optional[str] = None,
    suggestion: Optional[str] = None,
    store: Optional[MutableMapping[str, Any]] = None,
) -> None:
    """Record a structured recoverable error for a specific page."""
    s = _get_store(store)
    init_session_state(s)
    errors = dict(s.get(KEY_PAGE_ERRORS, {}))
    errors[page_id] = {
        "title": title,
        "message": message,
        "error_code": error_code,
        "suggestion": suggestion,
    }
    s[KEY_PAGE_ERRORS] = errors


def get_page_error(
    page_id: str,
    store: Optional[MutableMapping[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    """Return structured error payload for a page if present."""
    s = _get_store(store)
    init_session_state(s)
    return s.get(KEY_PAGE_ERRORS, {}).get(page_id)


def clear_page_error(
    page_id: str,
    store: Optional[MutableMapping[str, Any]] = None,
) -> None:
    """Clear any recorded error for a specific page."""
    s = _get_store(store)
    init_session_state(s)
    errors = dict(s.get(KEY_PAGE_ERRORS, {}))
    if page_id in errors:
        errors.pop(page_id, None)
        s[KEY_PAGE_ERRORS] = errors
    if get_page_view_mode(page_id, s) == "error":
        set_page_view_mode(page_id, "auto", s)
