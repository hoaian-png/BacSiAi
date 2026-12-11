"""Khu vực 2 — Kết quả thực nghiệm (bảng số liệu rõ ràng, xử lý đồng hạng, tách thống kê dữ liệu)."""

from __future__ import annotations

from typing import List

import pandas as pd
import streamlit as st

from ung_dung.bo_nap_tai_nguyen import (
    get_confusion_matrix_path,
    load_dataset_stats,
    load_experiment_metrics,
)
from ung_dung.cau_hinh import ALL_MODELS_DISPLAY, DATASETS, MODELS


def _highlight_best_rows(df_display: pd.DataFrame, is_best_flags: List[bool]) -> pd.DataFrame:
    """Tô nền xanh ngọc nhạt cho các dòng đạt Macro F1 cao nhất theo từng bộ dữ liệu."""
    styles = pd.DataFrame("", index=df_display.index, columns=df_display.columns)
    for idx, is_best in enumerate(is_best_flags):
        if is_best:
            styles.iloc[idx, :] = "background-color: #D1FAE5; color: #065F46; font-weight: 600;"
    return styles


def render_khu_vuc_thuc_nghiem(default_dataset: str, default_model: str) -> None:
    """Hiển thị khu vực Kết quả thực nghiệm từ 09_ket_qua/."""
    st.subheader("Kết quả đánh giá mô hình")
    st.caption(
        "Chỉ số đánh giá chính là **Macro F1 (Test)** nhằm phản ánh công bằng trên tất cả nhóm bệnh."
    )
    with st.expander("Cách đọc các chỉ số", icon=":material/info:"):
        st.write("**Macro F1:** trung bình F1 của từng nhóm bệnh, mỗi nhóm có trọng số bằng nhau. "
                 "**Accuracy:** tỷ lệ mẫu dự đoán đúng. Cả hai nằm trong khoảng 0–1, càng cao càng tốt.")
        st.caption("Điểm trên tập test phản ánh kết quả thực nghiệm, không phải độ chính xác chẩn đoán trong thực tế.")

    df_raw = load_experiment_metrics()
    if df_raw is None or df_raw.empty:
        st.info(
            "Chưa có dữ liệu kết quả đánh giá trong `09_ket_qua/ket_qua_15_to_hop.csv`. "
            "Bảng số liệu và biểu đồ sẽ hiển thị tại đây sau khi hoàn tất huấn luyện."
        )
    else:
        # Bộ lọc theo bộ dữ liệu & tùy chọn Dummy Baseline
        col_f1, col_f2 = st.columns([2.5, 1.5])
        with col_f1:
            filter_options = ["all"] + [k for k in DATASETS if k in df_raw["dataset"].unique()]
            selected_ds = st.selectbox(
                "Lọc theo bộ dữ liệu:",
                options=filter_options,
                format_func=lambda k: "Tất cả bộ dữ liệu" if k == "all" else DATASETS[k]["ten_ngan"],
            )
        with col_f2:
            include_dummy = st.checkbox("Hiển thị mốc Dummy Baseline", value=True)

        df_filtered = df_raw.copy()
        if selected_ds != "all":
            df_filtered = df_filtered[df_filtered["dataset"] == selected_ds]
        if not include_dummy:
            df_filtered = df_filtered[df_filtered["model"] != "dummy_baseline"]

        if df_filtered.empty:
            st.info("Không có dòng dữ liệu nào khớp với bộ lọc hiện tại.")
        else:
            ranked = df_filtered[df_filtered["model"] != "dummy_baseline"]
            if not ranked.empty:
                summary_cols = st.columns(len(ranked["dataset"].unique()))
                for col, (ds, rows) in zip(summary_cols, ranked.groupby("dataset", sort=False)):
                    best = rows["test_macro_f1"].max()
                    winners = rows[rows["test_macro_f1"] >= best - 1e-9]
                    with col:
                        st.metric(
                            DATASETS.get(ds, {}).get("ten_ngan", ds),
                            f"{best:.4f}",
                            border=True,
                        )
                        st.caption("Macro F1 cao nhất · " + ", ".join(winners["model"].map(lambda m: ALL_MODELS_DISPLAY.get(m, m))))

            # Tính giá trị Macro F1 (Test) cao nhất trên từng bộ dữ liệu (xử lý đồng hạng)
            max_by_ds = df_filtered.groupby("dataset")["test_macro_f1"].transform("max")
            is_best_series = (df_filtered["test_macro_f1"] >= max_by_ds - 1e-9) & (
                df_filtered["model"] != "dummy_baseline"
            )

            df_view = pd.DataFrame(
                {
                    "Bộ dữ liệu": df_filtered["dataset"].map(
                        lambda k: DATASETS.get(k, {}).get("ten_ngan", k)
                    ),
                    "Mô hình": df_filtered["model"].map(
                        lambda k: ALL_MODELS_DISPLAY.get(k, k)
                    ),
                    "Macro F1 (Test)": df_filtered["test_macro_f1"].map(lambda v: f"{v:.4f}"),
                    "Accuracy (Test)": df_filtered["test_accuracy"].map(lambda v: f"{v:.4f}"),
                    "Top-3 Acc": df_filtered["test_top3_accuracy"].map(lambda v: f"{v:.4f}"),
                    "LogLoss": df_filtered["test_log_loss"].map(lambda v: f"{v:.4f}"),
                    "Brier": df_filtered["test_brier_score"].map(lambda v: f"{v:.4f}"),
                    "ECE (10 bins)": df_filtered["test_ece_10bins"].map(lambda v: f"{v:.4f}"),
                    "Macro F1 (Val)": df_filtered["val_macro_f1"].map(lambda v: f"{v:.4f}"),
                    "Fit thắng (s)": df_filtered["fit_winner_time_s"].map(lambda v: f"{v:.3f}"),
                    "Tổng tuning (s)": df_filtered["tuning_total_time_s"].map(lambda v: f"{v:.3f}"),
                    "Model 1 mẫu (ms)": df_filtered["model_single_query_median_ms"].map(lambda v: f"{v:.2f}"),
                    "Ghi chú": ["Cao nhất" if flag else "" for flag in is_best_series],
                }
            ).reset_index(drop=True)

            styled = df_view.style.apply(
                lambda _: _highlight_best_rows(df_view, is_best_series.tolist()),
                axis=None,
            )
            st.dataframe(
                styled,
                width="stretch",
                hide_index=True,
                alt="Bảng kết quả đánh giá các mô hình trên 3 bộ dữ liệu",
            )

        # Biểu đồ so sánh (ECharts tương tác mượt) & Confusion Matrix
        st.divider()
        st.markdown("**So sánh Macro F1 trên tập test**")
        if not df_filtered.empty:
            chart_df = df_filtered.assign(
                dataset_name=df_filtered["dataset"].map(lambda k: DATASETS.get(k, {}).get("ten_ngan", k)),
                model_name=df_filtered["model"].map(lambda k: ALL_MODELS_DISPLAY.get(k, k)),
            )
            wide_df = (
                chart_df.pivot(index="model_name", columns="dataset_name", values="test_macro_f1")
                .reset_index()
            )
            dataset_cols = [c for c in wide_df.columns if c != "model_name"]
            st.echarts_chart(
                {
                    "legend": {"bottom": 0},
                    "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
                    "grid": {"left": "3%", "right": "4%", "top": "6%", "bottom": "20%", "containLabel": True},
                    "dataset": {"source": wide_df},
                    "xAxis": {
                        "type": "value",
                        "min": 0,
                        "max": 1,
                        "name": "Macro F1 (Test)",
                        "nameLocation": "middle",
                        "nameGap": 28,
                    },
                    "yAxis": {"type": "category"},
                    "series": [
                        {
                            "type": "bar",
                            "name": ds_col,
                            "encode": {"x": ds_col, "y": "model_name"},
                            "barMaxWidth": 22,
                        }
                        for ds_col in dataset_cols
                    ],
                },
                height=390,
                alt="Biểu đồ so sánh Macro F1 trên tập test giữa các mô hình và bộ dữ liệu",
            )

        with st.expander("Xem ma trận nhầm lẫn", icon=":material/grid_on:", expanded=False):
            st.markdown("**Ma trận nhầm lẫn (Confusion Matrix)**")
            cm_ds = st.selectbox(
                "Bộ dữ liệu xem ma trận:",
                options=list(DATASETS.keys()),
                index=list(DATASETS.keys()).index(default_dataset),
                format_func=lambda k: DATASETS[k]["ten_ngan"],
                key="cm_ds_select",
            )
            cm_md = st.selectbox(
                "Mô hình xem ma trận:",
                options=list(MODELS.keys()),
                index=list(MODELS.keys()).index(default_model),
                format_func=lambda k: MODELS[k],
                key="cm_md_select",
            )
            cm_path = get_confusion_matrix_path(cm_ds, cm_md)
            if cm_path is not None:
                st.image(
                    str(cm_path),
                    width="stretch",
                    alt=f"Ma trận nhầm lẫn của {MODELS[cm_md]} trên {DATASETS[cm_ds]['ten_ngan']}",
                )
            else:
                st.info(
                    f"Chưa có ảnh Confusion Matrix cho tổ hợp `{DATASETS[cm_ds]['ten_ngan']} · {MODELS[cm_md]}`."
                )

    # Tách riêng hoàn toàn phần Thống kê dữ liệu với Kết quả đánh giá mô hình
    st.divider()
    st.subheader("Thống kê bộ dữ liệu (sau làm sạch & chia tập 70/15/15)")
    stats = load_dataset_stats()
    if not stats:
        st.info("Chưa có tệp thống kê dữ liệu `09_ket_qua/thong_ke_du_lieu.json`.")
    else:
        df_stats = pd.DataFrame(stats)
        df_stats_view = pd.DataFrame(
            {
                "Bộ dữ liệu": df_stats["dataset"].map(
                    lambda k: DATASETS.get(k, {}).get("ten_ngan", k)
                ),
                "Loại": df_stats["group"].map(
                    lambda g: "Văn bản" if g == "nhom_text" else "Bảng (0/1)"
                ),
                "Số mẫu gốc": df_stats["raw_rows"],
                "Ngoài Top 50": df_stats.get("outside_top50_removed", 0),
                "Trùng chính xác": df_stats.get("exact_duplicates_removed", 0),
                "Gần trùng (char 3-5)": df_stats.get("near_duplicates_removed", 0),
                "Vector mâu thuẫn (MV)": df_stats.get("conflicting_vectors_merged", 0),
                "Mẫu sạch": df_stats["clean_rows"],
                "Số bệnh": df_stats["num_classes"],
                "Train / Val / Test": [
                    f"{r['train_rows']} / {r['val_rows']} / {r['test_rows']}"
                    for _, r in df_stats.iterrows()
                ],
                "Trùng chính xác giữa tập": df_stats["leakage_overlap_rows"],
            }
        )
        st.dataframe(
            df_stats_view,
            width="stretch",
            hide_index=True,
            alt="Bảng thống kê kích thước dữ liệu sau làm sạch và chia tập Train Validation Test",
        )

    # Bổ sung đối chứng Ensemble & Độ tin cậy (Calibration) từ 09_ket_qua/
    from ung_dung.cau_hinh import RESULT_DIR
    import json
    ens_path = RESULT_DIR / "ket_qua_ensemble_doi_chung.json"
    if ens_path.exists():
        st.divider()
        st.subheader("Đối chứng Ensemble Soft Voting (Trọng số chọn theo Validation)")
        with open(ens_path, "r", encoding="utf-8") as f:
            ens_data = json.load(f)
        st.dataframe(
            pd.DataFrame(ens_data),
            width="stretch",
            hide_index=True,
            alt="Bảng đối chứng kết quả Ensemble Soft Voting theo từng bộ dữ liệu",
        )

    rel_cols = st.columns(3)
    for idx, ds_k in enumerate(DATASETS.keys()):
        rel_p = RESULT_DIR / f"reliability_{ds_k}.png"
        if rel_p.exists():
            rel_cols[idx].image(
                str(rel_p),
                caption=f"Reliability: {DATASETS[ds_k]['ten_ngan']}",
                width="stretch",
                alt=f"Biểu đồ hiệu chuẩn xác suất của bộ dữ liệu {DATASETS[ds_k]['ten_ngan']}",
            )
