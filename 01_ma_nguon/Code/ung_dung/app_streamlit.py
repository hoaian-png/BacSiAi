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
    get_bundle_scope,
    list_available_models,
    load_chat_history,
    load_model_bundle,
)
from ung_dung.bo_tra_loi_chatbot import create_empty_dialogue_state  # noqa: E402
from ung_dung.cau_hinh import DATASETS, MODELS  # noqa: E402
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
        page_icon=":material/medical_services:",
        layout="wide",
        initial_sidebar_state="collapsed",
    )

    inject_custom_css()

    if "chat_history" not in st.session_state:
        st.session_state.chat_history = load_chat_history()
    if "dialogue_state" not in st.session_state:
        st.session_state.dialogue_state = create_empty_dialogue_state()

    available = list_available_models()

    # Thanh cấu hình ngang phía trên (nền ngọc nhạt, các control thẳng hàng đồng nhất)
    header_placeholder = st.empty()
    with st.container(key="top_config_bar"):
        col_ds, col_md, col_ens = st.columns(
            [1.45, 1.45, 1.05], vertical_alignment="bottom"
        )
        with col_ds:
            dataset_key = st.selectbox(
                "Bộ dữ liệu",
                options=list(DATASETS.keys()),
                format_func=lambda k: DATASETS[k]["ten_ngan"],
                help="Chọn bộ dữ liệu huấn luyện dùng để đối chiếu triệu chứng.",
            )
        with col_md:
            model_key = st.selectbox(
                "Mô hình đối chiếu",
                options=list(MODELS.keys()),
                format_func=lambda k: MODELS[k],
            )
        with col_ens:
            st.markdown('<div class="config-mode-label">Chế độ kết hợp</div>', unsafe_allow_html=True)
            use_ensemble = st.checkbox(
                "Hội chẩn 3 mô hình",
                value=False,
                help="Kết hợp điểm xếp hạng của Logistic Regression, LinearSVC và Naive Bayes.",
            )

    is_ready = model_key in available.get(dataset_key, [])
    with header_placeholder:
        render_app_header(is_ready=is_ready)

    try:
        with st.spinner("Đang nạp mô hình…"):
            bundle = _cached_load_bundle(dataset_key, model_key) if is_ready else None
    except Exception:
        bundle = None
        st.error("Không thể nạp mô hình đã chọn. Hãy thử mô hình khác hoặc kiểm tra tệp mô hình.")
    if bundle:
        scope = get_bundle_scope(bundle)
        counts = scope.get("split_rows")
        rows = f" · {sum(counts.values()):,} mẫu" if counts else ""
        st.caption(f"Phạm vi mô hình: {scope['num_classes']} nhãn bệnh{rows}")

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
                        ensemble_status_msg = f"Ensemble tối ưu theo Validation: **{MODELS.get(only_mk, only_mk)}**"
                    else:
                        effective_model_key = "ensemble_top3"
                        active_names = ", ".join(f"{MODELS.get(b['model_key'], b['model_key'])} ({w:.2f})" for b, w in loaded)
                        ensemble_status_msg = f"Đang chạy Hội chẩn: {active_names}"

    if ensemble_error_msg:
        st.error(ensemble_error_msg)
    elif ensemble_status_msg:
        st.caption(ensemble_status_msg)

    # Điều hướng 3 khu vực chức năng chính
    tab_tu_van, tab_thuc_nghiem, tab_hang_loat = st.tabs(
        [
            ":material/clinical_notes: Tra cứu triệu chứng",
            ":material/analytics: Kết quả thực nghiệm",
            ":material/upload_file: Dự đoán hàng loạt",
        ]
    )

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
