"""
Thành phần giao diện, CSS tập trung và helper trình bày kết quả.
Ưu tiên CSS đơn giản, tránh phụ thuộc selector DOM nội bộ dễ thay đổi.
"""

from __future__ import annotations

import html
from typing import Any, Dict, List

import streamlit as st
import streamlit.components.v1 as components

from ung_dung.bo_tra_loi_chatbot import (
    DISEASE_VI_MAP,
    build_clarifying_questions,
    get_disease_description,
    get_disease_display_name,
)
from ung_dung.cau_hinh import DATASETS, MODELS, SHORT_MEDICAL_ADVICE


def inject_custom_css() -> None:
    """Nạp CSS tùy chỉnh nhẹ nhàng theo bảng màu chăm sóc sức khỏe."""
    from pathlib import Path

    css = Path(__file__).with_name("giao_dien.css").read_text(encoding="utf-8")
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


def render_app_header() -> None:
    """Hiển thị phần đầu trang gọn, không chiếm nhiều diện tích."""
    st.markdown(
        """
        <header class="app-header">
          <div class="brand-lockup">
            <span class="brand-mark" aria-hidden="true"><svg viewBox="0 0 32 32" fill="none">
              <path d="M16 7v18M7 16h18" stroke="currentColor" stroke-width="4" stroke-linecap="round"/>
            </svg></span>
            <div><div class="brand-name">Bác Sĩ AI <span class="brand-tag">NGHIÊN CỨU ML</span></div>
            <p class="app-subtitle">Tra cứu triệu chứng · Đối chiếu bằng dữ liệu</p></div>
          </div>
          <span class="local-status">Xử lý trên máy của bạn</span>
        </header>
        """,
        unsafe_allow_html=True,
    )


def render_empty_consultation() -> None:
    """Lời mở đầu ngắn, đặt nhiệm vụ chính trước thông tin kỹ thuật."""
    st.markdown(
        """<section class="consult-intro">
        <p class="eyebrow">BẮT ĐẦU TỪ TRIỆU CHỨNG</p>
        <h1>Bạn đang cảm thấy thế nào?</h1>
        <p>Mô tả điều bạn đang gặp để đối chiếu với các nhóm bệnh trong dữ liệu.
        Bạn có thể viết bằng tiếng Việt hoặc tiếng Anh.</p>
        <div class="intro-guide"><span>01 &nbsp; Mô tả triệu chứng</span>
        <span>02 &nbsp; Xem kết quả đối chiếu</span><span>03 &nbsp; Tham khảo khi đi khám</span></div>
        </section>""", unsafe_allow_html=True,
    )


def render_user_message(content: str, timestamp: str = "") -> None:
    """Hiển thị tin nhắn của người dùng căn phải, nền dịu."""
    safe_text = html.escape(content).replace("\n", "<br>")
    safe_time = html.escape(timestamp)
    time_html = f'<div class="chat-meta chat-meta-right">{safe_time}</div>' if safe_time else ""
    st.markdown(
        f'<div class="chat-bubble-user">{safe_text}</div>{time_html}',
        unsafe_allow_html=True,
    )


def render_structured_prediction_card(
    result: Dict[str, Any],
    dataset_key: str,
    model_key: str,
    timestamp: str = "",
) -> None:
    """
    Trình bày kết quả dự đoán theo thứ bậc:
    1. Triệu chứng nhận diện
    2. Kết quả dự đoán (Top-1 nổi bật, Top-2/3 gọn)
    3. Thông tin giải thích
    4. Khuyến cáo ngắn
    """
    preds: List[Dict[str, Any]] = result.get("predictions", [])
    vi_matches: List[str] = result.get("vi_matches", [])
    tab_features: List[str] = result.get("matched_tabular_features", [])
    unsupported: List[str] = result.get("unsupported_features", [])
    inference_ms = result.get("inference_ms", 0.0)
    reason = result.get("reason", "")

    # 1. Triệu chứng nhận diện
    chips: List[str] = []
    for item in vi_matches:
        chips.append(f'<span class="symptom-chip">{html.escape(item)}</span>')
    for feat in tab_features:
        chips.append(f'<span class="symptom-chip">Đặc trưng: {html.escape(feat)}</span>')
    if not chips:
        chips.append('<span class="symptom-chip">Chưa trích xuất được đặc trưng khớp</span>')
    chips_html = "".join(chips)

    alerts_html = ""
    if result.get("red_flag_detected"):
        alerts_html += (
            '<div class="advice-note" style="border-left:4px solid #dc2626;background:#fef2f2;margin-bottom:8px;">'
            '<strong>Cảnh báo dấu hiệu nguy hiểm:</strong> Mô tả có dấu hiệu cảnh báo cần được thăm khám cấp cứu hoặc đến cơ sở y tế ngay lập tức; '
            'không nên tự theo dõi tại nhà hoặc chờ kết quả đối chiếu từ mô hình.'
            '</div>'
        )
    if result.get("is_treatment_request"):
        alerts_html += (
            '<div class="advice-note" style="border-left:4px solid #d97706;background:#fffbeb;margin-bottom:8px;">'
            '<strong>Giới hạn phạm vi điều trị / dùng thuốc:</strong> Bộ dữ liệu của hệ thống chỉ chứa thông tin triệu chứng và nhãn bệnh để đối chiếu tham khảo, '
            '<strong>không kê đơn và không cung cấp thông tin thuốc, phác đồ điều trị hay liều dùng</strong>. Vui lòng hỏi bác sĩ hoặc dược sĩ.'
            '</div>'
        )

    # 2. Kết quả dự đoán
    if reason == "general_info_query":
        top1_html = (
            '<div class="explain-text">'
            '<strong>Câu hỏi kiến thức y khoa chung:</strong> Câu hỏi này không mô tả triệu chứng bạn đang trực tiếp mắc phải. '
            'Nếu bạn hoặc người thân đang có triệu chứng thực tế, hãy mô tả các triệu chứng hiện tại đang gặp.'
            '</div>'
        )
    elif reason == "past_resolved_only":
        past_list = result.get("past_resolved_symptoms", [])
        past_str = html.escape(", ".join(past_list)) if past_list else "các triệu chứng trước đây"
        top1_html = (
            '<div class="explain-text">'
            f'<strong>Triệu chứng đã hết / thuộc tiền sử:</strong> Hệ thống ghi nhận <code>{past_str}</code> đã hết hoặc thuộc tiền sử '
            'và hiện chưa có triệu chứng đang diễn tiến để đối chiếu.'
            '</div>'
        )
    elif reason == "folk_concept_needs_symptoms":
        top1_html = (
            '<div class="explain-text">'
            '<strong>Cần mô tả triệu chứng thực tế:</strong> Các khái niệm dân gian như <em>nóng trong, gan yếu, trúng gió</em> '
            'không phải là kết luận y khoa và không nằm trong nhãn bệnh của mô hình. Hãy mô tả triệu chứng cụ thể (sốt, đau đầu, phát ban, vàng da, đau bụng...).'
            '</div>'
        )
    elif reason == "unsupported_zero_train_features":
        top1_html = (
            '<div class="explain-text">'
            f'<strong>Triệu chứng ngoài dữ liệu huấn luyện:</strong> Đặc trưng <code>{html.escape(", ".join(unsupported))}</code> '
            'có 0 mẫu dương tính trong tập huấn luyện của bộ dữ liệu này nên mô hình không có dữ liệu đối chiếu. '
            'Hãy bổ sung thêm triệu chứng đi kèm hoặc chuyển sang bộ <strong>Symptom2Disease</strong> / <strong>Symptom to Diagnosis</strong>.'
            '</div>'
        )
    elif result.get("no_feature_matched"):
        top1_html = (
            '<div class="explain-text">'
            '<strong>Chưa đủ dữ liệu triệu chứng khớp:</strong> Hệ thống chưa nhận diện được từ khóa triệu chứng phù hợp với bộ dữ liệu này. '
            'Hãy thử mô tả rõ hơn bằng tiếng Việt/Anh hoặc chuyển sang bộ <strong>Symptom2Disease</strong>.'
            '</div>'
        )
    elif preds:
        top1 = preds[0]
        top1_name = get_disease_display_name(top1["disease"])
        top1_desc = get_disease_description(top1["disease"])
        raw_conf = top1.get("confidence")
        low_info_warning = ""
        symptom_count = len(vi_matches) + len(tab_features)
        if unsupported:
            low_info_warning += (
                '<div class="advice-note" style="margin-top:8px;">'
                f'<strong>Lưu ý đặc trưng chưa có dữ liệu học:</strong> <code>{html.escape(", ".join(unsupported))}</code> '
                'có 0 mẫu dương trong tập Train của bộ này nên <strong>đã được loại khỏi vector đầu vào</strong> trước khi dự đoán (không tham gia tính điểm).'
                '</div>'
            )
        if raw_conf is None:
            score_label = "Không hỗ trợ điểm xác suất"
            bar_width = 0.0
        else:
            top1_score = float(raw_conf)
            score_label = f"Điểm dự đoán của mô hình: {top1_score:.2f}%"
            bar_width = max(0.0, min(100.0, top1_score))
            if top1_score < 40.0 or symptom_count <= 1:
                questions = " ".join(build_clarifying_questions(result))
                low_info_warning += (
                    '<div class="advice-note" style="margin-top:8px;">'
                    '<strong>Cần hỏi thêm để làm rõ:</strong> Thông tin hiện tại còn ít hoặc giao thoa nhiều bệnh '
                    f'(có thể thuộc bệnh khác ngoài phạm vi bộ dữ liệu). {html.escape(questions)}'
                    '</div>'
                )
        top1_html = (
            f'<div class="top1-box">'
            f'  <div class="top1-row">'
            f'    <span class="top1-disease">{html.escape(top1_name)}</span>'
            f'    <span class="top1-score">{html.escape(score_label)}</span>'
            f'  </div>'
            f'  <div class="progress-track"><div class="progress-fill" style="width:{bar_width:.1f}%;"></div></div>'
            f'  <div class="explain-text" style="margin-top:8px;">{html.escape(top1_desc)}</div>'
            f'  {low_info_warning}'
            f'</div>'
        )
    else:
        top1_html = '<div class="explain-text">Không có kết quả dự đoán phù hợp.</div>'
    top1_html = alerts_html + top1_html

    others_html = ""
    if not result.get("no_feature_matched") and len(preds) > 1:
        other_items = []
        for p in preds[1:3]:
            name = get_disease_display_name(p["disease"])
            score = float(p.get("confidence", 0.0))
            other_items.append(
                f'<span class="other-pred-item">{html.escape(name)} · {score:.2f}%</span>'
            )
        others_html = (
            '<div class="result-section-label">Các kết quả đối chiếu khác</div>'
            f'<div class="other-preds">{"".join(other_items)}</div>'
        )

    # 3. Thông tin giải thích
    ds_name = DATASETS.get(dataset_key, {}).get("ten_ngan", dataset_key)
    md_name = "Hội chẩn 3 mô hình (LR + SVC + NB)" if model_key == "ensemble_top3" else MODELS.get(model_key, model_key)
    explain_html = (
        f'<div class="explain-text">'
        f'Bộ dữ liệu <strong>{html.escape(ds_name)}</strong> · '
        f'Mô hình <strong>{html.escape(md_name)}</strong> · '
        f'Thời gian xử lý {float(inference_ms):.2f} ms. '
        f'Điểm dự đoán của mô hình chỉ phản ánh mức độ khớp trong phạm vi bộ dữ liệu, không phải xác suất mắc bệnh thực tế.'
        f'</div>'
    )

    # 4. Khuyến cáo ngắn
    advice_html = f'<div class="advice-note">{html.escape(SHORT_MEDICAL_ADVICE)}</div>'
    time_html = f'<div class="chat-meta">{html.escape(timestamp)}</div>' if timestamp else ""

    card_html = "".join([
        '<div class="result-card">',
        '<div class="result-kicker">KẾT QUẢ ĐỐI CHIẾU</div>',
        '<div class="result-section-label">Triệu chứng nhận diện</div>',
        f'<div class="symptom-chips">{chips_html}</div>',
        '<div class="result-section-label">Kết quả đối chiếu từ mô hình</div>',
        top1_html,
        others_html,
        explain_html,
        advice_html,
        time_html,
        '</div>',
    ])
    st.markdown(card_html, unsafe_allow_html=True)


def render_plain_assistant_message(content: str, timestamp: str = "") -> None:
    """Hiển thị tin nhắn cũ (tương thích ngược lịch sử trước khi thiết kế lại) hoặc thông báo văn bản."""
    with st.container(border=True):
        st.markdown(content)
        if timestamp:
            st.caption(timestamp)


def focus_chat_input(trigger_id: int = 0) -> None:
    """Tự động cuộn tới tin nhắn cuối cùng và đưa con trỏ vào ô nhập chat khi đang ở tab Tư vấn."""
    components.html(
        f"""
        <!-- focus-trigger-{trigger_id} -->
        <script>
        (function() {{
            const doc = window.parent.document;
            setTimeout(function() {{
                const anchor = doc.getElementById("chat-end-anchor");
                if (anchor && anchor.offsetParent !== null) {{
                    anchor.scrollIntoView({{ block: "end", behavior: "auto" }});
                }}
                const input = doc.querySelector('[data-testid="stChatInput"] textarea');
                if (input && input.offsetParent !== null) {{
                    input.focus({{ preventScroll: false }});
                }}
            }}, 120);
        }})();
        </script>
        """,
        height=0,
    )
