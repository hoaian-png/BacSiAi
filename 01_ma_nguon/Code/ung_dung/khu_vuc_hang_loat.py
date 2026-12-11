"""Khu vực 3 — Dự đoán hàng loạt và xuất kết quả (CSV / JSON)."""

from __future__ import annotations

from typing import Any, Dict, Optional

import pandas as pd
import streamlit as st

from ung_dung.bo_nap_tai_nguyen import load_sample_test_rows
from ung_dung.bo_tra_loi_chatbot import (
    get_disease_display_name,
    predict_batch_dataframe,
    predict_top_k,
)
from ung_dung.cau_hinh import DATASETS, MODELS


def _reset_batch_inputs() -> None:
    st.session_state["batch_input_text"] = ""
    st.session_state.pop("batch_result_payload", None)
    # File uploader không cho gán giá trị; đổi key để bỏ tệp đã chọn.
    st.session_state["batch_upload_generation"] = st.session_state.get("batch_upload_generation", 0) + 1


def _predict_text_lines(
    bundle: Dict[str, Any],
    lines: list[str],
) -> pd.DataFrame:
    """Dự đoán hàng loạt từ danh sách câu mô tả triệu chứng dùng chung hợp đồng từ chối."""
    rows = []
    for idx, line in enumerate(lines, start=1):
        res = predict_top_k(bundle, line, top_k=1)
        if res["status"] == "ok" and res["predictions"]:
            top1 = res["predictions"][0]
            benh = get_disease_display_name(top1["disease"])
            conf = top1["confidence"]
        else:
            benh = ""
            conf = None
        rows.append(
            {
                "stt": idx,
                "mo_ta_trieu_chung": line,
                "trang_thai": res["status"],
                "ly_do": res["reason"],
                "trieu_chung_anh_xa": ", ".join(res["vi_matches"]),
                "benh_du_doan": benh,
                "diem_du_doan_pct": conf,
            }
        )
    return pd.DataFrame(rows)


def render_khu_vuc_hang_loat(
    dataset_key: str,
    model_key: str,
    bundle: Optional[Dict[str, Any]],
) -> None:
    """Hiển thị khu vực Dự đoán hàng loạt theo luồng: Nhập -> Xem trước -> Chạy -> Kết quả -> Tải file."""
    ds_name = DATASETS[dataset_key]["ten_ngan"]
    md_name = MODELS[model_key]
    col_title, col_reset = st.columns([4.8, 1.2], vertical_alignment="center")
    with col_title:
        st.subheader("Dự đoán hàng loạt")
    with col_reset:
        st.button(
            "Làm mới",
            key="btn_reset_batch",
            icon=":material/refresh:",
            width="stretch",
            on_click=_reset_batch_inputs,
            help="Xóa nội dung nhập, tệp CSV đã chọn và kết quả cũ. Giữ nguyên dataset/model.",
        )
    st.write("Đối chiếu nhiều mô tả cùng lúc, xem lại kết quả và tải về để phân tích.")
    st.caption(f"Cấu hình đang chọn: **{ds_name}** · **{md_name}**")
    feature_count = len(bundle.get("feature_cols") or []) if bundle is not None else None
    feature_label = f"{feature_count} cột" if feature_count else "các cột"

    # Bước 1: Nhập dữ liệu (tách rõ 2 cách)
    input_mode = st.radio(
        "1. Chọn cách nhập dữ liệu:",
        options=["Dán nhiều dòng", "Tải tệp CSV"],
        horizontal=True,
    )

    df_preview: Optional[pd.DataFrame] = None
    lines_input: list[str] = []
    input_error: Optional[str] = None

    if input_mode == "Dán nhiều dòng":
        if DATASETS[dataset_key]["loai"] == "tabular":
            st.info(
                f"Bộ dữ liệu bảng dùng {feature_label} triệu chứng nhị phân. Khi nhập văn bản, hệ thống đối chiếu từ khóa với các cột tương ứng."
            )
        raw_text = st.text_area(
            "Nhập mỗi dòng một mô tả triệu chứng:",
            value=(
                "Tôi bị sốt cao, đau đầu, phát ban đỏ và đau hốc mắt.\n"
                "Tôi bị ho, tức ngực, sốt và sụt cân.\n"
                "I have been experiencing frequent urination and burning sensation."
            ),
            height=160,
            key="batch_input_text",
        )
        lines_input = [line.strip() for line in raw_text.splitlines() if line.strip()]
        if lines_input:
            df_preview = pd.DataFrame({"text": lines_input})
        else:
            input_error = "Chưa có dòng mô tả triệu chứng nào hợp lệ."
    else:
        st.caption(
            "Tệp CSV cần có cột `text`." if DATASETS[dataset_key]["loai"] == "text"
            else f"Tệp CSV cần có đầy đủ {feature_label} triệu chứng 0/1. Tải tệp mẫu bên dưới để dùng đúng tên cột."
        )
        sample_df = load_sample_test_rows(dataset_key, n=5)
        if sample_df is not None:
            st.download_button(
                label=f"Tải tệp CSV mẫu ({ds_name} · 5 dòng)",
                data=sample_df.to_csv(index=False).encode("utf-8"),
                file_name=f"mau_{dataset_key}.csv",
                mime="text/csv",
                icon=":material/download:",
            )

        upload_generation = st.session_state.get("batch_upload_generation", 0)
        uploaded = st.file_uploader("Chọn tệp CSV từ máy tính", type=["csv"],
                                    key=f"batch_upload_{upload_generation}")
        if uploaded is not None:
            try:
                df_up = pd.read_csv(uploaded)
                if df_up.empty:
                    input_error = "Tệp CSV tải lên không có dòng dữ liệu nào."
                else:
                    df_preview = df_up
            except Exception as exc:
                input_error = f"Tệp CSV không hợp lệ hoặc sai định dạng: {exc}"

    # Bước 2: Xem trước dữ liệu
    if input_error:
        st.warning(input_error)
    elif df_preview is not None:
        st.markdown("**2. Xem trước dữ liệu đầu vào**")
        st.caption(f"{len(df_preview):,} dòng đầu vào · Hiển thị tối đa 10 dòng đầu tiên.")
        st.dataframe(
            df_preview.head(10),
            width="stretch",
            hide_index=True,
            alt="Bảng xem trước tối đa 10 dòng dữ liệu đầu vào",
        )

    # Bước 3: Chạy dự đoán
    if bundle is None:
        st.error(
            f"Không thể chạy dự đoán vì chưa có tệp mô hình cho tổ hợp **{ds_name} · {md_name}** trong `03_mo_hinh/`."
        )
    else:
        can_run = df_preview is not None and input_error is None
        if st.button(
            "Chạy dự đoán",
            type="primary",
            icon=":material/play_arrow:",
            disabled=not can_run,
        ):
            try:
                with st.spinner("Đang xử lý các dòng dữ liệu…"):
                    if input_mode == "Dán nhiều dòng":
                        df_out = _predict_text_lines(bundle, lines_input)
                    else:
                        assert df_preview is not None
                        df_out = predict_batch_dataframe(bundle, df_preview)
                        if "predicted_disease" in df_out.columns:
                            # Hàm dự đoán đã trả tên hiển thị, giữ nguyên cả dòng bị từ chối.
                            df_out["benh_du_doan"] = df_out["predicted_disease"]
                st.session_state["batch_result_payload"] = {
                    "df": df_out,
                    "dataset_key": dataset_key,
                    "model_key": model_key,
                    "mode": input_mode,
                }
            except Exception as exc:
                st.error(f"Dữ liệu đầu vào không hợp lệ: {exc}")

    # Bước 4 & 5: Xem kết quả và tải file (tách bạch theo cấu hình đã chạy)
    payload = st.session_state.get("batch_result_payload")
    if isinstance(payload, dict) and isinstance(payload.get("df"), pd.DataFrame):
        res_ds = payload["dataset_key"]
        res_md = payload["model_key"]
        res_df = payload["df"]
        res_ds_name = DATASETS.get(res_ds, {}).get("ten_ngan", res_ds)
        res_md_name = MODELS.get(res_md, res_md)

        st.divider()
        st.markdown("**3. Kết quả dự đoán**")

        if res_ds != dataset_key or res_md != model_key:
            st.warning(
                f"Kết quả bên dưới được tạo bởi cấu hình trước đó (**{res_ds_name} · {res_md_name}**), "
                f"khác với cấu hình đang chọn (**{ds_name} · {md_name}**). Bấm **Chạy dự đoán** nếu muốn cập nhật."
            )
        else:
            st.success(
                f"Đã xử lý {len(res_df)} dòng bằng **{res_ds_name} · {res_md_name}**."
            )

        st.dataframe(
            res_df,
            width="stretch",
            hide_index=True,
            alt="Bảng kết quả dự đoán hàng loạt cho các mô tả triệu chứng",
        )

        col_csv, col_json = st.columns(2)
        with col_csv:
            st.download_button(
                label="Xuất kết quả CSV",
                data=res_df.to_csv(index=False).encode("utf-8-sig"),
                file_name=f"ket_qua_{res_ds}_{res_md}.csv",
                mime="text/csv",
                icon=":material/download:",
                width="stretch",
            )
        with col_json:
            st.download_button(
                label="Xuất kết quả JSON",
                data=res_df.to_json(orient="records", force_ascii=False, indent=2).encode("utf-8"),
                file_name=f"ket_qua_{res_ds}_{res_md}.json",
                mime="application/json",
                icon=":material/download:",
                width="stretch",
            )
