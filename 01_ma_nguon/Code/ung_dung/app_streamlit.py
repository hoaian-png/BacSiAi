"""
Ứng dụng Demo Streamlit (vận hành nội bộ, chỉ nạp mô hình đã huấn luyện sẵn từ 03_mo_hinh/).
Chạy bằng: streamlit run 01_ma_nguon/Code/ung_dung/app_streamlit.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

# Đảm bảo import được package trong 01_ma_nguon/Code/ dù chạy từ thư mục gốc
SRC_DIR = Path(__file__).resolve().parents[1]
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from ung_dung.bo_nap_tai_nguyen import (  # noqa: E402
    list_available_models,
    load_chat_history,
    load_model_bundle,
)
from ung_dung.bo_tra_loi_chatbot import create_empty_dialogue_state  # noqa: E402
from ung_dung.cau_hinh import DATASETS, MODELS, SHORT_MEDICAL_ADVICE  # noqa: E402
from ung_dung.giao_dien import inject_custom_css, render_app_header  # noqa: E402
from ung_dung.khu_vuc_hang_loat import render_khu_vuc_hang_loat  # noqa: E402
from ung_dung.khu_vuc_thuc_nghiem import render_khu_vuc_thuc_nghiem  # noqa: E402
from ung_dung.khu_vuc_tu_van import render_khu_vuc_tu_van  # noqa: E402


@st.cache_resource(show_spinner=False)
def _cached_load_bundle(dataset_key: str, model_key: str):
    return load_model_bundle(dataset_key, model_key)


def main() -> None:
    st.set_page_config(
        page_title="Bác Sĩ AI · Tra cứu triệu chứng",
        layout="wide",
        initial_sidebar_state="auto",
    )

    inject_custom_css()
    render_app_header()

    if "chat_history" not in st.session_state:
        st.session_state.chat_history = load_chat_history()
    if "dialogue_state" not in st.session_state:
        st.session_state.dialogue_state = create_empty_dialogue_state()

    # Khu vực phụ (Sidebar): Cấu hình mô hình & Thông tin kỹ thuật
    with st.sidebar:
        st.markdown('<div class="sidebar-brand">Không gian tra cứu</div><p class="sidebar-note">Chọn nguồn dữ liệu và mô hình để đối chiếu triệu chứng.</p>', unsafe_allow_html=True)
        dataset_key = st.selectbox(
            "Bộ dữ liệu",
            options=list(DATASETS.keys()),
            format_func=lambda k: DATASETS[k]["ten_ngan"],
        )
        st.caption(DATASETS[dataset_key]["mo_ta"])

        model_key = st.selectbox(
            "Mô hình đối chiếu",
            options=list(MODELS.keys()),
            format_func=lambda k: MODELS[k],
        )

        use_ensemble = st.checkbox(
            "Hội chẩn 3 mô hình mạnh nhất (LR + SVC + NB)",
            value=False,
            help="Kết hợp xác suất của Logistic Regression, LinearSVC và Naive Bayes để tăng độ ổn định khi tư vấn.",
        )

        available = list_available_models()
        is_ready = model_key in available.get(dataset_key, [])
        if is_ready:
            st.markdown(
                '<span class="status-badge-ok">Sẵn sàng dự đoán</span>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                '<span class="status-badge-warn">Chưa có tệp mô hình</span>',
                unsafe_allow_html=True,
            )

        st.divider()
        with st.expander("Thông tin hệ thống", expanded=False):
            st.markdown(
                "- **Đồ án 2:** Chatbot trả lời câu hỏi bệnh bằng Học máy.\n"
                "- **Vận hành:** Chạy hoàn toàn trên máy cục bộ, không gọi API bên ngoài.\n"
                "- **Dữ liệu & Mô hình:** Đối chiếu độc lập 3 bộ dữ liệu và 5 thuật toán phân loại."
            )

        st.caption(SHORT_MEDICAL_ADVICE)

    try:
        with st.spinner("Đang nạp mô hình…"):
            bundle = _cached_load_bundle(dataset_key, model_key) if is_ready else None
    except Exception:
        bundle = None
        st.error("Không thể nạp mô hình đã chọn. Hãy thử mô hình khác hoặc kiểm tra tệp mô hình.")

    # Điều hướng 3 khu vực chức năng chính
    tab_tu_van, tab_thuc_nghiem, tab_hang_loat = st.tabs(
        ["Tra cứu triệu chứng", "Kết quả thực nghiệm", "Dự đoán hàng loạt"]
    )

    ensemble_bundles = None
    ensemble_status_msg = None
    ensemble_error_msg = None
    effective_model_key = model_key

    if use_ensemble:
        from ung_dung.cau_hinh import RESULT_DIR as _RES_DIR
        import json as _json
        _ens_file = _RES_DIR / "ket_qua_ensemble_doi_chung.json"
        ens_weights_map = None
        ens_run_id = None
        if _ens_file.exists():
            try:
                with open(_ens_file, "r", encoding="utf-8") as _f:
                    for _row in _json.load(_f):
                        if _row.get("dataset") == dataset_key and isinstance(_row.get("weights_selected_on_val"), dict):
                            ens_weights_map = _row["weights_selected_on_val"]
                            ens_run_id = _row.get("run_id")
                            break
            except Exception as _exc:
                ensemble_error_msg = f"Lỗi đọc cấu hình Ensemble: {_exc}"

        if ens_weights_map is None and ensemble_error_msg is None:
            ensemble_error_msg = "Không tìm thấy cấu hình trọng số Ensemble hợp lệ trong `09_ket_qua/ket_qua_ensemble_doi_chung.json`."
        elif ens_weights_map is not None:
            positive_items = [(mk, float(w)) for mk, w in ens_weights_map.items() if float(w) > 0.0]
            if not positive_items:
                ensemble_error_msg = "Cấu hình Ensemble không có mô hình nào có trọng số dương."
            else:
                loaded = []
                for mk, w in positive_items:
                    b = _cached_load_bundle(dataset_key, mk) if mk in available.get(dataset_key, []) else None
                    if b is None:
                        ensemble_error_msg = f"Thiếu tệp mô hình `{mk}` cho Ensemble."
                        break
                    if ens_run_id and b.get("run_id") != ens_run_id:
                        ensemble_error_msg = f"Mô hình `{mk}` lệch `run_id` với kết quả Ensemble đã đánh giá."
                        break
                    loaded.append((b, w))
                if ensemble_error_msg is None:
                    ensemble_bundles = loaded
                    if len(loaded) == 1:
                        only_mk = loaded[0][0]["model_key"]
                        effective_model_key = "ensemble_top3"
                        ensemble_status_msg = f"Ensemble tối ưu theo Validation suy biến thành mô hình đơn: **{MODELS.get(only_mk, only_mk)}**"
                    else:
                        effective_model_key = "ensemble_top3"
                        active_names = ", ".join(f"{MODELS.get(b['model_key'], b['model_key'])} ({w:.2f})" for b, w in loaded)
                        ensemble_status_msg = f"Đang chạy Ensemble theo trọng số Validation: {active_names}"

    with st.sidebar:
        if ensemble_error_msg:
            st.error(ensemble_error_msg)
        elif ensemble_status_msg:
            st.info(ensemble_status_msg)

    with tab_tu_van:
        render_khu_vuc_tu_van(
            dataset_key=dataset_key,
            model_key=effective_model_key,
            bundle=None if ensemble_error_msg else bundle,
            ensemble_bundles=ensemble_bundles,
        )

    with tab_thuc_nghiem:
        render_khu_vuc_thuc_nghiem(default_dataset=dataset_key, default_model=model_key)

    with tab_hang_loat:
        render_khu_vuc_hang_loat(dataset_key=dataset_key, model_key=model_key, bundle=bundle)


if __name__ == "__main__":
    main()
