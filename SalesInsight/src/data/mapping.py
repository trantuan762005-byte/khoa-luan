"""Smart column mapping engine for heterogeneous retail sales datasets."""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Dict, List, Optional, Sequence, Tuple

from config import CANONICAL_COLUMNS, COLUMN_MAPPING_ALIASES, REQUIRED_COLUMNS


def _normalize_header(name: str) -> str:
    """Normalize a column header for accent-insensitive, punctuation-insensitive matching."""
    text = unicodedata.normalize("NFKD", str(name or "").strip())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.lower()
    text = re.sub(r"[^a-z0-9]+", "_", text).strip("_")
    return text


def _compact_header(name: str) -> str:
    """Remove separators completely for compact alias comparison."""
    return _normalize_header(name).replace("_", "")


def suggest_column_mapping(source_columns: Sequence[str]) -> Dict[str, Optional[str]]:
    """Automatically suggest mappings from source headers to the 9 canonical fields.

    Returns a dictionary keyed by every canonical column name; value is the
    matched source column name or None if no confident match was found.
    Never maps the same source column to multiple canonical targets.
    """
    used_sources: set[str] = set()
    mapping: Dict[str, Optional[str]] = {col: None for col in CANONICAL_COLUMNS}

    normalized_sources: List[Tuple[str, str, str]] = [
        (src, _normalize_header(src), _compact_header(src)) for src in source_columns
    ]

    # Pass 1: exact normalized or compact alias match
    for canonical in CANONICAL_COLUMNS:
        aliases = COLUMN_MAPPING_ALIASES.get(canonical, [])
        norm_aliases = {_normalize_header(a) for a in aliases}
        compact_aliases = {_compact_header(a) for a in aliases}
        norm_canonical = _normalize_header(canonical)
        compact_canonical = _compact_header(canonical)
        norm_aliases.add(norm_canonical)
        compact_aliases.add(compact_canonical)

        for src, norm_src, compact_src in normalized_sources:
            if src in used_sources:
                continue
            if norm_src in norm_aliases or compact_src in compact_aliases:
                mapping[canonical] = src
                used_sources.add(src)
                break

    # Pass 2: token containment fallback for descriptive headers (e.g., "Item Unit Price (USD)")
    for canonical in CANONICAL_COLUMNS:
        if mapping[canonical] is not None:
            continue
        aliases = sorted(
            {_normalize_header(a) for a in COLUMN_MAPPING_ALIASES.get(canonical, [])}
            | {_normalize_header(canonical)},
            key=len,
            reverse=True,
        )
        for src, norm_src, _ in normalized_sources:
            if src in used_sources or not norm_src:
                continue
            src_tokens = set(norm_src.split("_"))
            matched = False
            for alias in aliases:
                if len(alias) < 3:
                    continue
                alias_tokens = set(alias.split("_"))
                if alias_tokens and alias_tokens.issubset(src_tokens):
                    matched = True
                    break
            if matched:
                mapping[canonical] = src
                used_sources.add(src)
                break

    return mapping


def validate_column_mapping(
    mapping: Dict[str, Optional[str]],
    source_columns: Sequence[str],
) -> Dict[str, Any]:
    """Validate completeness, existence, and uniqueness of a user-edited mapping.

    Returns a structured dict:
        {
            "is_valid": bool,
            "missing_required": List[str],
            "unknown_sources": List[str],
            "duplicate_sources": Dict[str, List[str]],
            "mapped_optional": List[str],
        }
    """
    source_set = set(source_columns)
    missing_required: List[str] = []
    unknown_sources: List[str] = []
    reverse_map: Dict[str, List[str]] = {}
    mapped_optional: List[str] = []

    for canonical in CANONICAL_COLUMNS:
        src = mapping.get(canonical)
        if not src:
            if canonical in REQUIRED_COLUMNS:
                missing_required.append(canonical)
            continue
        if src not in source_set:
            unknown_sources.append(f"{canonical} -> {src}")
        reverse_map.setdefault(src, []).append(canonical)
        if canonical not in REQUIRED_COLUMNS:
            mapped_optional.append(canonical)

    duplicate_sources = {
        src: targets for src, targets in reverse_map.items() if len(targets) > 1
    }

    is_valid = (
        len(missing_required) == 0
        and len(unknown_sources) == 0
        and len(duplicate_sources) == 0
    )

    return {
        "is_valid": is_valid,
        "missing_required": missing_required,
        "unknown_sources": unknown_sources,
        "duplicate_sources": duplicate_sources,
        "mapped_optional": mapped_optional,
    }


def apply_column_mapping_df(
    df: Any,
    mapping: Dict[str, Optional[str]],
    *,
    keep_unmapped: bool = False,
) -> Any:
    """Rename mapped DataFrame columns to SalesInsight's canonical schema.

    Raises ValueError if required fields are missing or mapping is invalid.
    """
    validation = validate_column_mapping(mapping, list(df.columns))
    if not validation["is_valid"]:
        details = []
        if validation["missing_required"]:
            details.append(f"Thiếu trường bắt buộc: {', '.join(validation['missing_required'])}")
        if validation["unknown_sources"]:
            details.append(f"Cột nguồn không tồn tại: {', '.join(validation['unknown_sources'])}")
        if validation["duplicate_sources"]:
            dup_str = ", ".join(
                f"{src} ({'/'.join(targets)})"
                for src, targets in validation["duplicate_sources"].items()
            )
            details.append(f"Một cột nguồn bị ánh xạ trùng lặp: {dup_str}")
        raise ValueError(" | ".join(details))

    rename_dict: Dict[str, str] = {}
    selected_sources: List[str] = []
    for canonical in CANONICAL_COLUMNS:
        src = mapping.get(canonical)
        if src:
            rename_dict[src] = canonical
            selected_sources.append(src)

    if keep_unmapped:
        result = df.copy(deep=True).rename(columns=rename_dict)
    else:
        result = df[selected_sources].copy(deep=True).rename(columns=rename_dict)
    return result
