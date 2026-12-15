"""
Bộ xử lý Chatbot 100% Offline:
- Parser mệnh đề đầy đủ (khẳng định, phủ định, tiền sử đã hết, chưa chắc chắn, đổi chủ thể người bệnh)
- Cầu nối Việt -> Anh kết hợp Từ điển chuẩn + Dịch máy Offline (VietAI/envit5-translation)
- Khớp đồng nghĩa và lỗi chính tả cục bộ cho bộ Tabular
- Ngưỡng từ chối OOD & cảnh báo độ tin cậy thấp hiệu chỉnh từ tập Validation
- Tên hiển thị tiếng Việt cho cả 3 bộ dữ liệu
"""

from __future__ import annotations

import hashlib
import json
import re
import time
import unicodedata
from difflib import SequenceMatcher
from functools import lru_cache
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd

from ung_dung.cau_hinh import MODEL_DIR
from ung_dung.ood_van_ban import scope_score
from ung_dung.mo_hinh_chat_bang import chat_probabilities, matching_chat_model, specialty_probabilities
from ung_dung.xep_hang_trieu_chung import rerank_tabular
from ung_dung.nlp_offline import (
    has_vietnamese_diacritics,
    translate_vi_to_en_offline,
    uses_vietnamese_negation_context,
)
from ung_dung.tu_dien_benh_hoc import (  # noqa: F401
    DISEASE_DESC_VI,
    DISEASE_SUGGESTED_SYMPTOMS_VI,
    DISEASE_VI_MAP,
    EN_SYMPTOM_ANCHORS,
    FOLK_CONCEPTS,
    QUICK_SYMPTOMS_VI,
    RED_FLAG_PATTERNS,
    TABULAR_CONTEXTUAL_SYMPTOMS,
    TABULAR_LOCALIZED_SYMPTOMS,
    TABULAR_SYMPTOM_ALIASES,
    TREATMENT_PATTERNS,
    VI_NORMALIZATION_MAP,
    VI_TO_EN_SYMPTOMS,
)

_SCOPE_META_CACHE: Dict[str, set[str]] = {}

_SUBJECT_LABELS_VI: Dict[str, str] = {
    "self": "bản thân bạn",
    "child": "con bạn",
    "parent": "bố/mẹ hoặc người lớn tuổi",
    "spouse": "vợ/chồng bạn",
    "other_person": "người thân khác",
}

_RELATIONAL_CLAUSE_RE = re.compile(
    r"(?:sau (?:con )?ho|sau an|sau khi an|khi nam|khi dung|dung day|buoi sang|buoi toi)"
)


def get_disease_display_name(disease_en: str) -> str:
    return DISEASE_VI_MAP.get(disease_en.strip().lower(), disease_en)


def get_disease_description(disease_en: str) -> str:
    return DISEASE_DESC_VI.get(
        disease_en.strip().lower(),
        "Đây là bệnh lý cần được bác sĩ thăm khám lâm sàng và làm xét nghiệm chuyên sâu để xác định chính xác.",
    )


def normalize_vietnamese_text(text: str) -> str:
    lowered = text.lower().strip()
    for wrong, std in sorted(VI_NORMALIZATION_MAP.items(), key=lambda x: -len(x[0])):
        lowered = re.sub(rf"(?<!\w){re.escape(wrong)}(?!\w)", std, lowered)
    return lowered


def _compute_feature_schema_hash(feature_cols: List[str]) -> str:
    return hashlib.sha256(json.dumps(list(feature_cols), ensure_ascii=False).encode("utf-8")).hexdigest()


def get_tabular_supported_features(bundle: Dict[str, Any]) -> set[str]:
    """
    Lấy tập các cột feature thực sự có dữ liệu huấn luyện (sum > 0) từ bundle hoặc feature_scope_metadata.json.
    Kiểm tra chặt chẽ run_id, split_run_id và feature_schema_hash; thiếu metadata hoặc lệch schema sẽ báo lỗi.
    """
    feat_cols = bundle.get("feature_cols") or []
    if not feat_cols:
        raise ValueError("Bundle tabular thiếu danh sách feature_cols.")
    expected_hash = _compute_feature_schema_hash(feat_cols)
    run_id = bundle.get("run_id")
    split_run_id = bundle.get("split_run_id")

    if bundle.get("supported_feature_cols") is not None:
        if bundle.get("feature_schema_hash") != expected_hash:
            raise ValueError("feature_schema_hash trong bundle không khớp với feature_cols.")
        return set(bundle["supported_feature_cols"])

    cache_key = f"{bundle.get('dataset')}|{run_id}|{split_run_id}|{expected_hash}"
    if cache_key in _SCOPE_META_CACHE:
        return _SCOPE_META_CACHE[cache_key]

    ds_name = bundle.get("dataset", "disease_symptom_extensive")
    meta_path = MODEL_DIR / ds_name / "feature_scope_metadata.json"
    if not meta_path.exists():
        raise ValueError(
            f"Thiếu metadata phạm vi feature ({meta_path}) cho mô hình tabular run_id={run_id}. "
            "Không thể bỏ qua kiểm tra phạm vi."
        )
    with open(meta_path, "r", encoding="utf-8") as f:
        meta = json.load(f)

    if meta.get("run_id") != run_id:
        raise ValueError(f"Lệch run_id trong feature_scope_metadata.json: {meta.get('run_id')} != {run_id}.")
    if meta.get("split_run_id") != split_run_id:
        raise ValueError(
            f"Lệch split_run_id trong feature_scope_metadata.json: {meta.get('split_run_id')} != {split_run_id}."
        )
    if meta.get("feature_schema_hash") != expected_hash:
        raise ValueError("Lệch feature_schema_hash giữa bundle và feature_scope_metadata.json.")

    supported_set = set(meta.get("supported_feature_cols", []))
    _SCOPE_META_CACHE[cache_key] = supported_set
    return supported_set


def _strip_vi_accents(text: str) -> str:
    nfd = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    return "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")


def _detect_patient_subject(text: str) -> str | None:
    """Nhận diện đối tượng người bệnh được mô tả để tránh gộp nhầm triệu chứng giữa 2 người."""
    if not text or not text.strip():
        return None
    fold = _strip_vi_accents(text.lower())
    # Kiểm tra người thân trước (vì "con tôi", "bố tôi" có chứa chữ "tôi")
    if re.search(r"(?<!\w)(?:con toi|con minh|con em|con trai|con gai|be nha|chau nha|be con)(?!\w)", fold):
        return "child"
    if re.search(r"(?<!\w)(?:bo toi|ba toi|cha toi|me toi|ma toi|ong toi|ong ngoai|ba ngoai|ong noi|ba noi)(?!\w)", fold):
        return "parent"
    if re.search(r"(?<!\w)(?:vo toi|chong toi|nha toi)(?!\w)", fold):
        return "spouse"
    if re.search(r"(?<!\w)(?:nguoi nha|ban toi|anh toi|chi toi|em toi|benh nhan)(?!\w)", fold):
        return "other_person"
    if re.search(r"(?<!\w)(?:toi|em|minh|ban than|i)\s+(?:bi|co|thay|dang|gap|het\s+suc|dau|nhuc|sot|ho|met|chong|buon|non|ngua|noi|o|tieu|kho\s+tho|te|sung|vang|have|has|had|am|feel)\b", fold):
        return "self"
    return None


def _compile_symptom_pattern(terms, *, overlapping: bool = False) -> re.Pattern[str]:
    phrase = r"(?<!\w)(" + "|".join(
        re.escape(term) for term in sorted(terms, key=len, reverse=True)
    ) + r")(?!\w)"
    return re.compile(f"(?={phrase})" if overlapping else phrase)


_EXACT_SYMPTOM_PATTERN = _compile_symptom_pattern(VI_TO_EN_SYMPTOMS)
_UNACCENTED_SYMPTOMS = {
    _strip_vi_accents(term): term for term in VI_TO_EN_SYMPTOMS if " " in term
}
_UNACCENTED_SYMPTOM_PATTERN = _compile_symptom_pattern(_UNACCENTED_SYMPTOMS, overlapping=True)


def _match_vietnamese_symptoms(text: str) -> List[Tuple[str, str]]:
    normalized = unicodedata.normalize("NFC", normalize_vietnamese_text(text))
    exact = [(m.start(), m.end(), m[0], True) for m in _EXACT_SYMPTOM_PATTERN.finditer(normalized)]
    unaccented = [
        (m.start(1), m.end(1), _UNACCENTED_SYMPTOMS[m[1]], False)
        for m in _UNACCENTED_SYMPTOM_PATTERN.finditer(_strip_vi_accents(normalized))
        if all(
            actual == expected or actual == plain
            for actual, expected, plain in zip(
                normalized[m.start(1):m.end(1)], _UNACCENTED_SYMPTOMS[m[1]], m[1]
            )
        )
    ]
    chosen: List[Tuple[int, int, str]] = []
    for start, stop, term, _ in sorted(exact + unaccented, key=lambda m: (m[0] - m[1], not m[3], m[0])):
        if all(stop <= left or start >= right for left, right, _ in chosen):
            chosen.append((start, stop, term))
    return list(dict.fromkeys((term, VI_TO_EN_SYMPTOMS[term]) for _, _, term in sorted(chosen)))


def _extract_symptom_ids_from_raw(raw_text: str) -> List[str]:
    """Extract symptom IDs from text whose clause scope is already known."""
    ids = [label for _, label in _match_vietnamese_symptoms(raw_text)]
    norm_en = re.sub(r"[^a-z0-9\s]", " ", raw_text.lower())
    for anchor in EN_SYMPTOM_ANCHORS:
        if re.search(rf"\b{re.escape(anchor)}\b", norm_en) and anchor not in " ".join(ids):
            ids.append(anchor)
    return ids


def parse_symptom_clauses(text: str, *, tabular: bool = False) -> Dict[str, Any]:
    """
    Phân tách câu đầu vào thành:
    - current_text: triệu chứng hiện tại đang khẳng định
    - past_resolved_text / past_resolved_symptoms: triệu chứng tiền sử hoặc đã hết
    - negated_text: mệnh đề phủ định
    - uncertain_text / uncertain_symptoms: mệnh đề chưa rõ / không chắc chắn
    - subject_role: đối tượng người bệnh (self, child, parent, spouse, other_person)
    - is_general_info_query: câu hỏi kiến thức chung, không mô tả người dùng đang mắc
    """
    raw = text.strip()
    lowered = raw.lower()
    folded_full = _strip_vi_accents(lowered)

    general_info_pattern = re.compile(
        r"(?:la (?:dau hieu|trieu chung|benh) (?:cua benh )?gi"
        r"|co nhung nguyen nhan nao|nguyen nhan (?:cua )?(?:benh|dau)|nguyen nhan nao"
        r"|khi nao can (?:di )?cap cuu|co nguy hiem khong|la gi\b)"
    )
    active_subject_pattern = re.compile(
        r"^\s*bi\b|(?<!\w)(?:toi|em|anh|chi|minh|benh nhan|nguoi nha|bo|me|con|i)\s+"
        r"(?:bi|co|thay|dang|gap|het\s+suc|dau|nhuc|sot|ho|met|chong|buon|non|ngua|noi|o|tieu|kho\s+tho|te|sung|vang|have|has|had|am|feel)\b"
        r"|(?<!\w)(?:dang bi|vua bi|moi bi)\b"
    )
    has_active_subject = bool(active_subject_pattern.search(folded_full))

    # 1. Bảo toàn ngoại lệ khẳng định "không chỉ ... mà còn" / "not only ... but also"
    cleaned = lowered
    cleaned = re.sub(r"(?<!\w)(?:không chỉ|không những|khong chi|khong nhung)\b", " ", cleaned)
    cleaned = re.sub(r"(?<!\w)(?:mà còn|ma con)\b", " , ", cleaned)
    cleaned = re.sub(r"\bnot only\b", " ", cleaned)
    cleaned = re.sub(r"\bbut also\b", " , ", cleaned)

    # 2. Tách mệnh đề tại dấu câu, liên từ đối lập, chuyển tiếp thời gian/chủ thể/đuôi hỏi
    clauses = re.split(
        r"[.;!?]+|\b(?:but|however|yet|nhưng|nhung|mà|ma|song|tuy nhiên|tuy nhien)\b"
        r"|,\s*(?=(?:chỉ|chi|chỉ còn|chi con|vẫn còn|van con|còn|con|vẫn|van|nay|hôm nay|hom nay|hiện tại|hien tai|có nguy hiểm|co nguy hiem|chỉ muốn hỏi|chi muon hoi)\b)"
        r"|(?<=\bchỉ)\s+(?=[a-zà-ỹ])|(?<=\bchi)\s+(?=[a-z])"
        r"|(?<!\w)(?:chỉ còn|chi con|nhưng còn|nhung con|nhưng vẫn|nhung van)(?!\w)"
        r"|(?<!\w)(?:và|va|and)\s+(?=(?:tôi|toi|em|anh|chị|chi|mình|minh|bệnh nhân|benh nhan|người nhà|nguoi nha|con tôi|con toi|bố tôi|bo toi|mẹ tôi|me toi|i)\s+(?:bị|bi|có|co|thấy|thay|đang|dang|gặp|gap|have|has|had|am|feel)\b)",
        cleaned,
    )

    uncertain_cue = re.compile(
        r"(?<!\w)(?:chua ro|khong ro|chua chac(?: chan)?|khong chac(?: chan)?|chua biet|khong biet|chua de y|khong de y|chua nho|khong nho|not sure|unsure|uncertain)(?!\w)"
    )
    neg_cue = re.compile(
        r"(?<!\w)(?:khong(?: con| bi)?(?!\s+(?:dut|ngot|ngung|ha|giam|do|muon an"
        + (r"|dam\s+(?:cham|dat|cu dong)|(?:nham|khep)(?:\s+(?:mat|mi|kin|het|duoc))?|nhan\s+(?:tran|duoc)"
           if tabular else "")
        + r")\b)"
        r"|ko|chu chua|chua\s+(?:bi|co|thay|tung|oi|non|sot|ho|dau|chong\s+mat|tieu|tieu\s+chay)"
        r"|chang|(?<!khong )ngung)(?!\w)"
    )
    ongoing_cue = re.compile(
        r"(?<!\w)(?:van con|van|lien tuc|chua het|chua khoi|den gio|den nay|tro lai|tai phat"
        r"|khong (?:dut|ngot|ngung|ha|giam|do))(?!\w)"
    )
    resolved_cue = re.compile(
        r"(?<!\w)(?:da het|het ca|het roi|khoi roi|resolved|tuan truoc|thang truoc|may hom truoc|hom qua|toi qua|truoc day|truoc co|truoc kia"
        r"|tung(?=\s+(?:bi|gap|co|mac|dau|sot|ho|non|oi|ngua|kho tho)\b)"
        r"|het(?!\s+(?:suc|co|muc|cho\s+noi)))(?!\w)"
    )
    question_clause_cue = re.compile(
        r"(?:^muon hoi\b|co nguy hiem khong|la gi\b|la (?:dau hieu|trieu chung|benh) (?:cua benh )?gi"
        r"|co nhung nguyen nhan nao|nguyen nhan nao|khi nao can (?:di )?cap cuu)"
    )

    english_negation = re.compile(r"\b(?:no|not|without|never|denies)\b")
    scoped_clauses: List[str] = []
    for clause in clauses:
        scoped_parts: List[str] = []
        for part in clause.split(","):
            folded = _strip_vi_accents(part)
            if scoped_parts:
                previous = _strip_vi_accents(scoped_parts[-1])
                continuing_timeline = re.search(r"\btu\b", previous) and ongoing_cue.search(folded)
                continuing_negated_list = (
                    (neg_cue.search(previous) or english_negation.search(previous))
                    and re.search(r"\b(?:hay|hoac|or)\b", folded)
                    and not neg_cue.search(folded)
                )
                if continuing_timeline or continuing_negated_list:
                    scoped_parts[-1] += "," + part
                    continue
            scoped_parts.append(part)
        scoped_clauses.extend(scoped_parts)

    current_clauses: List[str] = []
    past_resolved_clauses: List[str] = []
    negated_clauses: List[str] = []
    uncertain_clauses: List[str] = []
    question_clauses: List[str] = []

    for clause_index, clause in enumerate(scoped_clauses):
        c_raw = clause.strip(" ,")
        if not c_raw:
            continue
        c_fold = _strip_vi_accents(c_raw)

        # Đuôi hỏi không làm mất mô tả của người bệnh
        question_match = question_clause_cue.search(c_fold)
        if question_match:
            prefix = c_raw[: question_match.start()].strip(" ,")
            question_clauses.append(c_raw[question_match.start() :])
            if not prefix or not (
                active_subject_pattern.search(_strip_vi_accents(prefix))
                or (has_active_subject and not question_clause_cue.match(c_fold)
                    and not re.search(r"\bmuon hoi\b", _strip_vi_accents(prefix))
                    and _extract_symptom_ids_from_raw(prefix))
            ):
                continue
            c_raw = prefix
            c_fold = _strip_vi_accents(c_raw)

        # Kiểm tra câu chưa chắc chắn TRƯỚC neg_cue ("chưa rõ...", "không chắc...")
        m_unc = uncertain_cue.search(c_fold)
        if m_unc:
            prefix = c_raw[: m_unc.start()].strip(" ,")
            if prefix and _extract_symptom_ids_from_raw(prefix):
                current_clauses.append(prefix)
            uncertain_clauses.append(c_raw[m_unc.start() :].strip(" ,"))
            continue

        m_neg = neg_cue.search(c_fold)
        if not m_neg and not uses_vietnamese_negation_context(c_raw, c_fold):
            m_neg = english_negation.search(c_fold)
        if m_neg:
            prefix = c_raw[: m_neg.start()].strip(" ,")
            if prefix:
                current_clauses.append(prefix)
            negated_clauses.append(c_raw[m_neg.start() :].strip(" ,"))
            continue

        if ongoing_cue.search(c_fold):
            current_clauses.append(c_raw)
            continue

        m_res = resolved_cue.search(c_fold)
        if tabular and m_res and re.search(r"\b(?:tu|ke tu)\s+$", c_fold[:m_res.start()]):
            # "Từ hôm qua" là thời điểm bắt đầu. Dấu hiệu đã khỏi vẫn có ưu tiên.
            m_res = resolved_cue.search(c_fold, m_res.end())
        if m_res:
            tail = c_raw[m_res.start() :].strip(" ,")
            prefix = c_raw[: m_res.start()].strip(" ,")
            # "… từ hôm qua, nay khỏi rồi" giải quyết mệnh đề triệu chứng ngay trước.
            if (
                tabular and clause_index and current_clauses
                and current_clauses[-1] == scoped_clauses[clause_index - 1].strip(" ,")
                and re.match(r"^(?:(?:nay|gio|hom nay|bay gio|luc nay|hien tai)\s+)?(?:da\s+)?(?:het|khoi)\s+(?:han|roi)\b", c_fold)
                and not _extract_symptom_ids_from_raw(tail)
            ):
                past_resolved_clauses.append(current_clauses.pop())
            if prefix and not _extract_symptom_ids_from_raw(tail):
                past_resolved_clauses.append(c_raw)
            else:
                if prefix and _extract_symptom_ids_from_raw(prefix) and not re.search(
                    r"(?<!\w)(?:nay|hom nay|luc truoc|tu|gio)\b", _strip_vi_accents(prefix)
                ):
                    current_clauses.append(prefix)
                past_resolved_clauses.append(tail)
            continue

        current_clauses.append(c_raw)

    current_text = re.sub(r"\s+", " ", ", ".join(current_clauses)).strip(" ,")
    past_resolved_text = re.sub(r"\s+", " ", ", ".join(past_resolved_clauses)).strip(" ,")
    negated_text = re.sub(r"\s+", " ", ", ".join(negated_clauses)).strip(" ,")
    uncertain_text = re.sub(r"\s+", " ", ", ".join(uncertain_clauses)).strip(" ,")

    is_general_info = bool(
        (general_info_pattern.search(folded_full) or question_clauses)
        and not current_text
        and not past_resolved_text
        and not uncertain_text
    )
    if (
        not is_general_info
        and general_info_pattern.search(folded_full)
        and not has_active_subject
        and not past_resolved_text
        and not uncertain_text
    ):
        is_general_info = True
        current_text = ""

    past_ids = _extract_symptom_ids_from_raw(past_resolved_text)
    current_ids = set(_extract_symptom_ids_from_raw(current_text))
    past_resolved_symptoms = [s for s in past_ids if s not in current_ids]
    uncertain_symptoms = _extract_symptom_ids_from_raw(uncertain_text)

    return {
        "raw_text": raw,
        "current_text": current_text,
        "past_resolved_text": past_resolved_text,
        "past_resolved_symptoms": past_resolved_symptoms,
        "negated_text": negated_text,
        "uncertain_text": uncertain_text,
        "uncertain_symptoms": uncertain_symptoms,
        "subject_role": _detect_patient_subject(raw),
        "is_general_info_query": is_general_info,
    }


def detect_query_flags(text: str, parsed: Dict[str, Any] | None = None) -> Dict[str, bool]:
    p = parsed or parse_symptom_clauses(text)
    raw_lower = text.lower()
    raw_fold = _strip_vi_accents(raw_lower)
    cur_lower = p["current_text"].lower()
    cur_fold = _strip_vi_accents(cur_lower)

    red_flag = False
    if not p["is_general_info_query"] and cur_lower:
        red_flag = any(
            pat in cur_lower or _strip_vi_accents(pat) in cur_fold
            for pat in RED_FLAG_PATTERNS
        ) or ("dau nguc" in cur_fold and "ngat" in cur_fold)

    return {
        "is_treatment_request": any(pat in raw_lower or _strip_vi_accents(pat) in raw_fold for pat in TREATMENT_PATTERNS),
        "red_flag_detected": red_flag,
        "has_folk_concept": any(pat in raw_lower or _strip_vi_accents(pat) in raw_fold for pat in FOLK_CONCEPTS),
        "is_general_info_query": p["is_general_info_query"],
    }


def strip_negated_clauses(text: str) -> str:
    """Trả về phần văn bản mô tả triệu chứng hiện tại đang khẳng định (loại phủ định, tiền sử và chưa chắc)."""
    return parse_symptom_clauses(text)["current_text"]


def map_vietnamese_to_english(text: str) -> Tuple[str, List[str]]:
    """Ánh xạ cụm từ triệu chứng tiếng Việt sang tiếng Anh theo ranh giới từ (không rò rỉ nhãn bệnh)."""
    positive_only = strip_negated_clauses(text)
    matches = _match_vietnamese_symptoms(positive_only)
    matched_pairs = [f"{term} → {label}" for term, label in matches]
    extracted_en = [label for _, label in matches]

    if extracted_en:
        combined = f"{positive_only} " + " ".join(extracted_en)
        return combined.strip(), matched_pairs
    return positive_only, matched_pairs


def _strip_question_tail_for_nmt(text: str) -> str:
    """Loại bỏ đuôi câu hỏi tự vấn (VD: 'Tôi có thể đang bị bệnh gì?') trước khi dịch NMT để giảm nhiễu."""
    cleaned = re.sub(
        r"(?:[,.;!?]+\s*|\s+)(?:tôi|em|mình|anh|chị|bệnh nhân)?\s*(?:có thể )?(?:đang )?(?:bị |mắc )?(?:bệnh gì|là bệnh gì|phải làm sao|có sao không|có nguy hiểm không)\??\s*$",
        "",
        text.strip(),
        flags=re.IGNORECASE,
    )
    return cleaned.strip(" ,.") or text.strip()


def _sanitize_nmt_no_disease_leak(nmt_en: str, positive_vi: str) -> str:
    """Loại bỏ từ khóa lệch nghĩa hoặc tên bệnh bị lộ từ NMT làm nhiễu mô hình TF-IDF."""
    if not nmt_en:
        return ""
    vi_fold = _strip_vi_accents(positive_vi.lower())
    out = nmt_en
    # envit5 hay dịch nhầm "sợ ánh sáng" thành "light - headedness"
    if "so anh sang" in vi_fold:
        out = re.sub(r"\blight\s*-?\s*headedness\b", "visual disturbance", out, flags=re.IGNORECASE)
    # Lớp drug reaction trong Symptom2Disease chứa từ "migraines", tránh lộ từ khóa này khi không có ngữ cảnh thuốc
    has_drug_ctx = bool(re.search(r"\b(?:thuoc|uong thuoc|phan ung thuoc|di ung thuoc|drug|medication)\b", vi_fold))
    if "migraine" in out.lower() and not has_drug_ctx:
        replacement = "throbbing headache visual disturbance blurred vision" if "nua dau" in vi_fold else "severe headache"
        out = re.sub(r"\bmigraines?\b", replacement, out, flags=re.IGNORECASE)
    # envit5 hay bịa thêm "loss of taste" / "loss of smell" khi thấy chuỗi "sốt, ho, khó thở"
    has_taste_loss = bool(re.search(r"\b(?:mat vi giac|mat vi|khong thay vi|loss of taste)\b", vi_fold))
    if not has_taste_loss:
        out = re.sub(r",?\s*\bloss of taste\b(?:\s+and\s+smell)?\s*,?", ", ", out, flags=re.IGNORECASE)
    has_smell_loss = bool(re.search(r"\b(?:mat khuu giac|mat mui|khong ngui|loss of smell)\b", vi_fold))
    if not has_smell_loss:
        out = re.sub(r",?\s*\bloss of smell\b\s*,?", ", ", out, flags=re.IGNORECASE)
    # Khử lặp cụm từ do NMT sinh dư (VD: "fever, cough, ..., fever cough, joint pain" hoặc nối dính đuôi cũ)
    _MASHED_TAILS = (
        ("pain behind the eyes", ("orbital", "eyes", "behind")),
        ("skin rash", ("rash",)),
        ("shortness of breath", ("shortness", "breath")),
        ("high fever", ("fever",)),
        ("joint pain", ("joint",)),
    )
    clauses = [re.sub(r"\s+", " ", c).strip(" ,.") for c in out.split(",")]
    seen_clauses: list[str] = []
    for cl in clauses:
        if not cl:
            continue
        if len(cl.split()) >= 5 and seen_clauses:
            seen_blob = " ".join(seen_clauses).lower()
            stripped = True
            while stripped and len(cl.split()) >= 5:
                stripped = False
                for tail, anchors in _MASHED_TAILS:
                    if cl.lower().endswith(" " + tail) and any(a in seen_blob for a in anchors):
                        cl = cl[: -(len(tail) + 1)].strip(" ,.")
                        stripped = True
        if not cl:
            continue
        words = cl.lower().split()
        if seen_clauses and all(
            any(re.search(rf"\b{re.escape(w)}\b", prev.lower()) for prev in seen_clauses)
            for w in words
        ):
            continue
        seen_clauses.append(cl)
    out = ", ".join(seen_clauses)
    return out


def prepare_english_model_input(user_input: str, positive_only: str) -> Dict[str, Any]:
    """
    Chuẩn bị văn bản đầu vào tiếng Anh cho mô hình ML:
    - Kết hợp từ điển VI_TO_EN_SYMPTOMS (ưu tiên cao) + Dịch máy offline envit5-translation (khi có dấu tiếng Việt).
    - Với tiếng Việt không dấu, không gọi envit5 mà tái tạo câu mẫu tiếng Anh chuẩn từ các cụm từ khóa đã trích xuất.
    """
    mapped_text, vi_matches = map_vietnamese_to_english(user_input)
    nmt_en: str | None = None

    clean_for_nmt = _strip_question_tail_for_nmt(positive_only) if positive_only else ""
    if clean_for_nmt and has_vietnamese_diacritics(clean_for_nmt):
        raw_nmt = translate_vi_to_en_offline(clean_for_nmt)
        if raw_nmt:
            nmt_en = _sanitize_nmt_no_disease_leak(raw_nmt, clean_for_nmt)

    dict_en_terms = [pair.split("→", 1)[1].strip() for pair in vi_matches]
    if nmt_en:
        extra_terms = [t for t in dict_en_terms if t.lower() not in nmt_en.lower()]
        model_text = f"{nmt_en} {' '.join(extra_terms)}".strip() if extra_terms else nmt_en
    elif dict_en_terms and not has_english_symptom_anchor(positive_only):
        # Câu không dấu hoặc từ điển thuần -> ghép câu mẫu tiếng Anh gần văn phong tập train
        model_text = f"I have been experiencing {', '.join(dict_en_terms)}."
    else:
        model_text = mapped_text

    return {
        "mapped_text": mapped_text,
        "vi_matches": vi_matches,
        "nmt_english_text": nmt_en,
        "model_text": model_text,
    }


def has_english_symptom_anchor(text: str) -> bool:
    norm = re.sub(r"[^a-z0-9\s]", " ", text.lower())
    return any(re.search(rf"\b{re.escape(anchor)}\b", norm) for anchor in EN_SYMPTOM_ANCHORS)


_GENERIC_FEATURE_WORDS = set("the and with for from feels feel skin pain ache or of in to on up".split())
_LOCAL_GAP = r"(?:\s+(?!(?:và|hoặc|kèm|nhưng|không)\b)\w+){0,2}\s+"


def _compile_localized_pattern(location: str, symptom: str) -> re.Pattern:
    pattern = rf"(?<!\w)(?:(?:{location}){_LOCAL_GAP}(?:{symptom})|(?:{symptom}){_LOCAL_GAP}(?:{location}))(?!\w)"
    return re.compile(pattern)


_LOCALIZED_PATTERNS = {
    col: (_compile_localized_pattern(location, sign),
          _compile_localized_pattern(_strip_vi_accents(location), _strip_vi_accents(sign)))
    for col, (location, sign) in TABULAR_LOCALIZED_SYMPTOMS.items()
}
_CONTEXTUAL_PATTERNS = {
    col: (re.compile(r"(?<!\w)(?:" + rule + r")(?!\w)"),
          re.compile(r"(?<!\w)(?:" + _strip_vi_accents(rule) + r")(?!\w)"))
    for col, rule in TABULAR_CONTEXTUAL_SYMPTOMS.items()
}


def _normalize_feature_phrase(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.lower().replace("_", " ")))


@lru_cache(maxsize=8)
def _tabular_alias_index(feature_cols: Tuple[str, ...]) -> tuple:
    aliases = {}
    fuzzy = {}
    for col in feature_cols:
        spellings = TABULAR_SYMPTOM_ALIASES.get(col, ())
        for phrase in (col, *spellings):
            key = _normalize_feature_phrase(phrase)
            aliases.setdefault(key, set()).add(col)
            if has_vietnamese_diacritics(phrase):
                aliases.setdefault(_strip_vi_accents(key), set()).add(col)
            elif phrase == col and "." not in phrase:
                words = key.split()
                if 2 <= len(words) <= 5:
                    for token in set(words) - _GENERIC_FEATURE_WORDS:
                        fuzzy.setdefault((len(words), token), []).append((key, col))
    pattern = re.compile(r"(?<!\w)(?:" + "|".join(
        re.escape(phrase) for phrase in sorted(aliases, key=lambda s: (-len(s), s))
    ) + r")(?!\w)") if aliases else re.compile(r"(?!)")
    return aliases, pattern, fuzzy


def _exact_tabular_features(text: str, aliases: dict, pattern: re.Pattern) -> set[str]:
    return {col for match in pattern.finditer(_normalize_feature_phrase(text)) for col in aliases[match[0]]}


def _fuzzy_tabular_features(text: str, aliases: dict, index: dict) -> set[str]:
    """Chỉ sửa lỗi gần tên cột khi còn từ đặc trưng chung và ứng viên dẫn rõ."""
    found = set()
    for clause in re.split(r"[,;.!?]|\b(?:and|but|with)\b", text.lower()):
        words = _normalize_feature_phrase(clause).split()
        for size in range(2, min(5, len(words)) + 1):
            for pos in range(len(words) - size + 1):
                span = words[pos:pos + size]
                phrase = " ".join(span)
                if phrase in aliases:
                    continue
                entries = {item for token in set(span) for item in index.get((size, token), ())}
                ranked = sorted(
                    ((SequenceMatcher(None, phrase, target).ratio(), col) for target, col in entries),
                    reverse=True,
                )
                if ranked and ranked[0][0] >= .88 and (len(ranked) == 1 or ranked[0][0] - ranked[1][0] >= .06):
                    found.add(ranked[0][1])
    return found


def text_to_tabular_vector(text: str, feature_cols: List[str], nmt_en_text: str | None = None) -> Tuple[np.ndarray, List[str]]:
    """Ánh xạ các triệu chứng khẳng định vào đúng schema của bundle."""
    positive_only = parse_symptom_clauses(text, tabular=True)["current_text"]
    if not positive_only:
        return np.zeros((1, len(feature_cols)), dtype=np.float32), []
    aliases, pattern, fuzzy = _tabular_alias_index(tuple(feature_cols))
    if nmt_en_text is None and positive_only and has_vietnamese_diacritics(positive_only):
        nmt_en_text = translate_vi_to_en_offline(positive_only)
        if nmt_en_text:
            nmt_en_text = _sanitize_nmt_no_disease_leak(nmt_en_text, positive_only)

    matched = _exact_tabular_features(positive_only, aliases, pattern)
    plain_vi = not has_vietnamese_diacritics(positive_only)
    matched.update(col for col in feature_cols if col in _LOCALIZED_PATTERNS
                   and _LOCALIZED_PATTERNS[col][plain_vi].search(positive_only.lower()))
    matched.update(col for col, patterns in _CONTEXTUAL_PATTERNS.items()
                   if col in feature_cols and patterns[plain_vi].search(positive_only))
    # "Nôn nao" diễn tả cảm giác buồn nôn. Tránh từ điển chung bóc riêng động từ.
    dictionary_text = re.sub(r"(?<!\w)(?:nôn nao|non nao)(?!\w)", "buồn nôn", positive_only)
    for _, english_phrase in _match_vietnamese_symptoms(dictionary_text):
        matched.update(_exact_tabular_features(english_phrase, aliases, pattern))
    english = strip_negated_clauses(nmt_en_text) if nmt_en_text else positive_only
    if nmt_en_text:
        matched.update(_exact_tabular_features(english, aliases, pattern))
    if english and not has_vietnamese_diacritics(english):
        matched.update(_fuzzy_tabular_features(english, aliases, fuzzy))
    return np.array([[col in matched for col in feature_cols]], dtype=np.float32), [
        col for col in feature_cols if col in matched
    ]


def extract_canonical_symptom_ids(text: str) -> List[str]:
    """Trả về danh sách symptom ID tiếng Anh chuẩn hóa đã trích xuất từ văn bản (sau khi xử lý phủ định)."""
    positive_only = strip_negated_clauses(text)
    if not positive_only:
        return []
    _, vi_matches = map_vietnamese_to_english(text)
    ids: List[str] = []
    for pair in vi_matches:
        _, en_part = pair.split("→", 1)
        ids.append(en_part.strip())
    norm_en = re.sub(r"[^a-z0-9\s]", " ", positive_only.lower())
    for anchor in EN_SYMPTOM_ANCHORS:
        if re.search(rf"\b{re.escape(anchor)}\b", norm_en) and anchor not in " ".join(ids):
            ids.append(anchor)
    return ids


def _rejected_result(
    reason: str,
    start_time: float,
    vi_matches: List[str] | None = None,
    flags: Dict[str, bool] | None = None,
    unsupported_features: List[str] | None = None,
    past_resolved_symptoms: List[str] | None = None,
    uncertain_symptoms: List[str] | None = None,
    nmt_english_text: str | None = None,
    extra: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    fl = flags or {}
    payload: Dict[str, Any] = {
        "status": "rejected",
        "reason": reason,
        "predictions": [],
        "vi_matches": vi_matches or [],
        "matched_tabular_features": [],
        "unsupported_features": unsupported_features or [],
        "past_resolved_symptoms": past_resolved_symptoms or [],
        "uncertain_symptoms": uncertain_symptoms or [],
        "nmt_english_text": nmt_english_text,
        "no_feature_matched": True,
        "empty_input": reason == "empty_input",
        "is_treatment_request": fl.get("is_treatment_request", False),
        "red_flag_detected": fl.get("red_flag_detected", False),
        "has_folk_concept": fl.get("has_folk_concept", False),
        "is_general_info_query": fl.get("is_general_info_query", False),
        "low_confidence_warning": False,
        "confidence_level": "none",
        "degraded_to_single_model": False,
        "active_models": [],
        "inference_ms": round((time.perf_counter() - start_time) * 1000.0, 2),
    }
    if extra:
        payload.update(extra)
    return payload


def _zero_unsupported_tabular_columns(
    X: np.ndarray,
    feature_cols: List[str],
    supported_set: set[str],
) -> np.ndarray:
    """Loại bỏ thực sự các feature không có dữ liệu học (0 trong train) khỏi vector trước khi truyền vào model."""
    X_clean = X.copy()
    for idx, col in enumerate(feature_cols):
        if col not in supported_set:
            X_clean[:, idx] = 0.0
    return X_clean


_GENERIC_FILLER_TOKENS = {
    "currently", "experiencing", "experience", "symptom", "symptoms", "having", "have", "has", "had",
    "feel", "feeling", "felt", "lately", "recently", "like", "information", "received", "able", "unable",
    "days", "day", "today", "yesterday", "morning", "evening", "night", "time", "times", "lot", "really",
}


def _has_meaningful_tfidf_signal(tfidf, text: str) -> bool:
    """Kiểm tra văn bản có chứa ít nhất 1 từ/cụm từ mang nghĩa triệu chứng nằm trong vocabulary TF-IDF (không tính từ khung câu)."""
    vec = tfidf.transform([text])
    if vec.nnz == 0:
        return False
    inv_vocab = getattr(tfidf, "_bacsiai_inv_vocab", None)
    if inv_vocab is None:
        inv_vocab = {idx: term for term, idx in tfidf.vocabulary_.items()}
        setattr(tfidf, "_bacsiai_inv_vocab", inv_vocab)
    matched_terms = [inv_vocab.get(int(idx), "") for idx in vec.indices]
    for term in matched_terms:
        parts = term.split()
        if any(p not in _GENERIC_FILLER_TOKENS for p in parts):
            return True
    return False


def _score_details(raw: np.ndarray, final: np.ndarray, steps: list[str]) -> dict:
    return {
        "kind": "model_score",
        "steps": ["classifier", *steps],
        "raw_top_score": float(raw.max()),
        "final_top_score": float(final.max()),
        "gate": "fixed_heuristic",
    }


def _evaluate_confidence_gating(probs: np.ndarray, ds_type: str) -> Dict[str, Any]:
    """
    Quy tắc cố định trên phân bố điểm cuối, chưa hiệu chỉnh từ Validation.
    Ngưỡng gần phân bố đều chỉ là tín hiệu thiếu bằng chứng.
    """
    sorted_p = np.sort(probs)[::-1]
    p1 = float(sorted_p[0])
    p2 = float(sorted_p[1]) if len(sorted_p) > 1 else 0.0
    margin = p1 - p2
    n_cls = max(2, len(probs))
    uniform_floor = 1.5 / float(n_cls)

    if ds_type == "tabular":
        hard_reject = p1 <= uniform_floor and margin < 0.015
        low_warn = p1 < 0.45 or margin < 0.10
        conf_level = "low" if low_warn else ("medium" if p1 < 0.70 else "high")
    else:
        hard_reject = p1 <= uniform_floor and margin < 0.015
        low_warn = p1 < 0.35 or margin < 0.08
        conf_level = "low" if low_warn else ("medium" if p1 < 0.55 else "high")

    return {
        "hard_reject": hard_reject,
        "low_confidence_warning": low_warn,
        "confidence_level": conf_level,
        "top1_prob": round(p1, 4),
        "top1_margin": round(margin, 4),
    }


@lru_cache(maxsize=4)
def _read_clarification_profiles(dataset: str, run_id: str, split_run_id: str, schema_hash: str) -> dict:
    path = MODEL_DIR / dataset / "clarification_profiles.json"
    if not path.exists():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    expected = (run_id, split_run_id, schema_hash)
    actual = tuple(payload.get(key) for key in ("run_id", "split_run_id", "feature_schema_hash"))
    return payload["profiles"] if actual == expected else {}


def _tabular_profiles(bundle):
    columns = bundle["feature_cols"]
    return _read_clarification_profiles(
        bundle.get("dataset", "disease_symptom_extensive"), bundle.get("run_id"), bundle.get("split_run_id"),
        _compute_feature_schema_hash(list(columns)),
    )


def _tabular_clarification_specs(bundle: dict, query: str, features: list, candidates: list) -> list:
    columns = tuple(bundle["feature_cols"])
    profiles = _tabular_profiles(bundle)
    group = [profiles.get(label, {}) for label in candidates]
    aliases, pattern, _ = _tabular_alias_index(columns)
    known = set(features) | _exact_tabular_features(query, aliases, pattern)
    choices = []
    for col in set().union(*group) - known:
        if col not in TABULAR_SYMPTOM_ALIASES:
            continue
        rates = [profile.get(col, 0.0) for profile in group]
        difference = max(rates) - min(rates)
        if difference >= .2:
            choices.append((difference, max(rates), col))
    if not choices:
        return [{
            "text": "Triệu chứng bắt đầu khi nào, ở vị trí nào và có biểu hiện nào khác đi kèm?",
            "kind": "open_detail", "slot_id": "tabular_more_detail",
        }]
    result = []
    for _, _, col in sorted(choices, reverse=True)[:3]:
        label = TABULAR_SYMPTOM_ALIASES[col][0]
        result.append({
            "text": f"Bạn có {label} không?",
            "kind": "yes_no", "slot_id": f"tabular:{col}", "feature": col,
            "yes_clause": f"có {label}", "no_clause": f"không {label}",
        })
    return result


def _text_needs_clarification(positive_vi: str, vi_matches: List[str], probs: np.ndarray) -> bool:
    """Khi chưa trên 60% hoặc mới nêu <= 1 triệu chứng chung chung (< 75%), hỏi thêm thay vì chốt sớm."""
    if probs.size == 0:
        return False
    top1 = float(np.max(probs))
    if top1 < 0.60:
        return True
    sym_ids = set(_extract_symptom_ids_from_raw(positive_vi))
    if len(sym_ids) > 1 or (not sym_ids and len(vi_matches) > 1):
        return False
    return top1 < 0.75


def _tabular_questions(bundle, query, features, probs):
    order = np.argsort(-probs, kind="stable")
    ranked = order[:5]
    margin = probs[ranked[0]] - probs[ranked[1]] if len(ranked) > 1 else 1.0
    if len(features) >= 4 and probs[ranked[0]] >= .85 and margin >= .025:
        return []
    pool_size = 12 if (len(features) < 4 or probs[ranked[0]] < .50) else 5
    candidates = bundle["label_encoder"].inverse_transform(order[:pool_size])
    return _tabular_clarification_specs(bundle, query, features, candidates)


def _tabular_context_scores(bundle, probs, features, negated_text):
    profiles = _tabular_profiles(bundle)
    labels = bundle["label_encoder"].classes_
    scores = specialty_probabilities(probs, features, labels, profiles)
    if not negated_text:
        return scores
    aliases, pattern, _ = _tabular_alias_index(tuple(bundle["feature_cols"]))
    absent = _exact_tabular_features(negated_text, aliases, pattern) - set(features)
    if not absent:
        return scores
    penalties = [np.prod([1 - .8 * profiles.get(label, {}).get(feature, 0) for feature in absent])
                 for label in labels]
    adjusted = scores * penalties
    return adjusted / adjusted.sum()


def predict_top_k(bundle: Dict[str, Any], user_input: str, top_k: int = 3) -> Dict[str, Any]:
    """Dự đoán Top-k bệnh từ bundle model đã train sẵn với hợp đồng từ chối và sàng lọc an toàn."""
    t0 = time.perf_counter()
    if not user_input or not str(user_input).strip():
        return _rejected_result("empty_input", t0)

    parsed = parse_symptom_clauses(user_input, tabular=bundle["dataset_type"] == "tabular")
    flags = detect_query_flags(user_input, parsed=parsed)
    positive_only = parsed["current_text"]
    past_resolved = parsed["past_resolved_symptoms"]
    uncertain_syms = parsed.get("uncertain_symptoms", [])

    if flags["is_general_info_query"]:
        return _rejected_result(
            "general_info_query",
            t0,
            flags=flags,
            past_resolved_symptoms=past_resolved,
            uncertain_symptoms=uncertain_syms,
        )

    if not positive_only:
        if uncertain_syms:
            reason = "uncertain_only"
        elif past_resolved:
            reason = "past_resolved_only"
        else:
            reason = "all_negated"
        return _rejected_result(
            reason,
            t0,
            flags=flags,
            past_resolved_symptoms=past_resolved,
            uncertain_symptoms=uncertain_syms,
        )

    threshold = bundle.get("ood_scope_threshold")
    if threshold is not None and scope_score(positive_only) >= threshold:
        return _rejected_result(
            "out_of_scope_specialty", t0, flags=flags,
            past_resolved_symptoms=past_resolved, uncertain_symptoms=uncertain_syms,
        )

    ds_type = bundle["dataset_type"]
    model = bundle["model"]
    le = bundle["label_encoder"]

    prep = prepare_english_model_input(user_input, positive_only)
    vi_matches = prep["vi_matches"]
    nmt_en = prep["nmt_english_text"]
    model_text = prep["model_text"]

    matched_features: List[str] = []
    unsupported_features: List[str] = []

    has_signal = bool(vi_matches) or has_english_symptom_anchor(positive_only) or (
        bool(nmt_en) and has_english_symptom_anchor(nmt_en)
    )

    if flags["has_folk_concept"] and not has_signal:
        return _rejected_result(
            "folk_concept_needs_symptoms",
            t0,
            vi_matches,
            flags=flags,
            past_resolved_symptoms=past_resolved,
            uncertain_symptoms=uncertain_syms,
            nmt_english_text=nmt_en,
        )

    if ds_type == "text":
        if not has_signal:
            return _rejected_result(
                "no_symptom_detected",
                t0,
                vi_matches,
                flags=flags,
                past_resolved_symptoms=past_resolved,
                uncertain_symptoms=uncertain_syms,
                nmt_english_text=nmt_en,
            )

        X = [model_text] if bundle.get("uses_raw_text_pipeline") else bundle["vectorizer"].transform([model_text])
        if bundle.get("uses_raw_text_pipeline"):
            tfidf = model.named_steps["tfidf"] if hasattr(model, "named_steps") else model.calibrated_classifiers_[0].estimator.named_steps["tfidf"]
            if tfidf.transform(X).nnz == 0:
                return _rejected_result(
                    "no_symptom_detected",
                    t0,
                    vi_matches,
                    flags=flags,
                    past_resolved_symptoms=past_resolved,
                    uncertain_symptoms=uncertain_syms,
                    nmt_english_text=nmt_en,
                )
            if not _has_meaningful_tfidf_signal(tfidf, model_text):
                return _rejected_result(
                    "out_of_scope_low_confidence",
                    t0,
                    vi_matches,
                    flags=flags,
                    past_resolved_symptoms=past_resolved,
                    uncertain_symptoms=uncertain_syms,
                    nmt_english_text=nmt_en,
                    extra={"no_feature_matched": False},
                )
        elif X.nnz == 0:
            return _rejected_result(
                "no_symptom_detected",
                t0,
                vi_matches,
                flags=flags,
                past_resolved_symptoms=past_resolved,
                uncertain_symptoms=uncertain_syms,
                nmt_english_text=nmt_en,
            )
        elif bundle.get("vectorizer") is not None and not _has_meaningful_tfidf_signal(bundle["vectorizer"], model_text):
            return _rejected_result(
                "out_of_scope_low_confidence",
                t0,
                vi_matches,
                flags=flags,
                past_resolved_symptoms=past_resolved,
                uncertain_symptoms=uncertain_syms,
                nmt_english_text=nmt_en,
                extra={"no_feature_matched": False},
            )
    else:
        feat_cols = bundle["feature_cols"]
        supported_set = get_tabular_supported_features(bundle)
        X_raw, all_matched = text_to_tabular_vector(user_input, feat_cols, nmt_en_text=nmt_en)
        unsupported_features = [c for c in all_matched if c not in supported_set]
        matched_features = [c for c in all_matched if c in supported_set]

        if len(all_matched) == 0:
            return _rejected_result(
                "past_resolved_only" if past_resolved else "no_symptom_detected",
                t0,
                vi_matches,
                flags=flags,
                past_resolved_symptoms=past_resolved,
                uncertain_symptoms=uncertain_syms,
                nmt_english_text=nmt_en,
            )
        if len(matched_features) == 0 and unsupported_features:
            return _rejected_result(
                "unsupported_zero_train_features",
                t0,
                vi_matches,
                flags=flags,
                unsupported_features=unsupported_features,
                past_resolved_symptoms=past_resolved,
                uncertain_symptoms=uncertain_syms,
                nmt_english_text=nmt_en,
            )
        X = _zero_unsupported_tabular_columns(X_raw, feat_cols, supported_set)

    low_conf_warn = False
    conf_level = "high"
    clarification = []
    if hasattr(model, "predict_proba"):
        probs = chat_probabilities(bundle, X) if ds_type == "tabular" else model.predict_proba(X)[0]
        raw_scores = probs
        score_steps = []
        if ds_type == "tabular":
            selected = matching_chat_model(bundle)
            if selected:
                raw_scores = model.predict_proba(X)[0]
                score_steps.extend(["chat_model", "training_prior"])
            probs = _tabular_context_scores(bundle, probs, matched_features, parsed["negated_text"])
            score_steps.append("specialty_and_negation")
            if len(matched_features) >= 4 and probs.max() >= .05:
                probs = rerank_tabular(bundle, X[0], probs)
                score_steps.append("tabular_rerank")
        gating = _evaluate_confidence_gating(probs, ds_type)
        score_details = _score_details(raw_scores, probs, score_steps)
        if gating["hard_reject"] and ds_type == "text":
            return _rejected_result(
                "out_of_scope_low_confidence",
                t0,
                vi_matches,
                flags=flags,
                unsupported_features=unsupported_features,
                past_resolved_symptoms=past_resolved,
                uncertain_symptoms=uncertain_syms,
                nmt_english_text=nmt_en,
                extra={
                    "no_feature_matched": False,
                    "top1_prob": gating["top1_prob"],
                    "top1_margin": gating["top1_margin"],
                    "score_details": score_details,
                },
            )
        low_conf_warn = gating["low_confidence_warning"]
        conf_level = gating["confidence_level"]
        text_clarify = False
        if ds_type == "tabular":
            clarification = _tabular_questions(bundle, user_input, matched_features, probs)
        else:
            text_clarify = _text_needs_clarification(positive_only, vi_matches, probs)
        ranked = np.argsort(-probs, kind="stable") if ds_type == "tabular" else np.argsort(probs)[::-1]
        top_idx = ranked[:top_k]
        predictions = [
            {
                "disease": str(le.inverse_transform([idx])[0]),
                "confidence": round(float(probs[idx]) * 100.0, 2),
            }
            for idx in top_idx
        ]
    else:
        score_details = None
        text_clarify = False
        pred_idx = int(model.predict(X)[0])
        predictions = [
            {"disease": str(le.inverse_transform([pred_idx])[0]), "confidence": None}
        ]
        conf_level = "unknown"

    out_reason = (
        "tabular_needs_clarification"
        if clarification
        else ("text_needs_clarification" if text_clarify else "ok")
    )
    return {
        "status": "ok",
        "reason": out_reason,
        "query_text": user_input,
        "nmt_english_text": nmt_en,
        "predictions": predictions,
        "vi_matches": vi_matches,
        "matched_tabular_features": matched_features,
        "unsupported_features": unsupported_features,
        "past_resolved_symptoms": past_resolved,
        "uncertain_symptoms": uncertain_syms,
        "no_feature_matched": False,
        "empty_input": False,
        "is_treatment_request": flags["is_treatment_request"],
        "red_flag_detected": flags["red_flag_detected"],
        "has_folk_concept": flags["has_folk_concept"],
        "is_general_info_query": flags["is_general_info_query"],
        "low_confidence_warning": low_conf_warn,
        "confidence_level": conf_level,
        "score_details": score_details,
        "tabular_clarification_specs": clarification,
        "degraded_to_single_model": False,
        "active_models": [bundle.get("model_key", "unknown")],
        "inference_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }


def predict_ensemble_top_k(
    bundles_with_weights: List[Tuple[Dict[str, Any], float]],
    user_input: str,
    top_k: int = 3,
) -> Dict[str, Any]:
    """Hội chẩn Soft Voting trên các bundle cùng dataset/run_id; suy biến minh bạch nếu chỉ còn 1 trọng số dương."""
    t0 = time.perf_counter()
    if not bundles_with_weights:
        raise ValueError("Danh sách mô hình Ensemble đang trống.")

    weights = [float(w) for _, w in bundles_with_weights]
    if any(w < 0.0 for w in weights):
        raise ValueError("Trọng số Ensemble không được âm.")
    if abs(sum(weights) - 1.0) > 1e-4:
        raise ValueError(f"Tổng trọng số Ensemble phải bằng 1.0 (hiện tại: {sum(weights):.4f}).")

    ref = bundles_with_weights[0][0]
    ref_ds = ref.get("dataset")
    ref_run = ref.get("run_id")
    ref_classes = list(ref["label_encoder"].classes_)
    for b, _ in bundles_with_weights[1:]:
        if b.get("dataset") != ref_ds:
            raise ValueError("Các mô hình Ensemble không cùng bộ dữ liệu.")
        if ref_run and b.get("run_id") and b.get("run_id") != ref_run:
            raise ValueError("Các mô hình Ensemble không cùng run_id.")
        if list(b["label_encoder"].classes_) != ref_classes:
            raise ValueError("Thứ tự lớp giữa các mô hình Ensemble không khớp.")

    active = [(b, w) for b, w in bundles_with_weights if w > 0.0]
    if len(active) == 1:
        single_res = predict_top_k(active[0][0], user_input, top_k=top_k)
        single_res["degraded_to_single_model"] = True
        single_res["active_models"] = [active[0][0].get("model_key", "unknown")]
        return single_res

    gate_res = predict_top_k(active[0][0], user_input, top_k=top_k)
    if gate_res["status"] == "rejected" and gate_res["reason"] != "out_of_scope_low_confidence":
        gate_res["active_models"] = [b.get("model_key", "unknown") for b, _ in active]
        return gate_res

    positive_only = parse_symptom_clauses(user_input, tabular=ref["dataset_type"] == "tabular")["current_text"]
    prep = prepare_english_model_input(user_input, positive_only)
    vi_matches = prep["vi_matches"]
    nmt_en = prep["nmt_english_text"]
    model_text = prep["model_text"]

    ds_type = ref["dataset_type"]
    le = ref["label_encoder"]
    matched_features: List[str] = []

    if ds_type == "text":
        X_raw = [model_text]
    else:
        feat_cols = ref["feature_cols"]
        supported_set = get_tabular_supported_features(ref)
        X_tab_raw, all_matched = text_to_tabular_vector(user_input, feat_cols, nmt_en_text=nmt_en)
        matched_features = [c for c in all_matched if c in supported_set]
        X_tab = _zero_unsupported_tabular_columns(X_tab_raw, feat_cols, supported_set)

    total_probs = np.zeros(len(le.classes_), dtype=np.float64)
    raw_ensemble = total_probs.copy()
    score_steps = ["weighted_ensemble"]
    for b, w in active:
        m = b["model"]
        if not hasattr(m, "predict_proba"):
            raise ValueError(f"Mô hình {b.get('model_key')} không hỗ trợ predict_proba cho Ensemble.")
        X_in = (X_raw if b.get("uses_raw_text_pipeline") else b["vectorizer"].transform(X_raw)) if ds_type == "text" else X_tab
        raw = m.predict_proba(X_in)[0]
        raw_ensemble += raw * w
        if ds_type == "tabular" and matching_chat_model(b):
            total_probs += chat_probabilities(b, X_in) * w
            score_steps.extend(["chat_model", "training_prior"])
        else:
            total_probs += raw * w

    clarification = []
    if ds_type == "tabular":
        negated = parse_symptom_clauses(user_input, tabular=True)["negated_text"]
        total_probs = _tabular_context_scores(ref, total_probs, matched_features, negated)
        score_steps.append("specialty_and_negation")
        clarification = _tabular_questions(ref, user_input, matched_features, total_probs)

    gating = _evaluate_confidence_gating(total_probs, ds_type)
    if gating["hard_reject"] and ds_type == "text":
        return _rejected_result(
            "out_of_scope_low_confidence",
            t0,
            vi_matches,
            flags={
                "is_treatment_request": gate_res.get("is_treatment_request", False),
                "red_flag_detected": gate_res.get("red_flag_detected", False),
                "has_folk_concept": gate_res.get("has_folk_concept", False),
                "is_general_info_query": gate_res.get("is_general_info_query", False),
            },
            unsupported_features=gate_res.get("unsupported_features", []),
            past_resolved_symptoms=gate_res.get("past_resolved_symptoms", []),
            uncertain_symptoms=gate_res.get("uncertain_symptoms", []),
            nmt_english_text=nmt_en,
            extra={
                "no_feature_matched": False,
                "active_models": [b.get("model_key", "unknown") for b, _ in active],
            },
        )

    text_clarify = False
    if ds_type == "text":
        pos_only = parse_symptom_clauses(user_input, tabular=False)["current_text"]
        text_clarify = _text_needs_clarification(pos_only, vi_matches, total_probs)

    top_idx = np.argsort(total_probs)[::-1][:top_k]
    predictions = [
        {
            "disease": str(le.inverse_transform([idx])[0]),
            "confidence": round(float(total_probs[idx]) * 100.0, 2),
        }
        for idx in top_idx
    ]
    out_reason = (
        "tabular_needs_clarification"
        if clarification
        else ("text_needs_clarification" if text_clarify else "ok")
    )
    return {
        "status": "ok",
        "reason": out_reason,
        "query_text": user_input,
        "nmt_english_text": nmt_en,
        "predictions": predictions,
        "vi_matches": vi_matches,
        "matched_tabular_features": matched_features,
        "unsupported_features": gate_res.get("unsupported_features", []),
        "past_resolved_symptoms": gate_res.get("past_resolved_symptoms", []),
        "uncertain_symptoms": gate_res.get("uncertain_symptoms", []),
        "no_feature_matched": False,
        "empty_input": False,
        "is_treatment_request": gate_res.get("is_treatment_request", False),
        "red_flag_detected": gate_res.get("red_flag_detected", False),
        "has_folk_concept": gate_res.get("has_folk_concept", False),
        "is_general_info_query": gate_res.get("is_general_info_query", False),
        "low_confidence_warning": gating["low_confidence_warning"],
        "confidence_level": gating["confidence_level"],
        "score_details": _score_details(raw_ensemble, total_probs, score_steps),
        "tabular_clarification_specs": clarification,
        "degraded_to_single_model": False,
        "active_models": [b.get("model_key", "unknown") for b, _ in active],
        "inference_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }


def predict_batch_dataframe(
    bundle: Dict[str, Any],
    df_input: pd.DataFrame,
    allow_partial_rejection: bool = False,
) -> pd.DataFrame:
    """Dự đoán hàng loạt cho Tab 3 dùng chung logic kiểm tra và từ chối với Chat."""
    ds_type = bundle["dataset_type"]
    model = bundle["model"]
    le = bundle["label_encoder"]

    if ds_type == "text":
        text_col = "text" if "text" in df_input.columns else df_input.columns[0]
        raw_texts = df_input[text_col].fillna("").astype(str).tolist()
        if not allow_partial_rejection and any(not t.strip() for t in raw_texts):
            raise ValueError("Cột văn bản chứa giá trị rỗng. Vui lòng điền đầy đủ triệu chứng.")

        statuses, reasons, pred_diseases, confs = [], [], [], []
        for t in raw_texts:
            res = predict_top_k(bundle, t, top_k=1)
            statuses.append(res["status"])
            reasons.append(res["reason"])
            if res["status"] == "ok" and res["predictions"]:
                top1 = res["predictions"][0]
                pred_diseases.append(get_disease_display_name(top1["disease"]))
                confs.append(top1["confidence"])
            else:
                pred_diseases.append("")
                confs.append(None)

        out = df_input.copy()
        out["status"] = statuses
        out["reason"] = reasons
        out["predicted_disease"] = pred_diseases
        out["confidence_pct"] = confs
        return out

    feat_cols = bundle["feature_cols"]
    supported_set = get_tabular_supported_features(bundle)
    missing = [c for c in feat_cols if c not in df_input.columns]
    if missing:
        raise ValueError(f"Thiếu {len(missing)} cột triệu chứng (ví dụ: {missing[:3]}).")
    X_raw = df_input[feat_cols].to_numpy(dtype=np.float32)
    if np.isnan(X_raw).any() or not np.isin(X_raw, [0.0, 1.0]).all():
        raise ValueError("Dữ liệu bảng triệu chứng chỉ chấp nhận giá trị nhị phân 0 hoặc 1.")

    supported_mask = np.array([c in supported_set for c in feat_cols], dtype=bool)
    unsupported_idx = [idx for idx, c in enumerate(feat_cols) if c not in supported_set]
    X_clean = _zero_unsupported_tabular_columns(X_raw, feat_cols, supported_set)

    statuses, reasons, pred_diseases, confs, unsup_list = [], [], [], [], []
    supported_sums = X_clean[:, supported_mask].sum(axis=1)
    if hasattr(model, "predict_proba"):
        probs = model.predict_proba(X_clean)
        pred_idx = probs.argmax(axis=1)
        max_probs = np.round(probs.max(axis=1) * 100.0, 2)
    else:
        pred_idx = model.predict(X_clean)
        max_probs = [None] * len(X_clean)

    pred_labels = le.inverse_transform(pred_idx)
    for i in range(len(X_clean)):
        row_unsup = [feat_cols[j] for j in unsupported_idx if X_raw[i, j] == 1.0]
        unsup_list.append(", ".join(row_unsup))
        if supported_sums[i] == 0:
            statuses.append("rejected")
            reasons.append("unsupported_zero_train_features" if row_unsup else "no_symptom_detected")
            pred_diseases.append("")
            confs.append(None)
        else:
            statuses.append("ok")
            reasons.append("ok")
            pred_diseases.append(get_disease_display_name(str(pred_labels[i])))
            confs.append(None if max_probs[i] is None else float(max_probs[i]))

    out = df_input.copy()
    out["status"] = statuses
    out["reason"] = reasons
    out["predicted_disease"] = pred_diseases
    out["confidence_pct"] = confs
    out["unsupported_features"] = unsup_list
    return out


def build_clarifying_question_specs(result: Dict[str, Any], state: Dict[str, Any] | None = None) -> List[Dict[str, Any]]:
    """Tạo danh sách câu hỏi làm rõ kèm metadata loại câu hỏi và slot cập nhật cho hội thoại nhiều lượt."""
    if result.get("status", "ok") != "ok" or result.get("red_flag_detected") or result.get("is_general_info_query"):
        return []
    if "displayed_question_specs" in result:
        return result["displayed_question_specs"]

    query = result.get("query_text", "")
    parsed = parse_symptom_clauses(query) if query else {}
    current = " ".join(
        _extract_symptom_ids_from_raw(parsed["current_text"]) if query else
        list(result.get("vi_matches", [])) + list(result.get("matched_tabular_features", []))
    ).lower()

    uncertain_state_text = " ".join((state or {}).get("uncertain_clauses", []))
    uncertain_ids = " ".join(
        list(result.get("uncertain_symptoms", []))
        + _extract_symptom_ids_from_raw(parsed.get("uncertain_text", ""))
        + _extract_symptom_ids_from_raw(uncertain_state_text)
    )
    known = " ".join([
        current,
        " ".join(_extract_symptom_ids_from_raw(parsed.get("negated_text", ""))),
        " ".join(result.get("past_resolved_symptoms", parsed.get("past_resolved_symptoms", []))),
        uncertain_ids,
    ]).lower()
    current_raw = _strip_vi_accents(parsed.get("current_text", ""))
    negated_raw = _strip_vi_accents(parsed.get("negated_text", ""))

    def has(text: str, pattern: str) -> bool:
        return bool(re.search(rf"\b(?:{pattern})\b", text))

    specs: List[Dict[str, Any]] = []
    coughing = has(current, r"cough|coughing")
    if coughing:
        if not has(known, r"dry cough|phlegm|sputum"):
            specs.append({"text": "Bạn ho khan hay ho có đờm?", "kind": "choice", "slot_id": "cough_type"})
        else:
            accompanying = [
                (label, pos_c, neg_c, slot_id)
                for pattern, label, pos_c, neg_c, slot_id in [
                    (r"shortness of breath|breathlessness|difficulty breathing", "khó thở", "khó thở", "không khó thở", "shortness_of_breath"),
                    (r"chest pain|chest tightness", "tức ngực", "tức ngực", "không tức ngực", "chest_pain"),
                ]
                if not has(known, pattern)
            ]
            if len(accompanying) == 1:
                label, pos_c, neg_c, slot_id = accompanying[0]
                specs.append({
                    "text": f"Khi ho, bạn có {label} không?",
                    "kind": "yes_no",
                    "yes_clause": pos_c,
                    "no_clause": neg_c,
                    "slot_id": slot_id,
                })
            elif len(accompanying) > 1:
                labels = " hoặc ".join(item[0] for item in accompanying)
                specs.append({"text": f"Khi ho, bạn có {labels} không?", "kind": "multi_yes_no", "slot_id": "cough_accompany"})

    if has(current, r"nausea"):
        if not has(known, r"vomiting"):
            specs.append({"text": "Bạn chỉ buồn nôn hay đã nôn thành lần?", "kind": "choice", "slot_id": "nausea_vomiting"})
        elif coughing and not re.search(r"sau (?:con )?ho", current_raw) and not re.search(r"khong sau (?:con )?ho", negated_raw):
            specs.append({
                "text": "Buồn nôn có xuất hiện ngay sau cơn ho không?",
                "kind": "yes_no",
                "yes_clause": "buồn nôn sau cơn ho",
                "no_clause": "buồn nôn không sau cơn ho",
                "slot_id": "nausea_after_cough",
            })
    elif has(current, r"vomiting") and not re.search(r"\d+\s*lan", current_raw):
        specs.append({"text": "Bạn đã nôn bao nhiêu lần?", "kind": "open_detail", "slot_id": "vomit_count"})

    if has(current, r"dizziness") and not re.search(r"quay cuong|xoay tron|dung day|dung len|xay xam|toi sam", current_raw):
        specs.append({"text": "Bạn chóng mặt kiểu quay cuồng hay xây xẩm khi đứng dậy?", "kind": "choice", "slot_id": "dizziness_type"})

    if has(current, r"(?:abdominal|stomach|pelvic) pain"):
        if not has(current, r"(?:upper|lower) abdominal pain|pelvic pain") and not re.search(r"thuong vi|bung duoi|quanh ron", current_raw):
            specs.append({"text": "Bạn đau bụng ở vị trí nào: thượng vị, quanh rốn hay bụng dưới?", "kind": "choice", "slot_id": "abdomen_loc"})
        else:
            accompanying = [
                (label, pos_c, neg_c, kind, slot_id)
                for pattern, label, pos_c, neg_c, kind, slot_id in [
                    (r"diarrhea|diarrhoea", "tiêu chảy", "tiêu chảy", "không tiêu chảy", "yes_no", "diarrhea"),
                    (r"nausea|vomiting", "buồn nôn hoặc nôn", None, None, "multi_yes_no", "nausea_or_vomit"),
                ]
                if not has(known, pattern)
            ]
            if len(accompanying) == 1:
                label, pos_c, neg_c, kind, slot_id = accompanying[0]
                if kind == "yes_no":
                    specs.append({
                        "text": f"Ngoài đau bụng, bạn có {label} không?",
                        "kind": "yes_no",
                        "yes_clause": pos_c,
                        "no_clause": neg_c,
                        "slot_id": slot_id,
                    })
                else:
                    specs.append({
                        "text": f"Ngoài đau bụng, bạn có {label} không?",
                        "kind": "multi_yes_no",
                        "slot_id": slot_id,
                    })
            elif len(accompanying) > 1:
                labels = " hoặc ".join(item[0] for item in accompanying)
                specs.append({"text": f"Ngoài đau bụng, bạn có {labels} không?", "kind": "multi_yes_no", "slot_id": "abdomen_accompany"})

    if has(current, r"heartburn|acid reflux|regurgitation") and not re.search(r"sau an|sau khi an|khi nam|nam xuong", current_raw):
        specs.append({"text": "Ợ chua hoặc nóng rát có xuất hiện sau ăn hay khi nằm xuống không?", "kind": "choice", "slot_id": "reflux_timing"})

    if has(current, r"urination|urinating|urine"):
        if not has(known, r"blood in urine"):
            specs.append({
                "text": "Bạn có thấy máu trong nước tiểu không?",
                "kind": "yes_no",
                "yes_clause": "tiểu ra máu",
                "no_clause": "không tiểu ra máu",
                "slot_id": "blood_in_urine",
            })
        elif not re.search(r"mau|mui|duc", current_raw):
            specs.append({"text": "Nước tiểu có đục, đổi màu hoặc mùi khác thường không?", "kind": "multi_yes_no", "slot_id": "urine_color"})

    if has(current, r"itching|skin rash|skin peeling|scaliness"):
        if not re.search(r"ke chan|da dau|tay|chan|lung|mat|toan than", current_raw):
            specs.append({"text": "Vùng ngứa hoặc nổi mẩn nằm ở đâu trên cơ thể?", "kind": "open_detail", "slot_id": "rash_loc"})
        elif not has(known, r"peeling|scaliness") and not re.search(r"mun nuoc|ri dich|dong vay", current_raw):
            specs.append({"text": "Vùng da đó có mụn nước, rỉ dịch hay bong tróc không?", "kind": "multi_yes_no", "slot_id": "rash_detail"})

    if has(current, r"headache") and not re.search(r"nua dau|mot ben|hai ben|vung tran|sau gay", current_raw):
        specs.append({"text": "Bạn đau đầu ở một bên, hai bên hay vị trí nào cụ thể?", "kind": "choice", "slot_id": "headache_loc"})

    if has(current, r"fever") and not re.search(r"\d+(?:[.,]\d+)?\s*(?:do|°c|°)\b", current_raw):
        specs.append({"text": "Bạn đã đo nhiệt độ chưa, cao nhất bao nhiêu độ?", "kind": "open_detail", "slot_id": "fever_temp"})

    duration_known = bool(re.search(
        r"(?:\d+|mot|hai|ba|bon|nam|sau|bay|tam|chin|muoi)\s*(?:ngay|hom|gio|phut|tuan|thang|nam)\b"
        r"|hom qua|toi qua|sang nay|tu sang|tu toi|tu trua",
        current_raw,
    ))
    if result.get("tabular_clarification_specs"):
        direct_questions = result["tabular_clarification_specs"]
        # Câu ưu tiên chỉ được nhận đáp án ngắn khi nó là một câu Có/Không.
        first = [{**specs[0], "primary": True}] if specs and specs[0]["kind"] == "yes_no" else []
        accepted = [q for q in direct_questions if all(
            q.get("yes_clause", "").removeprefix("có ") != legacy.get("yes_clause", "").removeprefix("có ")
            for legacy in first
        )]
        return (first + accepted)[:3]
    if current and not duration_known:
        specs.append({"text": "Các triệu chứng bạn vừa mô tả bắt đầu từ khi nào?", "kind": "duration", "slot_id": "duration"})
    return specs[:3]


def build_clarifying_questions(result: Dict[str, Any], state: Dict[str, Any] | None = None) -> List[str]:
    """Hỏi tối đa 3 chi tiết còn thiếu từ triệu chứng, không suy ngược từ nhãn bệnh."""
    return [spec["text"] for spec in build_clarifying_question_specs(result, state=state)]


def build_suggested_symptoms(result: Dict[str, Any], limit: int = 8) -> List[str]:
    """Gợi ý các triệu chứng mẫu tiếng Việt liên quan đến nhóm bệnh ứng viên để người dùng bấm chọn nhanh."""
    if not isinstance(result, dict):
        return []
    preds = result.get("predictions") or []
    specs = result.get("tabular_clarification_specs") or []
    if not preds and not specs:
        return []

    seen_folded: set[str] = set()
    for m in result.get("vi_matches") or []:
        head = str(m).split("→")[0].split("->")[0].strip().lower()
        if head:
            seen_folded.add(_strip_vi_accents(head))
    for feat in result.get("matched_tabular_features") or []:
        aliases = TABULAR_SYMPTOM_ALIASES.get(str(feat))
        if aliases:
            seen_folded.add(_strip_vi_accents(aliases[0].lower()))

    query_folded = _strip_vi_accents(str(result.get("query_text") or "").lower())
    out: List[str] = []
    out_folded: set[str] = set()

    def _add_candidate(sym_vi: str) -> None:
        clean = sym_vi.strip()
        if not clean:
            return
        folded = _strip_vi_accents(clean.lower())
        if folded in seen_folded or folded in out_folded:
            return
        if folded and folded in query_folded:
            return
        out_folded.add(folded)
        out.append(clean)

    for spec in specs:
        col = str(spec.get("symptom_col") or "")
        aliases = TABULAR_SYMPTOM_ALIASES.get(col)
        if aliases:
            _add_candidate(aliases[0])

    for pred in preds[:4]:
        disease_key = str(pred.get("disease") or "").strip().lower()
        for sym in DISEASE_SUGGESTED_SYMPTOMS_VI.get(disease_key, ()):
            _add_candidate(sym)
            if len(out) >= limit:
                return out

    if len(out) < 4:
        for sym in QUICK_SYMPTOMS_VI:
            _add_candidate(sym)
            if len(out) >= min(limit, 6):
                break

    return out[:limit]


def format_chatbot_reply(result: Dict[str, Any], dataset_key: str, model_key: str) -> str:
    """Sinh câu trả lời chuẩn y tế 100% tiếng Việt (Offline Template)."""
    reason = result.get("reason", "")
    red_flag = bool(result.get("red_flag_detected"))
    is_treatment = bool(result.get("is_treatment_request"))
    unsupported = result.get("unsupported_features", [])

    prefix_lines: List[str] = []
    if red_flag:
        prefix_lines.append(
            "> **Cảnh báo dấu hiệu nguy hiểm:** Mô tả có dấu hiệu cảnh báo cần được thăm khám cấp cứu hoặc đến cơ sở y tế ngay lập tức; "
            "không nên tự theo dõi tại nhà hoặc chờ kết quả đối chiếu từ mô hình."
        )
    if is_treatment:
        prefix_lines.append(
            "> **Giới hạn phạm vi điều trị / dùng thuốc:** Bộ dữ liệu của hệ thống chỉ chứa thông tin triệu chứng và nhãn bệnh để đối chiếu tham khảo, "
            "**không kê đơn và không cung cấp thông tin thuốc, phác đồ điều trị hay liều dùng**. Vui lòng hỏi bác sĩ hoặc dược sĩ."
        )

    if reason == "conversation_reset":
        return (
            f"### Đã bắt đầu trường hợp mới (`{dataset_key}` | `{model_key}`)\n"
            "- Trạng thái hội thoại cũ đã được xóa. Hãy mô tả các triệu chứng hiện tại bạn đang gặp."
        )

    if reason == "subject_switch_confirmation":
        cur_sub = _SUBJECT_LABELS_VI.get(result.get("current_subject_role") or "self", "ca hiện tại")
        new_sub = _SUBJECT_LABELS_VI.get(result.get("incoming_subject_role") or "other_person", "người bệnh khác")
        return "\n".join(
            prefix_lines
            + [
                f"### Phát hiện chuyển đổi người bệnh (`{dataset_key}` | `{model_key}`)",
                f"- Hệ thống đang theo dõi triệu chứng của **{cur_sub}**, nhưng tin nhắn mới nhắc tới **{new_sub}**.",
                "- Để không trộn lẫn triệu chứng của hai người khác nhau, hệ thống tạm giữ nguyên ca cũ. Hãy bấm nút **Ca mới** (hoặc gõ `ca mới`) rồi nhập lại triệu chứng của người bệnh mới.",
            ]
        )

    if reason == "ambiguous_reply":
        pending = result.get("pending_questions", [])
        lines = prefix_lines + [
            f"### Cần làm rõ câu trả lời ngắn (`{dataset_key}` | `{model_key}`)",
            "- Câu trả lời của bạn chưa rõ đang trả lời cho câu hỏi nào (hệ thống không tự suy đoán hay phủ định toàn bộ triệu chứng).",
        ]
        if pending:
            lines.append("- **Vui lòng nêu rõ ý bạn muốn trả lời trong các câu sau:**")
            lines.extend(f"  {i}. {q}" for i, q in enumerate(pending, start=1))
        return "\n".join(lines)

    if reason == "uncertain_only":
        unc_list = result.get("uncertain_symptoms", [])
        unc_str = ", ".join(unc_list) if unc_list else "các triệu chứng vừa nêu"
        return "\n".join(
            prefix_lines
            + [
                f"### Thông tin triệu chứng chưa chắc chắn (`{dataset_key}` | `{model_key}`)",
                f"- Bạn cho biết chưa rõ / chưa chắc chắn về `{unc_str}` nên hệ thống không tự khẳng định hay phủ định.",
                "- Hãy bổ sung các triệu chứng bạn đang cảm nhận rõ ràng để mô hình đối chiếu.",
            ]
        )

    if reason == "general_info_query":
        lines = prefix_lines + [
            f"### Câu hỏi kiến thức y khoa chung (`{dataset_key}` | `{model_key}`)",
            "- Câu hỏi của bạn đang hỏi về kiến thức/dấu hiệu bệnh chung, không mô tả triệu chứng bạn đang trực tiếp mắc phải.",
            "- **Gợi ý:** Nếu bạn hoặc người thân đang có triệu chứng thực tế, hãy mô tả các triệu chứng hiện tại đang gặp (ví dụ: *tôi bị sốt, đau đầu, buồn nôn...*).",
        ]
        return "\n".join(lines)

    if reason == "past_resolved_only":
        past_list = result.get("past_resolved_symptoms", [])
        past_str = ", ".join(past_list) if past_list else "các triệu chứng trước đây"
        lines = prefix_lines + [
            f"### Triệu chứng đã hết / thuộc tiền sử (`{dataset_key}` | `{model_key}`)",
            f"- Hệ thống ghi nhận bạn nhắc đến triệu chứng đã hết hoặc thuộc tiền sử (`{past_str}`) và **hiện chưa có triệu chứng đang diễn tiến** để đối chiếu.",
            "- **Gợi ý:** Nếu bạn vẫn còn triệu chứng nào đang gặp ở hiện tại, hãy mô tả rõ để mô hình đối chiếu.",
        ]
        return "\n".join(lines)

    if reason == "folk_concept_needs_symptoms":
        lines = prefix_lines + [
            f"### Cần mô tả triệu chứng thực tế (`{dataset_key}` | `{model_key}`)",
            "- Các khái niệm dân gian như *nóng trong, gan yếu, trúng gió* **không phải là kết luận y khoa** và không nằm trong nhãn bệnh của mô hình.",
            "- **Gợi ý:** Hãy mô tả cụ thể các triệu chứng thực tế bạn đang gặp (ví dụ: *sốt cao, đau đầu, chóng mặt, buồn nôn, phát ban, vàng da, đau bụng...*).",
        ]
        return "\n".join(lines)

    if reason == "unsupported_zero_train_features":
        lines = prefix_lines + [
            f"### Triệu chứng ngoài dữ liệu huấn luyện (`{dataset_key}` | `{model_key}`)",
            f"- Hệ thống nhận diện được đặc trưng `{', '.join(unsupported)}`, nhưng **cột dữ liệu này có 0 mẫu dương tính trong tập huấn luyện** của bộ `{dataset_key}`, nên mô hình không có dữ liệu để đối chiếu.",
            "- **Gợi ý:** Bạn có thể bổ sung thêm triệu chứng đi kèm khác hoặc chuyển sang bộ **`symptom2disease`** / **`symptom_to_diagnosis`** để phân tích văn bản tự nhiên.",
        ]
        return "\n".join(lines)

    if reason == "out_of_scope_specialty":
        return "\n".join(prefix_lines + [
            "### Mô tả có dấu hiệu ngoài phạm vi của mô hình này",
            "- Hệ thống chưa có lớp bệnh phù hợp để đưa ra dự đoán từ mô tả này.",
        ])

    if reason == "out_of_scope_low_confidence":
        lines = prefix_lines + [
            f"### Độ tin cậy quá thấp / Có thể ngoài phạm vi bệnh (`{dataset_key}` | `{model_key}`)",
            "- Hệ thống ghi nhận mô tả triệu chứng nhưng **phân bố xác suất giữa các bệnh quá dàn trải (sát ngưỡng ngẫu nhiên)**, chưa đủ cơ sở gợi ý bệnh trong danh mục của bộ dữ liệu này.",
            "- **Gợi ý:** Hãy bổ sung thêm triệu chứng cụ thể hơn (vị trí đau, thời gian, triệu chứng đi kèm), thử chuyển bộ dữ liệu khác, hoặc đi khám trực tiếp tại cơ sở y tế.",
        ]
        return "\n".join(lines)

    if reason == "insufficient_evidence":
        return "\n".join(prefix_lines + [
            "### Chưa đủ cơ sở để đưa ra kết quả tham khảo",
            "Những triệu chứng đã ghi nhận vẫn chưa đủ để phân biệt các khả năng trong bộ dữ liệu.",
        ])

    if result.get("no_feature_matched"):
        lines = prefix_lines + [
            f"### Chưa đủ thông tin triệu chứng (`{dataset_key}` | `{model_key}`)",
            "- Hệ thống chưa trích xuất được từ khóa triệu chứng phù hợp với dữ liệu của bộ này.",
            "- **Gợi ý:** Hãy mô tả rõ hơn bằng tiếng Việt (VD: *sốt cao, đau đầu, buồn nôn, phát ban, ho, tiểu buốt...*), "
            "hoặc chuyển sang bộ **`symptom2disease`** để phân tích mô tả tự nhiên tốt hơn.",
        ]
        return "\n".join(lines)

    if reason in ("tabular_needs_clarification", "text_needs_clarification"):
        conf_note = "Các triệu chứng hiện tại chưa đủ để phân biệt các khả năng. "
        return "\n".join(prefix_lines + [
            "### Cần thêm thông tin triệu chứng",
            conf_note + "Bạn có thể mô tả thêm triệu chứng hoặc trả lời câu hỏi gợi ý nếu có.",
            *[f"{index}. {question}" for index, question in enumerate(build_clarifying_questions(result), 1)],
            "Bạn có thể mô tả thêm triệu chứng mới hoặc trả lời theo số, chẳng hạn `1: có, 2: không`.",
            "> **Lưu ý y tế:** Kết quả đối chiếu chỉ mang tính tham khảo. Hãy hỏi bác sĩ để được chẩn đoán.",
        ])

    preds = result["predictions"]
    top1 = preds[0]
    disease_display = get_disease_display_name(top1["disease"])
    conf_str = f"điểm mô hình `{top1['confidence']}%`" if top1["confidence"] is not None else "chưa có điểm mô hình"

    lines = prefix_lines + [
        f"### Kết quả phân tích (`{dataset_key}` | `{model_key}`)",
        f"- **Dự đoán khả năng cao nhất (trong phạm vi bộ dữ liệu):** **{disease_display}** ({conf_str})",
        f"- **Thông tin bệnh lý:** {get_disease_description(top1['disease'])}",
    ]
    if result.get("low_confidence_warning"):
        lines.append(
            "- **Lưu ý độ tin cậy thấp:** Mức độ khớp giữa các triệu chứng hiện tại và nhãn bệnh còn thấp hoặc khá cân bằng giữa nhiều khả năng (có thể do thiếu triệu chứng đặc hiệu hoặc bệnh nằm ngoài danh mục dữ liệu)."
        )
    if len(preds) > 1:
        others = ", ".join(
            f"{get_disease_display_name(p['disease'])} ({p['confidence']}%)"
            if p["confidence"] is not None
            else get_disease_display_name(p["disease"])
            for p in preds[1:]
        )
        lines.append(f"- **Các khả năng liên quan khác:** {others}")

    if result.get("nmt_english_text"):
        lines.append(f"- **Câu tiếng Anh chuyển đổi (NMT Offline):** `{result['nmt_english_text']}`")
    if result["vi_matches"]:
        lines.append(f"- **Triệu chứng đã nhận diện (Từ điển):** {', '.join(result['vi_matches'])}")
    if result["matched_tabular_features"]:
        lines.append(f"- **Đặc trưng triệu chứng khớp:** `{', '.join(result['matched_tabular_features'])}`")
    if result.get("past_resolved_symptoms"):
        lines.append(f"- **Triệu chứng đã hết / tiền sử (không dùng để dự đoán hiện tại):** `{', '.join(result['past_resolved_symptoms'])}`")
    if result.get("uncertain_symptoms"):
        lines.append(f"- **Triệu chứng chưa chắc chắn (chưa dùng để khẳng định hay phủ định):** `{', '.join(result['uncertain_symptoms'])}`")
    if unsupported:
        lines.append(
            f"- **Lưu ý đặc trưng chưa có dữ liệu học:** `{', '.join(unsupported)}` có 0 mẫu dương trong tập Train của bộ `{dataset_key}` nên **đã được loại khỏi vector đầu vào** trước khi dự đoán (không tham gia tính điểm)."
        )

    lines.append(f"- **Thời gian suy luận:** `{result['inference_ms']} ms`")
    questions = build_clarifying_questions(result)
    if questions:
        lines.append("\n**Cần hỏi thêm để làm rõ:** Bạn bổ sung giúp những thông tin còn thiếu sau đây.\n")
        lines.extend(f"{i}. {question}" for i, question in enumerate(questions, start=1))
    lines.append(
        "\n> **Lưu ý y tế:** Kết quả trên chỉ mang tính chất tham khảo dựa trên mô hình Học máy, "
        "**không thay thế** chẩn đoán của bác sĩ chuyên khoa. Nếu triệu chứng kéo dài hoặc nghiêm trọng, "
        "bạn nên đến cơ sở y tế để được thăm khám trực tiếp."
    )
    return "\n".join(lines)


def create_empty_dialogue_state() -> Dict[str, Any]:
    """Khởi tạo trạng thái hội thoại nhiều lượt rỗng (100% offline)."""
    return {
        "active": False,
        "subject_role": None,
        "current_clauses": [],
        "negated_clauses": [],
        "past_resolved_clauses": [],
        "uncertain_clauses": [],
        "duration_text": "",
        "pending_questions": [],
        "pending_question_specs": [],
        "asked_question_slots": [],
        "known_details": [],
        "dataset_key": None,
        "model_key": None,
        "turn_count": 0,
    }


def _clean_subject_prefix(clause: str) -> str:
    """Loại bỏ tiền tố xưng hô đầu mệnh đề (VD: 'Tôi bị sốt cao' -> 'sốt cao') để hiển thị gọn và tránh lặp."""
    cleaned = re.sub(
        r"^(?:tôi|em|mình|anh|chị)\s+(?:đang\s+)?(?:bị|cảm thấy|thấy|có biểu hiện|gặp)\s+",
        "",
        clause.strip(),
        flags=re.IGNORECASE,
    )
    return cleaned.strip(" ,.")


def _split_atomic_clauses(text: str) -> List[str]:
    if not text or not text.strip():
        return []
    parts = re.split(
        r"\s*,\s*|\s+(?:và|va|and|kèm theo|kem theo|kèm|kem|cùng với|cung voi|cùng|cung|với|voi)\s+",
        text.strip(),
    )
    cleaned = [_clean_subject_prefix(p) for p in parts]
    return [p for p in cleaned if p]


def _merge_unique_clauses(existing: List[str], incoming: List[str]) -> List[str]:
    merged = list(existing)
    existing_folded = {_strip_vi_accents(c.lower()) for c in merged}
    for item in incoming:
        clean = item.strip(" ,.")
        if not clean:
            continue
        fold = _strip_vi_accents(clean.lower())
        if fold not in existing_folded:
            merged.append(clean)
            existing_folded.add(fold)
    return merged


def _remove_symptoms_from_clauses(
    clauses: List[str],
    target_ids: set[str],
    preserve_relational: bool = False,
    incoming_fold: str = "",
) -> List[str]:
    """
    Loại bỏ đúng triệu chứng trong target_ids khỏi danh sách mệnh đề mà không xóa các triệu chứng khác.
    Khi preserve_relational=True, bảo toàn các mệnh đề chi tiết quan hệ đã trả lời (VD: 'buồn nôn không sau cơn ho')
    trừ khi lượt mới thực sự nhắc lại cùng chi tiết quan hệ đó.
    """
    if not target_ids:
        return list(clauses)
    kept: List[str] = []
    for cl in clauses:
        sub_parts = _split_atomic_clauses(cl)
        for sub in sub_parts:
            sub_fold = _strip_vi_accents(sub.lower())
            if preserve_relational and _RELATIONAL_CLAUSE_RE.search(sub_fold):
                # Chỉ xóa chi tiết quan hệ cũ nếu câu mới có đề cập trực tiếp tới quan hệ đó
                rel_match = _RELATIONAL_CLAUSE_RE.search(sub_fold)
                if rel_match and rel_match.group(0) not in incoming_fold:
                    kept.append(sub)
                    continue
            sub_ids = set(_extract_symptom_ids_from_raw(sub))
            if not (sub_ids & target_ids):
                kept.append(sub)
    return kept


def _compose_state_query(state: Dict[str, Any]) -> str:
    """Tổng hợp câu mô tả có cấu trúc từ trạng thái hội thoại hiện tại (không nối mù lịch sử)."""
    cur = list(state.get("current_clauses", []))
    dur = str(state.get("duration_text", "")).strip()
    if cur and dur:
        cur_fold = _strip_vi_accents(" ".join(cur).lower())
        dur_fold = _strip_vi_accents(dur.lower())
        if dur_fold not in cur_fold:
            cur.append(dur)

    segments: List[str] = []
    if cur:
        segments.append(", ".join(cur))
    if state.get("negated_clauses"):
        segments.append(", ".join(state["negated_clauses"]))
    if state.get("past_resolved_clauses"):
        segments.append(", ".join(state["past_resolved_clauses"]))
    if state.get("uncertain_clauses"):
        segments.append(", ".join(state["uncertain_clauses"]))
    return ". ".join(segments).strip()


def _run_prediction_on_query(
    query: str,
    bundle: Dict[str, Any],
    ensemble_bundles=None,
    top_k: int = 3,
) -> Dict[str, Any]:
    if ensemble_bundles:
        return predict_ensemble_top_k(ensemble_bundles, query, top_k=top_k)
    return predict_top_k(bundle, query, top_k=top_k)


def _normalize_short_yes_no(fold_text: str) -> str | None:
    """
    Chuẩn hóa lời đáp ngắn có thể kèm từ lễ phép ("dạ không", "không ạ", "vâng, có", "có ạ").
    Từ lễ phép đứng riêng ("dạ", "vâng ạ") trả về "polite_only" để hỏi làm rõ, không tự xác nhận.
    """
    cleaned = re.sub(r"[,.;!?]+", " ", fold_text).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    if not cleaned:
        return None
    tokens = cleaned.split()
    polite_tokens = {"da", "vang", "a", "nha", "nhe", "thua", "bac", "si"}
    core_tokens = [t for t in tokens if t not in polite_tokens]
    if not core_tokens and len(tokens) <= 3:
        return "polite_only"
    core = " ".join(core_tokens)
    if core in {"co", "dung", "roi", "yes"} and len(tokens) <= 4:
        return "yes"
    if core in {"khong", "ko", "chua", "khong co", "chua co", "no"} and len(tokens) <= 4:
        return "no"
    return None


def _numbered_tabular_answers(text, specs):
    pieces = re.split(r"[,;]\s*", text)
    matches = [re.fullmatch(r"([1-3])\s*:\s*(co|khong)", piece.strip()) for piece in pieces]
    if not matches or not all(matches):
        return []
    ids = [int(match[1]) for match in matches]
    if len(set(ids)) != len(ids) or not all(1 <= i <= len(specs) and specs[i - 1]["kind"] == "yes_no" for i in ids):
        return []
    return [(specs[i - 1], match[2] == "co") for i, match in zip(ids, matches)]


def _set_pending_questions(state: dict, result: dict) -> None:
    asked = state["asked_question_slots"]
    specs = [
        spec for spec in build_clarifying_question_specs(result, state=state)
        if spec["slot_id"] not in asked
    ]
    reason = result.get("reason")
    if reason in ("tabular_needs_clarification", "text_needs_clarification"):
        max_turns = 2 if reason == "tabular_needs_clarification" else 5
        if state["turn_count"] >= max_turns:
            result.update(status="rejected", reason="insufficient_evidence", predictions=[],
                          low_confidence_warning=True, confidence_level="low")
            specs = []
    asked.extend(spec["slot_id"] for spec in specs)
    state["pending_question_specs"] = specs
    state["pending_questions"] = [spec["text"] for spec in specs]
    result["displayed_question_specs"] = specs


def process_conversation_turn(
    state: Dict[str, Any],
    user_input: str,
    bundle: Dict[str, Any],
    dataset_key: str,
    model_key: str,
    ensemble_bundles=None,
    top_k: int = 3,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """
    Xử lý một lượt hội thoại có trạng thái:
    - Nhận diện lệnh bắt đầu ca mới / reset trạng thái.
    - Ngăn trộn triệu chứng khi đổi sang người bệnh khác giữa chừng.
    - Tách câu hỏi kiến thức chung (không dự đoán từ ca cũ, không làm mất ca cũ).
    - Xử lý câu trả lời chưa chắc chắn ("chưa rõ", "không chắc") không tự khẳng định hay phủ định.
    - Gắn câu trả lời Có/Không vào 1 câu hỏi yes_no đang chờ; từ chối mơ hồ nếu là câu hỏi lựa chọn/nhiều ý.
    - Hỗ trợ cập nhật hai chiều và giữ nguyên chi tiết quan hệ đã trả lời.
    """
    t0 = time.perf_counter()
    new_state = {
        "active": bool(state.get("active")),
        "subject_role": state.get("subject_role"),
        "current_clauses": list(state.get("current_clauses", [])),
        "negated_clauses": list(state.get("negated_clauses", [])),
        "past_resolved_clauses": list(state.get("past_resolved_clauses", [])),
        "uncertain_clauses": list(state.get("uncertain_clauses", [])),
        "duration_text": str(state.get("duration_text", "")),
        "pending_questions": list(state.get("pending_questions", [])),
        "pending_question_specs": list(state.get("pending_question_specs", [])),
        "asked_question_slots": list(state.get("asked_question_slots", [])),
        "known_details": list(state.get("known_details", [])),
        "dataset_key": state.get("dataset_key"),
        "model_key": state.get("model_key"),
        "turn_count": int(state.get("turn_count", 0)),
    }

    raw = (user_input or "").strip()
    fold = _strip_vi_accents(raw.lower()).strip(" .!?")

    # 1. Yêu cầu bắt đầu trường hợp mới
    if re.fullmatch(r"(?:bat dau (?:lai|truong hop moi|ca moi)|truong hop moi|ca moi|new case|reset)", fold):
        reset_state = create_empty_dialogue_state()
        reset_state["dataset_key"] = dataset_key
        reset_state["model_key"] = model_key
        return reset_state, _rejected_result("conversation_reset", t0)

    parsed_turn = parse_symptom_clauses(raw, tabular=bundle["dataset_type"] == "tabular")
    flags_turn = detect_query_flags(raw, parsed=parsed_turn)

    # 2. Câu hỏi kiến thức chung -> đi qua luồng kiến thức chung, không dự đoán trên ca cũ và giữ nguyên ca cũ
    if parsed_turn["is_general_info_query"]:
        return new_state, _rejected_result("general_info_query", t0, flags=flags_turn)

    # Nếu chưa có ca hoạt động -> xử lý như lượt đầu tiên
    if not new_state["active"]:
        res = _run_prediction_on_query(raw, bundle, ensemble_bundles=ensemble_bundles, top_k=top_k)
        if res["status"] == "ok":
            new_state["active"] = True
            new_state["subject_role"] = parsed_turn.get("subject_role") or "self"
            new_state["current_clauses"] = _split_atomic_clauses(parsed_turn["current_text"])
            new_state["negated_clauses"] = _split_atomic_clauses(parsed_turn["negated_text"])
            new_state["past_resolved_clauses"] = _split_atomic_clauses(parsed_turn["past_resolved_text"])
            new_state["uncertain_clauses"] = _split_atomic_clauses(parsed_turn["uncertain_text"])
            _set_pending_questions(new_state, res)
            new_state["dataset_key"] = dataset_key
            new_state["model_key"] = model_key
            new_state["turn_count"] += 1
        return new_state, res

    # 2b. Kiểm tra chuyển đổi người bệnh giữa chừng (VD: đang theo dõi "Tôi", lượt sau nhập "Con tôi bị...")
    incoming_subject = parsed_turn.get("subject_role")
    active_subject = new_state.get("subject_role") or "self"
    if incoming_subject and incoming_subject != active_subject:
        return new_state, _rejected_result(
            "subject_switch_confirmation",
            t0,
            flags=flags_turn,
            extra={
                "current_subject_role": active_subject,
                "incoming_subject_role": incoming_subject,
                "query_text": _compose_state_query(new_state),
            },
        )

    # 3. Đang trong hội thoại: kiểm tra câu trả lời ngắn Có/Không (có hoặc không có từ lễ phép)/Mơ hồ
    short_ans = _normalize_short_yes_no(fold)
    pending_specs = new_state.get("pending_question_specs") or []
    tabular = bundle["dataset_type"] == "tabular"
    numbered = _numbered_tabular_answers(fold, pending_specs) if tabular else []
    if short_ans is not None or numbered or (tabular and re.match(r"^\d+\s*:", fold)):
        pending_texts = new_state.get("pending_questions") or []
        if (not numbered and short_ans in ("yes", "no") and pending_specs
                and (len(pending_specs) == 1 or (tabular and pending_specs[0].get("primary")))
                and pending_specs[0]["kind"] == "yes_no"):
            numbered = [(pending_specs[0], short_ans == "yes")]
        if numbered:
            for spec, confirmed in numbered:
                clause = spec.get("yes_clause" if confirmed else "no_clause")
                if clause:
                    key = "current_clauses" if confirmed else "negated_clauses"
                    new_state[key] = _merge_unique_clauses(new_state[key], [clause])
                    new_state["known_details"] = _merge_unique_clauses(new_state["known_details"], [clause])
            composed = _compose_state_query(new_state)
            res = _run_prediction_on_query(composed, bundle, ensemble_bundles=ensemble_bundles, top_k=top_k)
            _set_pending_questions(new_state, res)
            new_state["dataset_key"] = dataset_key
            new_state["model_key"] = model_key
            new_state["turn_count"] += 1
            return new_state, res

        res = _rejected_result("ambiguous_reply", t0)
        res["pending_questions"] = pending_texts
        res["query_text"] = _compose_state_query(new_state)
        return new_state, res

    # 4. Kiểm tra đính chính, chưa chắc chắn & cập nhật hai chiều
    turn_cur_ids = set(_extract_symptom_ids_from_raw(parsed_turn["current_text"]))
    turn_neg_ids = set(_extract_symptom_ids_from_raw(parsed_turn["negated_text"]))
    turn_past_ids = set(_extract_symptom_ids_from_raw(parsed_turn["past_resolved_text"]))
    turn_unc_ids = set(_extract_symptom_ids_from_raw(parsed_turn["uncertain_text"]))

    # 4.0. Mệnh đề chưa chắc chắn -> ghi vào uncertain_clauses (không khẳng định, không phủ định)
    if parsed_turn["uncertain_text"]:
        new_state["uncertain_clauses"] = _merge_unique_clauses(
            new_state["uncertain_clauses"],
            _split_atomic_clauses(parsed_turn["uncertain_text"]),
        )
        if turn_unc_ids:
            new_state["current_clauses"] = _remove_symptoms_from_clauses(new_state["current_clauses"], turn_unc_ids)
            new_state["negated_clauses"] = _remove_symptoms_from_clauses(new_state["negated_clauses"], turn_unc_ids)

    # 4a. Triệu chứng đã hết -> loại khỏi current & negated, đưa vào past_resolved
    if turn_past_ids:
        new_state["current_clauses"] = _remove_symptoms_from_clauses(new_state["current_clauses"], turn_past_ids)
        new_state["negated_clauses"] = _remove_symptoms_from_clauses(new_state["negated_clauses"], turn_past_ids)
        new_state["past_resolved_clauses"] = _merge_unique_clauses(
            new_state["past_resolved_clauses"],
            _split_atomic_clauses(parsed_turn["past_resolved_text"]),
        )

    # 4b. Triệu chứng bị phủ định / đính chính khẳng định -> phủ định
    if turn_neg_ids:
        new_state["current_clauses"] = _remove_symptoms_from_clauses(new_state["current_clauses"], turn_neg_ids)
        new_state["negated_clauses"] = _merge_unique_clauses(
            new_state["negated_clauses"],
            _split_atomic_clauses(parsed_turn["negated_text"]),
        )
    elif parsed_turn["negated_text"]:
        new_state["negated_clauses"] = _merge_unique_clauses(
            new_state["negated_clauses"],
            _split_atomic_clauses(parsed_turn["negated_text"]),
        )

    # 4c. Thời gian hoặc triệu chứng khẳng định mới (gỡ phủ định trực tiếp, NHƯNG bảo toàn chi tiết quan hệ đã trả lời)
    duration_match = re.search(
        r"(?:\d+|mot|hai|ba|bon|nam|sau|bay|tam|chin|muoi)\s*(?:ngay|hom|gio|phut|tuan|thang|nam)\b"
        r"|tu\s+(?:hom qua|toi qua|sang nay|sang|toi|trua)\b",
        fold,
    )
    if duration_match and not turn_cur_ids and not turn_neg_ids and not turn_past_ids and not turn_unc_ids:
        new_state["duration_text"] = raw.strip(" .")
        new_state["known_details"] = _merge_unique_clauses(new_state["known_details"], [raw.strip(" .")])
    elif parsed_turn["current_text"]:
        if turn_cur_ids:
            new_state["negated_clauses"] = _remove_symptoms_from_clauses(
                new_state["negated_clauses"],
                turn_cur_ids,
                preserve_relational=True,
                incoming_fold=fold,
            )
            new_state["past_resolved_clauses"] = _remove_symptoms_from_clauses(
                new_state["past_resolved_clauses"], turn_cur_ids
            )
            new_state["uncertain_clauses"] = _remove_symptoms_from_clauses(
                new_state["uncertain_clauses"], turn_cur_ids
            )
        cleaned_cur_clauses = [
            re.sub(
                r"^(?:hien tai|luc nay|bay gio|toi noi nham|noi nham|nham roi)\s*",
                "",
                c,
                flags=re.IGNORECASE,
            ).strip(" ,.")
            for c in _split_atomic_clauses(parsed_turn["current_text"])
        ]
        cleaned_cur_clauses = [
            c for c in cleaned_cur_clauses
            if c and not re.fullmatch(r"(?:noi nham|nham roi|luc nay|hien tai|bay gio)", _strip_vi_accents(c.lower()))
        ]
        if cleaned_cur_clauses:
            new_state["current_clauses"] = _merge_unique_clauses(new_state["current_clauses"], cleaned_cur_clauses)
            new_state["known_details"] = _merge_unique_clauses(new_state["known_details"], cleaned_cur_clauses)

    composed = _compose_state_query(new_state)
    if not composed or not new_state["current_clauses"]:
        past_syms = _extract_symptom_ids_from_raw(", ".join(new_state["past_resolved_clauses"]))
        new_state["active"] = False
        new_state["pending_questions"] = []
        new_state["pending_question_specs"] = []
        reason = "past_resolved_only" if past_syms else "all_negated"
        return new_state, _rejected_result(reason, t0, past_resolved_symptoms=past_syms)

    res = _run_prediction_on_query(composed, bundle, ensemble_bundles=ensemble_bundles, top_k=top_k)
    _set_pending_questions(new_state, res)
    new_state["dataset_key"] = dataset_key
    new_state["model_key"] = model_key
    new_state["turn_count"] += 1
    return new_state, res
