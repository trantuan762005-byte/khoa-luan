"""Evidence-based Business Insights & Recommendation Engine (Phase 7).

Epistemic discipline:
    - Separates CONFIRMED DATA FACTS from UNVERIFIED HYPOTHESES and RECOMMENDED ACTIONS.
    - Never claims causation when data only exhibits correlation or period difference.
    - Never generates insights without concrete numeric evidence from actual records.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

INSIGHT_SEVERITIES = ("POSITIVE", "WARNING", "CRITICAL", "NEUTRAL")
INSIGHT_CATEGORIES = ("REVENUE", "PRODUCT", "CATEGORY", "FORECAST")


@dataclass
class BusinessInsight:
    """Structured evidence-based insight card contract."""

    insight_id: str
    category: str  # REVENUE | PRODUCT | CATEGORY | FORECAST
    severity: str  # POSITIVE | WARNING | CRITICAL | NEUTRAL
    title: str
    problem_description: str
    evidence_text: str
    impact_level: str  # Cao | Trung bình | Thấp
    possible_causes: List[str] = field(default_factory=list)
    recommended_actions: List[str] = field(default_factory=list)
    evidence_data: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def generate_insights_from_summaries(
    *,
    total_rows: int = 0,
    monthly_records: Optional[List[Dict[str, Any]]] = None,
    product_records: Optional[List[Dict[str, Any]]] = None,
    has_products: bool = False,
    category_records: Optional[List[Dict[str, Any]]] = None,
    has_categories: bool = False,
    forecast_run_summary: Optional[Dict[str, Any]] = None,
) -> List[BusinessInsight]:
    """Pure-Python deterministic rule engine producing strictly grounded insights."""
    insights: List[BusinessInsight] = []
    idx = 0

    def _next_id(prefix: str) -> str:
        nonlocal idx
        idx += 1
        return f"{prefix}_{idx:02d}"

    if total_rows <= 0:
        return [
            BusinessInsight(
                insight_id=_next_id("DATA"),
                category="REVENUE",
                severity="NEUTRAL",
                title="Chưa có dữ liệu giao dịch để sinh nhận định",
                problem_description="Không có bản ghi bán hàng hợp lệ trong phạm vi dữ liệu đang chọn.",
                evidence_text="Số bản ghi hợp lệ = 0.",
                impact_level="Thấp",
                possible_causes=["Chưa nạp bộ dữ liệu hoặc bộ lọc hiện tại quá hẹp."],
                recommended_actions=["Tải dữ liệu tại Data Management hoặc mở rộng bộ lọc ngày/danh mục."],
                evidence_data={"total_rows": 0},
            )
        ]

    # ── 1. REVENUE INSIGHTS ──
    months = list(monthly_records or [])
    if len(months) < 2:
        insights.append(
            BusinessInsight(
                insight_id=_next_id("REV"),
                category="REVENUE",
                severity="NEUTRAL",
                title="Chưa đủ kỳ thời gian để đánh giá tăng trưởng doanh thu",
                problem_description="Cần tối thiểu 2 tháng dữ liệu để tính tốc độ tăng trưởng MoM và nhận diện xu hướng.",
                evidence_text=f"Hiện chỉ có {len(months)} tháng dữ liệu (tổng {total_rows:,} dòng).",
                impact_level="Thấp",
                possible_causes=["Bộ dữ liệu mới chỉ ghi nhận trong phạm vi ngắn hoặc bộ lọc ngày đang giới hạn 1 tháng."],
                recommended_actions=["Bổ sung lịch sử bán hàng ≥ 6–24 tháng để phân tích xu hướng và mùa vụ chính xác."],
                evidence_data={"month_count": len(months), "total_rows": total_rows},
            )
        )
    else:
        latest = months[-1]
        prev = months[-2]
        cur_rev = float(latest.get("NetRevenue", 0.0))
        prev_rev = float(prev.get("NetRevenue", 0.0))
        cur_period = str(latest.get("Period", ""))
        prev_period = str(prev.get("Period", ""))
        delta = cur_rev - prev_rev
        growth_pct = ((delta / prev_rev) * 100.0) if prev_rev > 0 else None

        if growth_pct is not None:
            if growth_pct >= 10.0:
                sev, impact = "POSITIVE", "Cao" if growth_pct >= 20 else "Trung bình"
                title = f"Doanh thu tháng {cur_period} tăng mạnh {growth_pct:+.1f}% so với {prev_period}"
                desc = f"Doanh thu thuần tháng gần nhất tăng trưởng tích cực (+{delta:,.2f})."
                hyps = [
                    "Giả thuyết cần kiểm chứng: có chương trình khuyến mãi, ra mắt sản phẩm mới hoặc mùa cao điểm trong kỳ.",
                    "Giả thuyết cần kiểm chứng: sự tăng trưởng đến từ tăng số lượng đơn hàng hoặc tăng AOV.",
                ]
                actions = [
                    "Kiểm tra lại yếu tố đóng góp chính (sản phẩm/khu vực/AOV) để duy trì đà tăng.",
                    "Chuẩn bị tồn kho và kế hoạch vận hành nếu xu hướng tương tự lặp lại ở tháng tới.",
                ]
            elif growth_pct >= 0:
                sev, impact = "POSITIVE", "Thấp"
                title = f"Doanh thu tháng {cur_period} tăng nhẹ {growth_pct:+.1f}% so với {prev_period}"
                desc = f"Doanh thu thuần duy trì tăng nhẹ (+{delta:,.2f}) so với tháng liền trước."
                hyps = ["Giả thuyết cần kiểm chứng: nhu cầu thị trường duy trì ổn định trong kỳ."]
                actions = ["Theo dõi thêm danh mục chủ lực và thử nghiệm tối ưu giá trị đơn hàng trung bình (AOV)."]
            elif growth_pct <= -15.0:
                sev, impact = "CRITICAL", "Cao"
                title = f"Cảnh báo: Doanh thu tháng {cur_period} giảm sâu {growth_pct:.1f}% so với {prev_period}"
                desc = f"Doanh thu thuần giảm mạnh {delta:,.2f} trong một tháng — cần rà soát ngay."
                hyps = [
                    "Giả thuyết cần kiểm chứng: hụt nguồn cung / hết hàng ở các SKU chủ lực.",
                    "Giả thuyết cần kiểm chứng: tỷ lệ hủy đơn hoặc hoàn trả tăng đột biến, hoặc biến động mùa vụ.",
                ]
                actions = [
                    "Đối chiếu Return Value, đơn hủy và biến động từng danh mục trong tháng giảm.",
                    "Ưu tiên kiểm tra nhóm sản phẩm suy giảm mạnh nhất để triển khai biện pháp giữ chân khách hàng.",
                ]
            else:
                sev, impact = "WARNING", "Trung bình"
                title = f"Doanh thu tháng {cur_period} giảm {growth_pct:.1f}% so với {prev_period}"
                desc = f"Doanh thu thuần suy giảm nhẹ ({delta:,.2f}) so với tháng liền trước."
                hyps = [
                    "Giả thuyết cần kiểm chứng: sức mua giảm tạm thời sau kỳ cao điểm hoặc biến động chu kỳ tháng.",
                ]
                actions = ["Theo dõi sát doanh thu đầu tháng tiếp theo và rà soát hiệu quả các sản phẩm chủ lực."]

            insights.append(
                BusinessInsight(
                    insight_id=_next_id("REV"),
                    category="REVENUE",
                    severity=sev,
                    title=title,
                    problem_description=desc,
                    evidence_text=(
                        f"Net Revenue {cur_period} = {cur_rev:,.2f}; {prev_period} = {prev_rev:,.2f} "
                        f"(Chênh lệch: {delta:+,.2f}; Tăng trưởng MoM: {growth_pct:+.2f}%)."
                    ),
                    impact_level=impact,
                    possible_causes=hyps,
                    recommended_actions=actions,
                    evidence_data={
                        "current_period": cur_period,
                        "previous_period": prev_period,
                        "current_revenue": round(cur_rev, 2),
                        "previous_revenue": round(prev_rev, 2),
                        "delta": round(delta, 2),
                        "growth_pct": round(growth_pct, 2),
                    },
                )
            )

        # Peak & Lowest months
        peak = max(months, key=lambda m: float(m.get("NetRevenue", 0.0)))
        low = min(months, key=lambda m: float(m.get("NetRevenue", 0.0)))
        peak_val = float(peak.get("NetRevenue", 0.0))
        low_val = float(low.get("NetRevenue", 0.0))
        ratio_txt = f" (gấp {peak_val / low_val:.2f} lần tháng thấp nhất)" if low_val > 0 else ""

        insights.append(
            BusinessInsight(
                insight_id=_next_id("REV"),
                category="REVENUE",
                severity="NEUTRAL",
                title=f"Đỉnh doanh thu tại {peak['Period']} và đáy tại {low['Period']}",
                problem_description="Chênh lệch giữa tháng cao điểm và tháng thấp điểm phản ánh mức độ biến động chu kỳ kinh doanh.",
                evidence_text=(
                    f"Cao nhất: {peak['Period']} ({peak_val:,.2f}) · "
                    f"Thấp nhất: {low['Period']} ({low_val:,.2f}){ratio_txt}."
                ),
                impact_level="Trung bình",
                possible_causes=[
                    "Giả thuyết cần kiểm chứng: yếu tố mùa vụ, lễ tết, hoặc số ngày bán hàng khác nhau giữa các tháng.",
                ],
                recommended_actions=[
                    "Lập kế hoạch tồn kho và ngân sách tiếp thị linh hoạt theo nhịp cao điểm/thấp điểm lịch sử.",
                    "Thiết kế chương trình kích cầu phù hợp vào các tháng có lịch sử doanh thu thấp.",
                ],
                evidence_data={
                    "peak_period": str(peak["Period"]),
                    "peak_revenue": round(peak_val, 2),
                    "low_period": str(low["Period"]),
                    "low_revenue": round(low_val, 2),
                },
            )
        )

        # Overall trend comparison (first half vs second half)
        mid = len(months) // 2
        first_avg = sum(float(m.get("NetRevenue", 0.0)) for m in months[:mid]) / max(1, mid)
        second_avg = sum(float(m.get("NetRevenue", 0.0)) for m in months[mid:]) / max(1, len(months) - mid)
        if first_avg > 0:
            trend_pct = ((second_avg - first_avg) / first_avg) * 100.0
            if trend_pct >= 5.0:
                t_sev, t_label = "POSITIVE", "mở rộng"
            elif trend_pct <= -5.0:
                t_sev, t_label = "WARNING", "suy giảm"
            else:
                t_sev, t_label = "NEUTRAL", "đi ngang"
            insights.append(
                BusinessInsight(
                    insight_id=_next_id("REV"),
                    category="REVENUE",
                    severity=t_sev,
                    title=f"Xu hướng trung hạn đang {t_label} ({trend_pct:+.1f}%)",
                    problem_description="So sánh mức doanh thu trung bình tháng giữa nửa sau và nửa đầu giai đoạn phân tích.",
                    evidence_text=(
                        f"Trung bình nửa đầu ({len(months[:mid])} tháng): {first_avg:,.2f}/tháng · "
                        f"Trung bình nửa sau ({len(months[mid:])} tháng): {second_avg:,.2f}/tháng."
                    ),
                    impact_level="Cao" if abs(trend_pct) >= 15 else "Trung bình",
                    possible_causes=[
                        "Giả thuyết cần kiểm chứng: thay đổi quy mô khách hàng, danh mục sản phẩm hoặc áp lực cạnh tranh theo thời gian.",
                    ],
                    recommended_actions=[
                        "Đưa xu hướng này vào mục tiêu doanh thu quý tới và đối chiếu với kết quả dự báo.",
                    ],
                    evidence_data={
                        "first_half_avg": round(first_avg, 2),
                        "second_half_avg": round(second_avg, 2),
                        "trend_pct": round(trend_pct, 2),
                    },
                )
            )

    # ── 2. PRODUCT INSIGHTS ──
    products = list(product_records or [])
    if not has_products or not products:
        insights.append(
            BusinessInsight(
                insight_id=_next_id("PRD"),
                category="PRODUCT",
                severity="NEUTRAL",
                title="Không có đủ dữ liệu sản phẩm để tạo Product Insights",
                problem_description="Bộ dữ liệu hiện tại không có bản ghi sản phẩm hợp lệ.",
                evidence_text="Số sản phẩm hợp lệ = 0.",
                impact_level="Thấp",
                possible_causes=["Thiếu cột Product hoặc toàn bộ giá trị bị lọc bỏ."],
                recommended_actions=["Kiểm tra lại ánh xạ cột Product tại Data Management."],
            )
        )
    else:
        sorted_p = sorted(products, key=lambda r: float(r.get("NetRevenue", 0.0)), reverse=True)
        top_p = sorted_p[0]
        share_top = float(top_p.get("ContributionPct", 0.0))
        insights.append(
            BusinessInsight(
                insight_id=_next_id("PRD"),
                category="PRODUCT",
                severity="POSITIVE" if share_top < 40.0 else "WARNING",
                title=f"Sản phẩm dẫn đầu: {top_p['Product']} ({share_top:.1f}% doanh thu)",
                problem_description=(
                    "Doanh thu tập trung cao vào một sản phẩm — tiềm ẩn rủi ro phụ thuộc."
                    if share_top >= 40.0
                    else "Sản phẩm đóng góp doanh thu cao nhất và giữ vai trò đầu tàu."
                ),
                evidence_text=(
                    f"{top_p['Product']}: Net Revenue = {float(top_p['NetRevenue']):,.2f} "
                    f"({share_top:.2f}% tổng doanh thu; Số lượng bán: {float(top_p.get('Quantity', 0)):,.0f})."
                ),
                impact_level="Cao",
                possible_causes=[
                    "Giả thuyết cần kiểm chứng: sản phẩm có nhu cầu lặp lại cao hoặc biên tiếp thị nổi trội.",
                ],
                recommended_actions=[
                    "Đảm bảo mức tồn kho an toàn cho sản phẩm dẫn đầu.",
                    "Đẩy mạnh bán chéo (cross-sell) để mở rộng tỷ trọng cho các sản phẩm tiềm năng khác."
                    if share_top >= 40.0
                    else "Sử dụng sản phẩm dẫn đầu làm mũi nhọn thu hút khách hàng mua kèm.",
                ],
                evidence_data=dict(top_p),
            )
        )

        # Declining & Growing products
        declining = [p for p in products if p.get("RevenueDelta") is not None and float(p["RevenueDelta"]) < 0]
        declining.sort(key=lambda r: float(r["RevenueDelta"]))
        if declining:
            worst = declining[0]
            insights.append(
                BusinessInsight(
                    insight_id=_next_id("PRD"),
                    category="PRODUCT",
                    severity="WARNING",
                    title=f"Phát hiện {len(declining)} sản phẩm suy giảm doanh thu",
                    problem_description=f"Suy giảm mạnh nhất là '{worst['Product']}' giữa nửa sau và nửa đầu giai đoạn.",
                    evidence_text=(
                        f"{worst['Product']}: chênh lệch {float(worst['RevenueDelta']):+,.2f} "
                        f"(Net Revenue tích lũy: {float(worst['NetRevenue']):,.2f})."
                    ),
                    impact_level="Trung bình",
                    possible_causes=[
                        "Giả thuyết cần kiểm chứng: giảm nhu cầu theo mùa, cạnh tranh về giá, hết hàng hoặc đánh giá chất lượng giảm.",
                    ],
                    recommended_actions=[
                        "Kiểm tra tồn kho, giá bán và tỷ lệ hoàn trả của nhóm 3–5 sản phẩm suy giảm lớn nhất.",
                        "Cân nhắc khuyến mãi xả hàng hoặc tái định vị đối với sản phẩm giảm kéo dài.",
                    ],
                    evidence_data={"declining_count": len(declining), "worst_product": str(worst["Product"]), "worst_delta": float(worst["RevenueDelta"])},
                )
            )

        growing = [p for p in products if p.get("RevenueDelta") is not None and float(p["RevenueDelta"]) > 0]
        growing.sort(key=lambda r: float(r["RevenueDelta"]), reverse=True)
        if growing:
            best_g = growing[0]
            insights.append(
                BusinessInsight(
                    insight_id=_next_id("PRD"),
                    category="PRODUCT",
                    severity="POSITIVE",
                    title=f"Sản phẩm tăng trưởng tốt nhất: {best_g['Product']}",
                    problem_description=f"Có {len(growing)} sản phẩm ghi nhận tăng trưởng doanh thu giữa 2 nửa kỳ.",
                    evidence_text=(
                        f"{best_g['Product']}: tăng thêm +{float(best_g['RevenueDelta']):,.2f} "
                        f"(tổng Net Revenue: {float(best_g['NetRevenue']):,.2f})."
                    ),
                    impact_level="Trung bình",
                    possible_causes=[
                        "Giả thuyết cần kiểm chứng: hiệu ứng truyền miệng, chiến dịch bán hàng hiệu quả hoặc xu hướng tiêu dùng mới.",
                    ],
                    recommended_actions=[
                        "Tăng nguồn cung và ưu tiên hiển thị cho nhóm sản phẩm đang mở rộng tốt.",
                    ],
                    evidence_data={"growing_count": len(growing), "best_product": str(best_g["Product"]), "best_delta": float(best_g["RevenueDelta"])},
                )
            )

        low_tail = [p for p in products if float(p.get("ContributionPct", 0.0)) < 2.0]
        if len(low_tail) >= 3:
            tail_share = sum(float(p.get("ContributionPct", 0.0)) for p in low_tail)
            insights.append(
                BusinessInsight(
                    insight_id=_next_id("PRD"),
                    category="PRODUCT",
                    severity="NEUTRAL",
                    title=f"{len(low_tail)} sản phẩm đóng góp thấp (< 2% mỗi sản phẩm)",
                    problem_description="Nhóm sản phẩm đuôi dài chiếm tỷ lệ số lượng SKU cao nhưng đóng góp doanh thu hạn chế.",
                    evidence_text=f"Tổng tỷ trọng của {len(low_tail)} sản phẩm này = {tail_share:.2f}% tổng Net Revenue.",
                    impact_level="Thấp",
                    possible_causes=[
                        "Giả thuyết cần kiểm chứng: sản phẩm ngách, mới ra mắt hoặc vòng quay tồn kho chậm.",
                    ],
                    recommended_actions=[
                        "Phân loại nhóm mới ra mắt để nuôi dưỡng và xem xét tinh gọn SKU bán chậm kéo dài.",
                    ],
                    evidence_data={"low_tail_count": len(low_tail), "tail_share_pct": round(tail_share, 2)},
                )
            )

    # ── 3. CATEGORY INSIGHTS ──
    categories = list(category_records or [])
    if not has_categories or not categories:
        insights.append(
            BusinessInsight(
                insight_id=_next_id("CAT"),
                category="CATEGORY",
                severity="NEUTRAL",
                title="Không có dữ liệu Category để sinh nhận định danh mục",
                problem_description="Dataset hiện tại không chứa trường Category (danh mục sản phẩm).",
                evidence_text="has_category = False.",
                impact_level="Thấp",
                possible_causes=["Dữ liệu nguồn chưa phân loại danh mục hàng hóa."],
                recommended_actions=["Ánh xạ cột Category hoặc bổ sung bảng phân loại sản phẩm nếu muốn theo dõi theo ngành hàng."],
            )
        )
    else:
        sorted_c = sorted(categories, key=lambda r: float(r.get("NetRevenue", 0.0)), reverse=True)
        lead = sorted_c[0]
        lead_share = float(lead.get("ContributionPct", 0.0))
        lead_growth = lead.get("GrowthPct")
        growth_note = f"; tăng trưởng {float(lead_growth):+.1f}%" if lead_growth is not None else ""
        insights.append(
            BusinessInsight(
                insight_id=_next_id("CAT"),
                category="CATEGORY",
                severity="POSITIVE" if lead_share < 60.0 else "WARNING",
                title=f"Danh mục chủ lực: {lead['Category']} ({lead_share:.1f}% doanh thu)",
                problem_description=(
                    "Mức độ tập trung cao vào một danh mục chính — cần theo dõi rủi ro ngành hàng."
                    if lead_share >= 60.0
                    else "Danh mục giữ vai trò trụ cột doanh thu của doanh nghiệp."
                ),
                evidence_text=(
                    f"{lead['Category']}: Net Revenue = {float(lead['NetRevenue']):,.2f} "
                    f"({lead_share:.2f}% tỷ trọng{growth_note})."
                ),
                impact_level="Cao",
                possible_causes=[
                    "Giả thuyết cần kiểm chứng: lợi thế nguồn hàng, thương hiệu hoặc biên nhu cầu tự nhiên của ngành hàng.",
                ],
                recommended_actions=[
                    "Duy trì trải nghiệm và độ sẵn có của danh mục chủ lực, đồng thời phát triển danh mục thứ 2–3 để giảm rủi ro phụ thuộc.",
                ],
                evidence_data=dict(lead),
            )
        )

        dec_cats = [c for c in categories if c.get("GrowthPct") is not None and float(c["GrowthPct"]) < -5.0]
        if dec_cats:
            dec_cats.sort(key=lambda r: float(r["GrowthPct"]))
            dc = dec_cats[0]
            insights.append(
                BusinessInsight(
                    insight_id=_next_id("CAT"),
                    category="CATEGORY",
                    severity="WARNING",
                    title=f"Danh mục '{dc['Category']}' có dấu hiệu suy giảm ({float(dc['GrowthPct']):.1f}%)",
                    problem_description=f"Có {len(dec_cats)} danh mục suy giảm trên 5% giữa 2 nửa kỳ.",
                    evidence_text=(
                        f"{dc['Category']}: tăng trưởng {float(dc['GrowthPct']):+.2f}%; "
                        f"tỷ trọng hiện tại {float(dc.get('ContributionPct', 0)):.2f}%."
                    ),
                    impact_level="Cao" if float(dc.get("ContributionPct", 0)) >= 20 else "Trung bình",
                    possible_causes=[
                        "Giả thuyết cần kiểm chứng: dịch chuyển thị hiếu, thay đổi giá bán hoặc thiếu hàng ở SKU chủ lực trong danh mục.",
                    ],
                    recommended_actions=[
                        "Rà soát hiệu suất từng sản phẩm bên trong danh mục suy giảm để xác định điểm nghẽn cụ thể.",
                    ],
                    evidence_data=dict(dc),
                )
            )

    # ── 4. FORECAST INSIGHTS ──
    if not forecast_run_summary or not forecast_run_summary.get("future_forecasts"):
        insights.append(
            BusinessInsight(
                insight_id=_next_id("FCT"),
                category="FORECAST",
                severity="NEUTRAL",
                title="Chưa có kết quả dự báo để tạo Forecast Insights",
                problem_description="Chưa ghi nhận phiên huấn luyện dự báo hoàn chỉnh cho bộ dữ liệu đang chọn.",
                evidence_text="forecast_results = 0 bản ghi.",
                impact_level="Thấp",
                possible_causes=["Chưa chạy huấn luyện tại module Revenue Forecasting."],
                recommended_actions=["Mở Revenue Forecasting để chạy mô hình và quay lại xem nhận định xu hướng 3 tháng tới."],
            )
        )
    else:
        f_rows = sorted(forecast_run_summary["future_forecasts"], key=lambda r: str(r["target_period"]))
        best_model = str(forecast_run_summary.get("best_model_name") or "Mô hình tốt nhất")
        last_actual = float(months[-1]["NetRevenue"]) if months else None
        ref_baseline = last_actual if (last_actual is not None and last_actual > 0) else float(f_rows[0]["predicted_revenue"])

        growth_months = []
        decline_months = []
        prev_point = ref_baseline
        for r in f_rows:
            val = float(r["predicted_revenue"])
            if val > prev_point:
                growth_months.append(str(r["target_period"]))
            elif val < prev_point:
                decline_months.append(str(r["target_period"]))
            prev_point = val

        avg_fc = sum(float(r["predicted_revenue"]) for r in f_rows) / len(f_rows)
        delta_pct = ((avg_fc - ref_baseline) / ref_baseline) * 100.0 if ref_baseline > 0 else None

        if any(float(r["predicted_revenue"]) < 0 for r in f_rows):
            f_sev, f_impact = "CRITICAL", "Cao"
            f_title = "Cảnh báo rủi ro: Dự báo xuất hiện giá trị doanh thu âm"
            f_desc = f"Mô hình {best_model} dự báo ít nhất một tháng tới mang giá trị âm."
        elif delta_pct is not None and delta_pct <= -10.0:
            f_sev, f_impact = "CRITICAL", "Cao"
            f_title = f"Cảnh báo: Doanh thu dự kiến giảm {delta_pct:.1f}% trong {len(f_rows)} tháng tới"
            f_desc = f"Mức dự báo trung bình theo {best_model} thấp hơn rõ rệt so với tháng gần nhất."
        elif delta_pct is not None and delta_pct < 0:
            f_sev, f_impact = "WARNING", "Trung bình"
            f_title = f"Dự báo doanh thu điều chỉnh giảm nhẹ ({delta_pct:.1f}%)"
            f_desc = f"Theo {best_model}, doanh thu bình quân {len(f_rows)} tháng tới giảm nhẹ so với kỳ hiện tại."
        else:
            f_sev, f_impact = "POSITIVE", "Trung bình"
            txt_pct = f" ({delta_pct:+.1f}%)" if delta_pct is not None else ""
            f_title = f"Triển vọng dự báo {len(f_rows)} tháng tới tích cực{txt_pct}"
            f_desc = f"Theo mô hình {best_model}, doanh thu dự kiến duy trì ổn định hoặc tăng trưởng."

        ev_parts = [f"Mô hình: {best_model}", f"TB dự báo: {avg_fc:,.2f}/tháng"]
        if last_actual is not None:
            ev_parts.append(f"Tháng thực tế gần nhất: {last_actual:,.2f}")
        if growth_months:
            ev_parts.append(f"Tháng dự kiến tăng: {', '.join(growth_months)}")
        if decline_months:
            ev_parts.append(f"Tháng dự kiến giảm: {', '.join(decline_months)}")
        best_wape = forecast_run_summary.get("best_wape")
        if best_wape is not None:
            ev_parts.append(f"WAPE kiểm định: {float(best_wape):.2f}%")

        insights.append(
            BusinessInsight(
                insight_id=_next_id("FCT"),
                category="FORECAST",
                severity=f_sev,
                title=f_title,
                problem_description=f_desc,
                evidence_text=" · ".join(ev_parts) + ".",
                impact_level=f_impact,
                possible_causes=[
                    "Giả thuyết cần kiểm chứng: phản ánh quy luật xu hướng/mùa vụ lịch sử trong tập dữ liệu huấn luyện (chưa tính biến cố thị trường tương lai).",
                ],
                recommended_actions=[
                    "Dùng vùng Prediction Interval để lập kịch bản thận trọng / cơ sở / lạc quan cho ngân sách & tồn kho.",
                    "Cập nhật dự báo định kỳ hàng tháng khi phát sinh dữ liệu bán hàng mới."
                    + (" Kiểm tra thêm nguyên nhân giảm và rà soát độ tin cậy mô hình." if f_sev in ("CRITICAL", "WARNING") else ""),
                ],
                evidence_data={
                    "best_model": best_model,
                    "horizon": len(f_rows),
                    "avg_forecast": round(avg_fc, 2),
                    "last_actual": round(last_actual, 2) if last_actual is not None else None,
                    "delta_pct": round(delta_pct, 2) if delta_pct is not None else None,
                    "growth_months": growth_months,
                    "decline_months": decline_months,
                    "best_wape": best_wape,
                },
            )
        )

        # Risk alert when WAPE is high (> 25%)
        if best_wape is not None and float(best_wape) > 25.0:
            insights.append(
                BusinessInsight(
                    insight_id=_next_id("FCT"),
                    category="FORECAST",
                    severity="WARNING",
                    title=f"Độ bất định dự báo cao (WAPE = {float(best_wape):.1f}%)",
                    problem_description="Sai số kiểm định vượt ngưỡng 25% — cần thận trọng khi dựa hoàn toàn vào điểm dự báo.",
                    evidence_text=f"Mô hình tốt nhất ({best_model}) đạt WAPE = {float(best_wape):.2f}% trên tập kiểm định.",
                    impact_level="Cao",
                    possible_causes=[
                        "Giả thuyết cần kiểm chứng: chuỗi doanh thu biến động mạnh, còn ngoại lai lớn hoặc lịch sử quá ngắn.",
                    ],
                    recommended_actions=[
                        "Ưu tiên lập kế hoạch theo dải khoảng tin cậy (Lower–Upper Bound) thay vì một con số cố định.",
                        "Rà soát lại dữ liệu bất thường tại Data Management và bổ sung thêm lịch sử nếu có.",
                    ],
                    evidence_data={"best_wape": float(best_wape), "best_model": best_model},
                )
            )

    return insights


def generate_business_insights(
    processed_df: Any,
    forecast_run: Optional[Any] = None,
) -> List[BusinessInsight]:
    """High-level wrapper computing summaries from real Processed Data & optional ForecastRunResult."""
    from src.analytics import (
        aggregate_revenue_by_period,
        analyze_categories,
        analyze_products,
    )

    if processed_df is None or len(processed_df) == 0:
        return generate_insights_from_summaries(total_rows=0)

    monthly_df = aggregate_revenue_by_period(processed_df, granularity="monthly")
    monthly_records = monthly_df.to_dict(orient="records") if len(monthly_df) > 0 else []

    prod_res = analyze_products(processed_df, top_n=10)
    product_records = prod_res["summary"].to_dict(orient="records") if prod_res["available"] else []

    cat_res = analyze_categories(processed_df)
    category_records = cat_res["summary"].to_dict(orient="records") if cat_res["available"] else []

    fc_summary: Optional[Dict[str, Any]] = None
    if forecast_run is not None and getattr(forecast_run, "best_model_id", None):
        best_future = [
            r for r in forecast_run.future_forecasts if r.get("model_id") == forecast_run.best_model_id
        ]
        best_eval = next(
            (e for e in forecast_run.evaluations if e.get("model_id") == forecast_run.best_model_id),
            None,
        )
        fc_summary = {
            "best_model_id": forecast_run.best_model_id,
            "best_model_name": forecast_run.best_model_name,
            "best_wape": best_eval.get("wape") if best_eval else None,
            "future_forecasts": best_future,
        }

    return generate_insights_from_summaries(
        total_rows=len(processed_df),
        monthly_records=monthly_records,
        product_records=product_records,
        has_products=bool(prod_res["available"]),
        category_records=category_records,
        has_categories=bool(cat_res["available"]),
        forecast_run_summary=fc_summary,
    )
