"""Khu vực 1 — Tư vấn triệu chứng (hội thoại trọng tâm, phân cấp kết quả rõ ràng)."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Dict, List, Optional

import streamlit as st

from ung_dung.bo_nap_tai_nguyen import save_chat_history
from ung_dung.bo_tra_loi_chatbot import (
    QUICK_SYMPTOMS_VI,
    create_empty_dialogue_state,
    format_chatbot_reply,
    process_conversation_turn,
)
from ung_dung.cau_hinh import DATASETS, MODELS, SAMPLE_QUESTIONS
from ung_dung.giao_dien import (
    focus_chat_input,
    render_empty_consultation,
    render_plain_assistant_message,
    render_structured_prediction_card,
    render_user_message,
)

DEFAULT_VISIBLE_TURNS = 5


def _group_history_into_turns(history: List[Dict[str, Any]]) -> List[List[Dict[str, Any]]]:
    """Gom danh sách tin nhắn thành từng lượt (mỗi lượt bắt đầu từ câu hỏi của người dùng)."""
    turns: List[List[Dict[str, Any]]] = []
    for msg in history:
        if msg.get("role") == "user" or not turns:
            turns.append([msg])
        else:
            turns[-1].append(msg)
    return turns


def _submit_query(
    query: str,
    dataset_key: str,
    model_key: str,
    bundle: Optional[Dict[str, Any]],
    ensemble_bundles=None,
) -> None:
    """Xử lý câu hỏi triệu chứng và lưu vào lịch sử phiên làm việc."""
    now_iso = datetime.now().isoformat(timespec="seconds")
    st.session_state.chat_history.append(
        {
            "timestamp": now_iso,
            "role": "user",
            "content": query,
            "dataset": dataset_key,
            "model": model_key,
        }
    )

    if bundle is None:
        ds_name = DATASETS[dataset_key]["ten_ngan"]
        md_name = MODELS[model_key]
        reply_msg = (
            f"Ứng dụng chưa thể dự đoán vì chưa tìm thấy mô hình **{md_name}** "
            f"cho bộ dữ liệu **{ds_name}** trong thư mục `03_mo_hinh/`. "
            "Vui lòng chọn tổ hợp khác đã sẵn sàng hoặc chạy quy trình huấn luyện trước."
        )
        st.session_state.chat_history.append(
            {
                "timestamp": datetime.now().isoformat(timespec="seconds"),
                "role": "assistant",
                "content": reply_msg,
                "dataset": dataset_key,
                "model": model_key,
                "missing_model": True,
            }
        )
    else:
        if "dialogue_state" not in st.session_state:
            st.session_state.dialogue_state = create_empty_dialogue_state()
        new_state, result = process_conversation_turn(
            st.session_state.dialogue_state,
            query,
            bundle,
            dataset_key,
            model_key,
            ensemble_bundles=ensemble_bundles,
            top_k=3,
        )
        st.session_state.dialogue_state = new_state
        reply_text = format_chatbot_reply(result, dataset_key, model_key)
        st.session_state.chat_history.append(
            {
                "timestamp": datetime.now().isoformat(timespec="seconds"),
                "role": "assistant",
                "content": reply_text,
                "dataset": dataset_key,
                "model": model_key,
                "structured_result": result,
            }
        )

    save_chat_history(st.session_state.chat_history)


def render_khu_vuc_tu_van(
    dataset_key: str,
    model_key: str,
    bundle: Optional[Dict[str, Any]],
    ensemble_bundles=None,
) -> None:
    """Hiển thị khu vực Tư vấn triệu chứng."""
    ds_name = DATASETS[dataset_key]["ten_ngan"]
    md_name = "Hội chẩn 3 mô hình (LR + SVC + NB)" if model_key == "ensemble_top3" else MODELS[model_key]

    has_history = bool(st.session_state.chat_history)
    if not has_history:
        render_empty_consultation()
    else:
        col_title, col_new, col_reset = st.columns([4, 1, 1], vertical_alignment="center")
        with col_title:
            st.title("Tra cứu triệu chứng")
        with col_new:
            if st.button("Ca mới", key="btn_new_case", type="secondary",
                         help="Bắt đầu trường hợp mới và xóa trạng thái hội thoại cũ (giữ lịch sử xem lại)."):
                st.session_state.dialogue_state = create_empty_dialogue_state()
                st.session_state.pop("extra_symptoms_pick", None)
                st.rerun()
        with col_reset:
            if st.button("Làm mới", key="btn_reset_chat", type="secondary",
                         help="Xóa hội thoại đã lưu và bắt đầu lại. Giữ nguyên bộ dữ liệu và mô hình đang chọn."):
                st.session_state.chat_history = []
                st.session_state.dialogue_state = create_empty_dialogue_state()
                st.session_state.visible_chat_turns = DEFAULT_VISIBLE_TURNS
                st.session_state.pop("extra_symptoms_pick", None)
                save_chat_history([])
                st.rerun()
        st.caption("Xem lại kết quả hoặc tiếp tục trả lời câu hỏi làm rõ bên dưới.")

    with st.expander("Lịch sử tra cứu", expanded=False):
        st.caption(f"{sum(m.get('role') == 'user' for m in st.session_state.chat_history)} lượt tra cứu đã lưu trên máy này.")
        col_dl, col_clear = st.columns(2)
        with col_dl:
            st.download_button(
                "Tải lịch sử JSON",
                data=json.dumps(st.session_state.chat_history, ensure_ascii=False, indent=2),
                file_name="lich_su_tu_van.json", mime="application/json",
                disabled=not has_history, width="stretch",
            )
        with col_clear:
            if st.button("Xóa lịch sử trò chuyện", disabled=not has_history, width="stretch",
                         help="Xóa toàn bộ hội thoại và lịch sử đã lưu trên máy này."):
                st.session_state.chat_history = []
                st.session_state.dialogue_state = create_empty_dialogue_state()
                st.session_state.visible_chat_turns = DEFAULT_VISIBLE_TURNS
                save_chat_history([])
                st.rerun()

    if bundle is None:
        st.warning(f"Chưa có mô hình {md_name} cho {ds_name}. Hãy chọn cấu hình khác ở thanh bên.")
    else:
        st.caption(f"Đối chiếu với **{ds_name}** · **{md_name}**")
        dstate = st.session_state.get("dialogue_state") or {}
        if dstate.get("active"):
            cur_preview = ", ".join(dstate.get("current_clauses", []))
            st.caption(f"Đang theo dõi ca hiện tại (lượt {dstate.get('turn_count', 1)}): {cur_preview}")
            if (dstate.get("dataset_key") and dstate.get("dataset_key") != dataset_key) or (
                dstate.get("model_key") and dstate.get("model_key") != model_key
            ):
                st.info("Bạn vừa đổi bộ dữ liệu hoặc mô hình. Lượt gửi tiếp theo sẽ đối chiếu lại triệu chứng hiện tại trên cấu hình mới này.")

    selected_sample = None
    if not has_history:
        st.markdown("**Thử với một mô tả mẫu**")
        for start in range(0, len(SAMPLE_QUESTIONS), 2):
            cols = st.columns(2)
            for idx, item in enumerate(SAMPLE_QUESTIONS[start:start + 2], start=start):
                if cols[idx - start].button(item["nhan"], key=f"sample_q_{idx}", width="stretch"):
                    selected_sample = item["noi_dung"]
        st.caption("Càng cụ thể càng hữu ích: triệu chứng chính, thời gian xuất hiện và biểu hiện đi kèm.")

    # Khu vực hội thoại trung tâm (cuộn độc lập + chỉ render N lượt gần nhất để không che ô nhập)
    if st.session_state.chat_history:
        turns = _group_history_into_turns(st.session_state.chat_history)
        visible_turns = st.session_state.get("visible_chat_turns", DEFAULT_VISIBLE_TURNS)
        total_turns = len(turns)
        hidden_turns = max(0, total_turns - visible_turns)

        if hidden_turns > 0:
            c_info, c_more, c_all = st.columns([3.5, 1.5, 1.2], vertical_alignment="center")
            with c_info:
                st.caption(f"Đang hiển thị {total_turns - hidden_turns}/{total_turns} lượt gần nhất.")
            with c_more:
                if st.button(f"Xem thêm (+{min(5, hidden_turns)})", key="btn_more_turns", width="stretch"):
                    st.session_state.visible_chat_turns = visible_turns + 5
                    st.rerun()
            with c_all:
                if st.button("Hiện tất cả", key="btn_all_turns", width="stretch"):
                    st.session_state.visible_chat_turns = total_turns
                    st.rerun()

        chat_box = st.container(height=520, border=True)
        with chat_box:
            for turn in turns[-visible_turns:]:
                for msg in turn:
                    role = msg.get("role", "assistant")
                    ts = msg.get("timestamp", "")
                    if role == "user":
                        render_user_message(msg.get("content", ""), timestamp=ts)
                    else:
                        structured = msg.get("structured_result")
                        if isinstance(structured, dict) and structured.get("predictions"):
                            render_structured_prediction_card(
                                result=structured,
                                dataset_key=msg.get("dataset", dataset_key),
                                model_key=msg.get("model", model_key),
                                timestamp=ts,
                            )
                        elif msg.get("missing_model"):
                            st.warning(msg.get("content", ""))
                        else:
                            render_plain_assistant_message(msg.get("content", ""), timestamp=ts)
            st.markdown('<div id="chat-end-anchor"></div>', unsafe_allow_html=True)

    # Chọn nhanh triệu chứng đi kèm (Cách 1)
    with st.expander("➕ Chọn nhanh triệu chứng đi kèm (tăng độ tin cậy)", expanded=False):
        extra_symptoms = st.multiselect(
            "Tick thêm triệu chứng bạn đang gặp phải:",
            options=QUICK_SYMPTOMS_VI,
            default=[],
            key="extra_symptoms_pick",
        )

    # Ô nhập liệu chính luôn ở dưới cùng
    prompt = st.chat_input("Nhập triệu chứng của bạn (ví dụ: sốt cao, đau đầu, phát ban)...")
    focus_chat_input(trigger_id=len(st.session_state.chat_history))
    active_query = selected_sample or (prompt.strip() if prompt and prompt.strip() else None)

    if active_query:
        if extra_symptoms:
            active_query = f"{active_query}. Triệu chứng kèm theo: {', '.join(extra_symptoms)}"
        with st.spinner("Đang đối chiếu triệu chứng…"):
            _submit_query(
                active_query,
                dataset_key=dataset_key,
                model_key=model_key,
                bundle=bundle,
                ensemble_bundles=ensemble_bundles,
            )
        st.rerun()
