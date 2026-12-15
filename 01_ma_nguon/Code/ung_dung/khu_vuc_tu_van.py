"""Khu vực 1 — Khung chat tư vấn triệu chứng AI-Native gọn gàng."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

import streamlit as st

from ung_dung.bo_nap_tai_nguyen import save_chat_history
from ung_dung.bo_tra_loi_chatbot import (
    create_empty_dialogue_state,
    format_chatbot_reply,
    process_conversation_turn,
)
from ung_dung.cau_hinh import DATASETS, MODELS
from ung_dung.giao_dien import (
    focus_chat_input,
    render_chat_welcome,
    render_plain_assistant_message,
    render_structured_prediction_card,
    render_user_message,
)

DEFAULT_VISIBLE_TURNS = 5

QUICK_CHAT_PROMPTS = {
    "Sốt cao, đau đầu, đau hốc mắt": "Tôi bị sốt cao, đau đầu và đau hốc mắt",
    "Ho kéo dài, tức ngực, sụt cân": "Tôi bị ho kéo dài, tức ngực, sốt và sụt cân",
    "Ợ nóng, trào ngược, đau thượng vị": "Tôi bị ợ nóng, trào ngược dạ dày và đau thượng vị",
}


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
            "Vui lòng chọn tổ hợp khác ở thanh cấu hình phía trên."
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
    """Hiển thị khung chat tư vấn triệu chứng theo phong cách AI-Native, sạch và thoáng."""
    ds_name = DATASETS[dataset_key]["ten_ngan"]
    md_name = "Hội chẩn 3 mô hình (LR + SVC + NB)" if model_key == "ensemble_top3" else MODELS[model_key]

    if bundle is None:
        st.warning(f"Chưa có mô hình {md_name} cho {ds_name}. Hãy chọn cấu hình khác ở thanh phía trên.")
    else:
        dstate = st.session_state.get("dialogue_state") or {}
        if dstate.get("active") and (
            (dstate.get("dataset_key") and dstate.get("dataset_key") != dataset_key)
            or (dstate.get("model_key") and dstate.get("model_key") != model_key)
        ):
            st.info("Bạn vừa đổi bộ dữ liệu hoặc mô hình. Tin nhắn tiếp theo sẽ đối chiếu lại trên cấu hình mới.")

    has_history = bool(st.session_state.chat_history)
    selected_suggestion: Optional[str] = None

    if has_history:
        turns = _group_history_into_turns(st.session_state.chat_history)
        visible_turns = st.session_state.get("visible_chat_turns", DEFAULT_VISIBLE_TURNS)
        total_turns = len(turns)
        hidden_turns = max(0, total_turns - visible_turns)

        col_info, col_more, col_new, col_reset = st.columns(
            [3.1, 1.3, 1.0, 1.0], vertical_alignment="center"
        )
        with col_info:
            if hidden_turns > 0:
                st.caption(f"Đang hiển thị {total_turns - hidden_turns}/{total_turns} lượt gần nhất.")
            else:
                st.caption(f"Đang trao đổi · **{ds_name}** · **{md_name}**")
        with col_more:
            if hidden_turns > 0 and st.button(
                f"Xem thêm (+{min(5, hidden_turns)})",
                key="btn_more_turns",
                type="tertiary",
                width="stretch",
            ):
                st.session_state.visible_chat_turns = visible_turns + 5
                st.rerun()
        with col_new:
            if st.button(
                "Ca mới",
                key="btn_new_case",
                type="secondary",
                icon=":material/add_comment:",
                width="stretch",
                help="Bắt đầu trường hợp mới và xóa trạng thái hội thoại cũ.",
            ):
                st.session_state.dialogue_state = create_empty_dialogue_state()
                st.rerun()
        with col_reset:
            if st.button(
                "Làm mới",
                key="btn_reset_chat",
                type="secondary",
                icon=":material/refresh:",
                width="stretch",
                help="Xóa hội thoại hiện tại và bắt đầu lại.",
            ):
                st.session_state.chat_history = []
                st.session_state.dialogue_state = create_empty_dialogue_state()
                st.session_state.visible_chat_turns = DEFAULT_VISIBLE_TURNS
                save_chat_history([])
                st.rerun()

        chat_box = st.container(height=420, border=False)
        with chat_box:
            for turn in turns[-visible_turns:]:
                for msg in turn:
                    role = msg.get("role", "assistant")
                    ts = msg.get("timestamp", "")
                    if role == "user":
                        render_user_message(msg.get("content", ""), timestamp=ts)
                    else:
                        structured = msg.get("structured_result")
                        if (
                            isinstance(structured, dict)
                            and structured.get("predictions")
                            and structured.get("reason", "ok") == "ok"
                        ):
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
    else:
        welcome_slot = st.empty()
        with welcome_slot.container(key="welcome_pills_wrap"):
            render_chat_welcome()
            picked = st.pills(
                "Gợi ý nhanh",
                options=list(QUICK_CHAT_PROMPTS.keys()),
                label_visibility="collapsed",
                key="welcome_quick_pills",
            )
            if picked:
                selected_suggestion = QUICK_CHAT_PROMPTS[picked]

    # Ô nhập chat chính luôn nằm gọn bên dưới
    prompt = st.chat_input("Nhập triệu chứng của bạn (ví dụ: sốt cao, đau đầu, phát ban)...")
    if has_history:
        focus_chat_input(trigger_id=len(st.session_state.chat_history))

    active_query = selected_suggestion or (prompt.strip() if prompt and prompt.strip() else None)
    if active_query:
        if not has_history:
            welcome_slot.empty()
        with st.spinner("Đang đối chiếu triệu chứng…"):
            _submit_query(
                active_query,
                dataset_key=dataset_key,
                model_key=model_key,
                bundle=bundle,
                ensemble_bundles=ensemble_bundles,
            )
        st.rerun()
