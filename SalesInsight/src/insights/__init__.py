"""Automated evidence-based Business Insights engine (Phase 7)."""

from src.insights.generator import (
    INSIGHT_CATEGORIES,
    INSIGHT_SEVERITIES,
    BusinessInsight,
    generate_business_insights,
    generate_insights_from_summaries,
)

__all__ = [
    "INSIGHT_CATEGORIES",
    "INSIGHT_SEVERITIES",
    "BusinessInsight",
    "generate_business_insights",
    "generate_insights_from_summaries",
]
