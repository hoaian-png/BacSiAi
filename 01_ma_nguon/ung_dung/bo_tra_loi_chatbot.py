"""
Bộ xử lý Chatbot 100% Offline:
- Ánh xạ triệu chứng Việt -> Anh (từ điển mở rộng gồm từ địa phương & lỗi gõ phổ biến)
- Dự đoán Top-k bệnh từ mô hình ML đã train sẵn
- Hiển thị 100% tiếng Việt kèm mô tả ngắn bệnh lý (Template) không gọi LLM API ngoài
"""

from __future__ import annotations

import re
import time
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd

VI_NORMALIZATION_MAP: Dict[str, str] = {
    "nữa đầu": "nửa đầu",
    "mắc ói": "buồn nôn",
    "buồn ói": "buồn nôn",
    "ói mửa": "nôn",
    "ói": "nôn",
    "tiểu gắt": "tiểu rắt",
    "đau bao tử": "đau dạ dày",
    "xây xẩm": "chóng mặt",
    "choáng váng": "chóng mặt",
    "nóng sốt": "sốt",
    "lạnh run": "ớn lạnh",
    "rét run": "ớn lạnh",
    "nhức mình": "đau cơ",
    "mình mẩy": "cơ thể",
    "kiểm nó bu": "kiến bu",
    "kiến nó bu": "kiến bu",
    "bị kiến": "kiến bu",
    "đi đái": "đi tiểu",
    "tiểu đêm": "đi tiểu nhiều",
    "nhìu": "nhiều",
    "khác nước": "khát nước",
    "sụt kí": "sụt cân",
    "sụt kg": "sụt cân",
    "giảm cân": "sụt cân",
}

VI_TO_EN_SYMPTOMS: Dict[str, str] = {
    "đau nửa đầu": "severe headache throbbing head pain",
    "nhức nửa đầu": "severe headache throbbing head pain",
    "sốt cao": "high fever spike temperature",
    "sốt nhẹ": "mild fever low grade fever",
    "sốt": "fever high temperature",
    "đau đầu": "severe headache head pain",
    "nhức đầu": "severe headache head pain",
    "đau hốc mắt": "severe pain behind the eyes retro orbital pain",
    "phát ban": "red skin rash spots",
    "nổi mẩn": "red skin rash itching",
    "nổi mề đay": "skin rash itching hives",
    "ngứa": "intense itching skin",
    "ho khan": "persistent dry cough",
    "ho có đờm": "phlegm productive cough",
    "ho": "cough coughing",
    "khó thở": "shortness of breath breathlessness difficulty breathing",
    "thở khò khè": "wheezing breathing",
    "tức ngực": "chest pain tightness",
    "đau ngực": "chest pain",
    "buồn nôn": "nausea feeling sick",
    "nôn": "vomiting throwing up",
    "tiêu chảy": "diarrhoea watery diarrhea",
    "táo bón": "constipation",
    "đau dạ dày": "stomach pain upper abdominal pain acidity",
    "đau bụng": "abdominal pain sharp stomach pain",
    "đau thượng vị": "burning chest pain indigestion",
    "đầy bụng": "indigestion bloating",
    "khó tiêu": "indigestion acidity",
    "chóng mặt": "dizziness loss of balance",
    "mệt mỏi": "extreme fatigue tiredness",
    "suy nhược": "weakness lethargy",
    "đau khớp": "joint pain stiffness",
    "sưng khớp": "joint swelling painful joints",
    "đau cơ": "muscle pain body ache",
    "đau lưng": "back pain lower back pain",
    "đau cổ": "neck pain stiff neck",
    "nhức mỏi": "body ache muscle pain",
    "sụt cân": "unexplained weight loss",
    "đi tiểu nhiều": "frequent urination polyuria excessive urination",
    "kiến bu": "sugar in urine sweet urine excessive thirst frequent urination fatigue",
    "nước tiểu có đường": "sugar in urine sweet urine excessive thirst frequent urination",
    "đi tiểu": "urination",
    "ăn rất nhiều": "excessive hunger increased appetite",
    "ăn nhiều": "excessive hunger increased appetite",
    "mau đói": "excessive hunger constant hunger",
    "nhanh đói": "excessive hunger constant hunger",
    "tiểu buốt": "painful urination burning micturition",
    "tiểu rắt": "frequent urination burning sensation",
    "tiểu ra máu": "blood in urine",
    "vàng da": "yellowish skin jaundice",
    "vàng mắt": "yellowing of eyes",
    "hắt hơi": "continuous sneezing",
    "sổ mũi": "runny nose nasal discharge",
    "nghẹt mũi": "nasal congestion blocked nose",
    "đau họng": "sore throat throat irritation",
    "khàn tiếng": "hoarse voice",
    "ớn lạnh": "severe chills shivering rigors",
    "đổ mồ hôi": "profuse sweating night sweats",
    "ợ nóng": "heartburn indigestion acid reflux",
    "trào ngược": "acid reflux regurgitation",
    "khát nước": "excessive thirst",
    "mờ mắt": "blurred vision visual disturbances",
    "đỏ mắt": "redness of eyes",
    "ngứa mắt": "itchiness of eye",
    "đau tai": "ear pain",
    "đau răng": "toothache",
    "chảy máu chân răng": "bleeding gums",
    "lo âu": "anxiety and nervousness",
    "căng thẳng": "nervousness",
    "trầm cảm": "depression",
    "mất ngủ": "insomnia",
    "tim đập nhanh": "fast heart rate palpitations",
    "tê tay chân": "tingling numbness",
    "phù chân": "swelling leg",
    "chuột rút": "muscle cramps",
}

QUICK_SYMPTOMS_VI: List[str] = [
    "sốt cao",
    "ớn lạnh",
    "đổ mồ hôi",
    "đau đầu",
    "đau nửa đầu",
    "đau hốc mắt",
    "buồn nôn",
    "nôn",
    "phát ban",
    "ngứa",
    "ho khan",
    "ho có đờm",
    "khó thở",
    "tức ngực",
    "đau họng",
    "hắt hơi",
    "sổ mũi",
    "đau bụng",
    "tiêu chảy",
    "ợ nóng",
    "đau khớp",
    "đau cơ",
    "mệt mỏi",
    "chóng mặt",
    "tiểu buốt",
    "vàng da",
]

DISEASE_VI_MAP: Dict[str, str] = {
    "dengue": "Sốt xuất huyết",
    "malaria": "Sốt rét",
    "typhoid": "Thương hàn",
    "common cold": "Cảm lạnh thông thường",
    "pneumonia": "Viêm phổi",
    "bronchial asthma": "Hen phế quản",
    "asthma": "Hen suyễn",
    "migraine": "Đau nửa đầu",
    "hypertension": "Tăng huyết áp",
    "diabetes": "Tiểu đường",
    "gerd": "Trào ngược dạ dày thực quản",
    "gastroesophageal reflux disease": "Trào ngược dạ dày thực quản",
    "peptic ulcer disease": "Viêm loét dạ dày tá tràng",
    "esophagitis": "Viêm thực quản",
    "urinary tract infection": "Nhiễm trùng đường tiết niệu",
    "cystitis": "Viêm bàng quang",
    "pyelonephritis": "Viêm bể thận",
    "arthritis": "Viêm khớp",
    "arthritis of the hip": "Viêm khớp háng",
    "gout": "Bệnh Gút",
    "bursitis": "Viêm bao hoạt dịch",
    "psoriasis": "Vẩy nến",
    "eczema": "Viêm da cơ địa (Chàm)",
    "fungal infection": "Nhiễm nấm da",
    "fungal infection of the hair": "Nấm tóc / da đầu",
    "impetigo": "Chốc lở (nhiễm trùng da)",
    "allergy": "Dị ứng",
    "drug reaction": "Phản ứng / Dị ứng thuốc",
    "chicken pox": "Thủy đậu",
    "jaundice": "Vàng da (rối loạn gan mật)",
    "liver disease": "Bệnh lý gan",
    "tuberculosis": "Lao phổi",
    "acne": "Mụn trứng cá",
    "varicose veins": "Giãn tĩnh mạch",
    "dimorphic hemorrhoids": "Bệnh trĩ hỗn hợp",
    "cervical spondylosis": "Thoái hóa đốt sống cổ",
    "spondylosis": "Thoái hóa cột sống",
    "spinal stenosis": "Hẹp ống sống",
    "gastroenteritis": "Viêm dạ dày ruột",
    "infectious gastroenteritis": "Viêm dạ dày ruột nhiễm trùng",
    "noninfectious gastroenteritis": "Viêm dạ dày ruột không nhiễm trùng",
    "acute bronchitis": "Viêm phế quản cấp",
    "acute bronchiolitis": "Viêm tiểu phế quản cấp",
    "acute sinusitis": "Viêm xoang cấp",
    "strep throat": "Viêm họng liên cầu khuẩn",
    "conjunctivitis": "Viêm kết mạc (Đau mắt đỏ)",
    "conjunctivitis due to allergy": "Viêm kết mạc dị ứng",
    "stye": "Chắp / Lẹo mắt",
    "anxiety": "Rối loạn lo âu",
    "panic disorder": "Rối loạn hoảng sợ",
    "hypoglycemia": "Hạ đường huyết",
    "cholecystitis": "Viêm túi mật",
    "acute pancreatitis": "Viêm tụy cấp",
    "diverticulitis": "Viêm túi thừa",
    "gastrointestinal hemorrhage": "Xuất huyết tiêu hóa",
    "dental caries": "Sâu răng",
    "gum disease": "Viêm nướu / Nha chu",
    "carpal tunnel syndrome": "Hội chứng ống cổ tay",
    "sprain or strain": "Bong gân / Căng cơ",
    "obstructive sleep apnea (osa)": "Ngưng thở khi ngủ",
    "benign prostatic hyperplasia (bph)": "Phì đại tuyến tiền liệt lành tính",
    "vaginitis": "Viêm âm đạo",
    "vaginal cyst": "Nang âm đạo",
    "vulvodynia": "Đau âm hộ mạn tính",
    "concussion": "Chấn động não",
    "actinic keratosis": "Dày sừng ánh sáng (da liễu)",
    "complex regional pain syndrome": "Hội chứng đau vùng phức tạp",
    "injury to the arm": "Chấn thương vùng tay",
    "injury to the leg": "Chấn thương vùng chân",
    "injury to the trunk": "Chấn thương vùng thân mình",
    "marijuana abuse": "Lạm dụng cần sa",
    "nose disorder": "Rối loạn vùng mũi",
    "peripheral nerve disorder": "Rối loạn thần kinh ngoại biên",
    "problem during pregnancy": "Vấn đề trong thai kỳ",
    "spontaneous abortion": "Sảy thai tự nhiên",
}

DISEASE_DESC_VI: Dict[str, str] = {
    "malaria": "Bệnh truyền nhiễm do ký sinh trùng lây qua muỗi, thường gây sốt cao, ớn lạnh, đau đầu và buồn nôn. Nên khám chuyên khoa Truyền nhiễm / Nội tổng quát.",
    "dengue": "Bệnh truyền nhiễm cấp tính do virus Dengue qua muỗi vằn, thường có sốt cao đột ngột, đau đầu, đau hốc mắt và phát ban. Nên theo dõi sát và khám Nội / Truyền nhiễm.",
    "migraine": "Chứng đau nửa đầu nguyên phát, thường đau theo nhịp mạch kèm buồn nôn hoặc nhạy cảm ánh sáng/âm thanh. Nên khám chuyên khoa Thần kinh.",
    "typhoid": "Bệnh nhiễm khuẩn đường tiêu hóa gây sốt kéo dài, đau bụng, mệt mỏi và chán ăn. Nên khám chuyên khoa Truyền nhiễm / Tiêu hóa.",
    "chicken pox": "Bệnh truyền nhiễm do virus Varicella-Zoster, đặc trưng bởi sốt nhẹ và nổi mụn nước toàn thân. Cần cách ly và khám Da liễu / Nội tổng quát.",
    "common cold": "Nhiễm virus đường hô hấp trên mức độ nhẹ với hắt hơi, sổ mũi, đau họng. Nghỉ ngơi, uống đủ nước và theo dõi thêm.",
    "pneumonia": "Tình trạng viêm nhiễm nhu mô phổi gây ho, sốt, khó thở hoặc đau ngực. Cần khám chuyên khoa Hô hấp sớm để chụp X-quang và điều trị.",
    "bronchial asthma": "Bệnh viêm mạn tính đường thở gây khò khè, khó thở và nặng ngực theo cơn. Nên khám chuyên khoa Hô hấp.",
    "asthma": "Bệnh đường hô hấp gây co thắt phế quản, thở khò khè và khó thở. Nên khám chuyên khoa Hô hấp.",
    "hypertension": "Tình trạng huyết áp tăng cao kéo dài, có thể gây đau đầu, chóng mặt. Cần đo huyết áp định kỳ và khám Tim mạch.",
    "diabetes": "Rối loạn chuyển hóa đường huyết mạn tính gây khát nước nhiều, tiểu nhiều, mệt mỏi. Nên xét nghiệm đường huyết tại chuyên khoa Nội tiết.",
    "gastroesophageal reflux disease": "Trào ngược dịch vị dạ dày lên thực quản gây ợ nóng, đau rát thượng vị, buồn nôn. Nên khám chuyên khoa Tiêu hóa.",
    "gerd": "Trào ngược dịch vị dạ dày lên thực quản gây ợ nóng, khó tiêu. Nên khám chuyên khoa Tiêu hóa.",
    "peptic ulcer disease": "Tổn thương loét niêm mạc dạ dày hoặc tá tràng gây đau vùng thượng vị, ợ hơi, buồn nôn. Nên khám chuyên khoa Tiêu hóa.",
    "urinary tract infection": "Nhiễm khuẩn đường tiết niệu gây tiểu buốt, tiểu rắt, đau vùng bụng dưới. Cần uống đủ nước và khám Tiết niệu.",
    "allergy": "Phản ứng quá mẫn của hệ miễn dịch gây ngứa, nổi mẩn, hắt hơi hoặc chảy nước mũi. Nên tránh dị nguyên và khám Dị ứng / Da liễu.",
    "drug reaction": "Phản ứng bất lợi với thuốc (nổi ban, ngứa, khó chịu). Cần ngưng thuốc nghi ngờ và hỏi ý kiến bác sĩ ngay.",
    "arthritis": "Tình trạng viêm tại một hoặc nhiều khớp gây đau, sưng và cứng khớp. Nên khám chuyên khoa Cơ xương khớp.",
    "cervical spondylosis": "Thoái hóa đốt sống cổ gây đau mỏi cổ vai gáy, tê lan tay. Nên khám Cơ xương khớp / Thần kinh.",
    "psoriasis": "Bệnh da liễu tự miễn mạn tính gây mảng da đỏ bong vẩy. Nên khám chuyên khoa Da liễu.",
    "fungal infection": "Nhiễm vi nấm ngoài da gây ngứa, mẩn đỏ hoặc bong tróc. Nên khám chuyên khoa Da liễu.",
    "impetigo": "Nhiễm trùng da nông do vi khuẩn gây mụn nước/vẩy tiết màu vàng. Cần giữ vệ sinh và khám Da liễu.",
    "jaundice": "Dấu hiệu vàng da/mắt liên quan đến tăng bilirubin máu, thường gặp trong bệnh lý gan mật. Cần khám chuyên khoa Gan mật sớm.",
}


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


# Danh sách từ khóa triệu chứng tiếng Anh cơ bản để gating câu không có triệu chứng (VD: "hello")
EN_SYMPTOM_ANCHORS = (
    "fever", "headache", "cough", "coughing", "pain", "ache", "rash", "itching", "itch",
    "nausea", "vomiting", "diarrhoea", "diarrhea", "chills", "sweating", "fatigue", "weakness",
    "dizziness", "breathlessness", "shortness of breath", "wheezing", "sneezing", "congestion",
    "urination", "jaundice", "swelling", "constipation", "heartburn", "acidity", "blurred vision",
    "insomnia", "palpitations", "cramps", "numbness", "tingling", "bleeding", "thirst", "loss",
)


def strip_negated_clauses(text: str) -> str:
    """
    Loại bỏ cụm triệu chứng bị phủ định theo cấu trúc câu:
    - Bảo toàn ngoại lệ 'không chỉ / không những / not only'.
    - Tách mệnh đề tại dấu câu (. ; ! ?), liên từ đối lập (but/however/yet/nhưng/mà/song/tuy nhiên)
      và mệnh đề khẳng định mới có chủ ngữ/động từ (và tôi bị / and I have...).
    - Trong mệnh đề phủ định, toàn bộ danh sách liệt kê (phẩy, hay, và, or, and) đều bị loại.
    """
    cleaned = text.lower().strip()
    # 1. Xử lý ngoại lệ khẳng định "không chỉ ... mà còn" / "not only ... but also"
    cleaned = re.sub(r"(?<!\w)(?:không chỉ|không những)\b", " ", cleaned)
    cleaned = re.sub(r"\bmà còn\b", " , ", cleaned)
    cleaned = re.sub(r"\bnot only\b", " ", cleaned)
    cleaned = re.sub(r"\bbut also\b", " , ", cleaned)

    # 2. Tách mệnh đề tại dấu kết thúc câu, liên từ đối lập, hoặc ranh giới mệnh đề khẳng định mới
    clauses = re.split(
        r"[.;!?]+|\b(?:but|however|yet|nhưng|mà|song|tuy nhiên)\b"
        r"|(?:\bvà|\band)\s+(?=(?:tôi|em|anh|chị|mình|bệnh nhân|i)\s+(?:bị|có|thấy|đang|gặp|have|has|had|am|feel)\b)",
        cleaned,
    )

    neg_pattern = re.compile(
        r"(?<!\w)(?:không còn|không bị|không|ko|k|chưa|đã hết|hết|ngừng|chẳng|no|not|without|never|denies|resolved)(?!\w)"
    )
    kept: List[str] = []
    for clause in clauses:
        m = neg_pattern.search(clause)
        if m:
            prefix = clause[: m.start()].strip(" ,")
            if prefix:
                kept.append(prefix)
        else:
            c = clause.strip(" ,")
            if c:
                kept.append(c)
    return re.sub(r"\s+", " ", " ".join(kept)).strip()


def map_vietnamese_to_english(text: str) -> Tuple[str, List[str]]:
    """Ánh xạ cụm từ triệu chứng tiếng Việt sang tiếng Anh theo ranh giới từ (word boundary)."""
    positive_only = strip_negated_clauses(text)
    normalized = normalize_vietnamese_text(positive_only)
    matched_pairs: List[str] = []
    extracted_en: List[str] = []

    for vi_term, en_term in sorted(VI_TO_EN_SYMPTOMS.items(), key=lambda x: -len(x[0])):
        pattern = rf"(?<!\w){re.escape(vi_term)}(?!\w)"
        if re.search(pattern, normalized):
            matched_pairs.append(f"{vi_term} → {en_term}")
            extracted_en.append(en_term)
            normalized = re.sub(pattern, " ", normalized)

    if extracted_en:
        combined = f"{positive_only} " + " ".join(extracted_en)
        return combined.strip(), matched_pairs
    return positive_only, matched_pairs


def text_to_tabular_vector(text: str, feature_cols: List[str]) -> Tuple[np.ndarray, List[str]]:
    """Chuyển văn bản triệu chứng sang vector nhị phân 0/1 khớp với các cột của bộ Tabular."""
    mapped_text, _ = map_vietnamese_to_english(text)
    norm_text = re.sub(r"[^a-z0-9\s]", " ", mapped_text.lower())
    for inflected, base in (("coughing", "cough"), ("headaches", "headache"), ("fevers", "fever"), ("rashes", "rash")):
        norm_text = re.sub(rf"\b{inflected}\b", f"{inflected} {base}", norm_text)
    vec = np.zeros((1, len(feature_cols)), dtype=np.float32)
    matched_cols: List[str] = []

    for i, col in enumerate(feature_cols):
        col_clean = col.replace("_", " ").strip().lower()
        tokens = [t for t in col_clean.split() if len(t) > 2]
        if re.search(rf"\b{re.escape(col_clean)}\b", norm_text) or (
            tokens and all(re.search(rf"\b{re.escape(t)}\b", norm_text) for t in tokens)
        ):
            vec[0, i] = 1.0
            matched_cols.append(col)

    return vec, matched_cols


def has_english_symptom_anchor(text: str) -> bool:
    norm = re.sub(r"[^a-z0-9\s]", " ", text.lower())
    return any(re.search(rf"\b{re.escape(anchor)}\b", norm) for anchor in EN_SYMPTOM_ANCHORS)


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


def _rejected_result(reason: str, start_time: float, vi_matches: List[str] | None = None) -> Dict[str, Any]:
    return {
        "status": "rejected",
        "reason": reason,
        "predictions": [],
        "vi_matches": vi_matches or [],
        "matched_tabular_features": [],
        "no_feature_matched": True,
        "empty_input": reason == "empty_input",
        "degraded_to_single_model": False,
        "active_models": [],
        "inference_ms": round((time.perf_counter() - start_time) * 1000.0, 2),
    }


def predict_top_k(bundle: Dict[str, Any], user_input: str, top_k: int = 3) -> Dict[str, Any]:
    """Dự đoán Top-k bệnh từ bundle model đã train sẵn với hợp đồng từ chối thống nhất."""
    t0 = time.perf_counter()
    if not user_input or not str(user_input).strip():
        return _rejected_result("empty_input", t0)

    positive_only = strip_negated_clauses(user_input)
    if not positive_only:
        return _rejected_result("all_negated", t0)

    ds_type = bundle["dataset_type"]
    model = bundle["model"]
    le = bundle["label_encoder"]

    mapped_text, vi_matches = map_vietnamese_to_english(user_input)
    matched_features: List[str] = []

    if ds_type == "text":
        # Gating chung: phải có ít nhất 1 triệu chứng tiếng Việt hoặc từ khóa triệu chứng tiếng Anh
        if not vi_matches and not has_english_symptom_anchor(positive_only):
            return _rejected_result("no_symptom_detected", t0, vi_matches)

        X = [mapped_text] if bundle.get("uses_raw_text_pipeline") else bundle["vectorizer"].transform([mapped_text])
        if bundle.get("uses_raw_text_pipeline"):
            tfidf = model.named_steps["tfidf"] if hasattr(model, "named_steps") else model.calibrated_classifiers_[0].estimator.named_steps["tfidf"]
            if tfidf.transform(X).nnz == 0:
                return _rejected_result("no_symptom_detected", t0, vi_matches)
        elif X.nnz == 0:
            return _rejected_result("no_symptom_detected", t0, vi_matches)
    else:
        X, matched_features = text_to_tabular_vector(user_input, bundle["feature_cols"])
        if len(matched_features) == 0:
            return _rejected_result("no_symptom_detected", t0, vi_matches)

    if hasattr(model, "predict_proba"):
        probs = model.predict_proba(X)[0]
        top_idx = np.argsort(probs)[::-1][:top_k]
        predictions = [
            {
                "disease": str(le.inverse_transform([idx])[0]),
                "confidence": round(float(probs[idx]) * 100.0, 2),
            }
            for idx in top_idx
        ]
    else:
        pred_idx = int(model.predict(X)[0])
        predictions = [
            {"disease": str(le.inverse_transform([pred_idx])[0]), "confidence": None}
        ]

    return {
        "status": "ok",
        "reason": "ok",
        "predictions": predictions,
        "vi_matches": vi_matches,
        "matched_tabular_features": matched_features,
        "no_feature_matched": False,
        "empty_input": False,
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

    # Dùng chung gating của predict_top_k trên mô hình đầu tiên
    gate_res = predict_top_k(active[0][0], user_input, top_k=top_k)
    if gate_res["status"] == "rejected":
        gate_res["active_models"] = [b.get("model_key", "unknown") for b, _ in active]
        return gate_res

    mapped_text, vi_matches = map_vietnamese_to_english(user_input)
    ds_type = ref["dataset_type"]
    le = ref["label_encoder"]
    matched_features: List[str] = []

    if ds_type == "text":
        X_raw = [mapped_text]
    else:
        X_tab, matched_features = text_to_tabular_vector(user_input, ref["feature_cols"])

    total_probs = np.zeros(len(le.classes_), dtype=np.float64)
    for b, w in active:
        m = b["model"]
        if not hasattr(m, "predict_proba"):
            raise ValueError(f"Mô hình {b.get('model_key')} không hỗ trợ predict_proba cho Ensemble.")
        X_in = (X_raw if b.get("uses_raw_text_pipeline") else b["vectorizer"].transform(X_raw)) if ds_type == "text" else X_tab
        total_probs += m.predict_proba(X_in)[0] * w

    top_idx = np.argsort(total_probs)[::-1][:top_k]
    predictions = [
        {
            "disease": str(le.inverse_transform([idx])[0]),
            "confidence": round(float(total_probs[idx]) * 100.0, 2),
        }
        for idx in top_idx
    ]
    return {
        "status": "ok",
        "reason": "ok",
        "predictions": predictions,
        "vi_matches": vi_matches,
        "matched_tabular_features": matched_features,
        "no_feature_matched": False,
        "empty_input": False,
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
    missing = [c for c in feat_cols if c not in df_input.columns]
    if missing:
        raise ValueError(f"Thiếu {len(missing)} cột triệu chứng (ví dụ: {missing[:3]}).")
    X = df_input[feat_cols].to_numpy(dtype=np.float32)
    if np.isnan(X).any() or not np.isin(X, [0.0, 1.0]).all():
        raise ValueError("Dữ liệu bảng triệu chứng chỉ chấp nhận giá trị nhị phân 0 hoặc 1.")

    statuses, reasons, pred_diseases, confs = [], [], [], []
    row_sums = X.sum(axis=1)
    if hasattr(model, "predict_proba"):
        probs = model.predict_proba(X)
        pred_idx = probs.argmax(axis=1)
        max_probs = np.round(probs.max(axis=1) * 100.0, 2)
    else:
        pred_idx = model.predict(X)
        max_probs = [None] * len(X)

    pred_labels = le.inverse_transform(pred_idx)
    for i in range(len(X)):
        if row_sums[i] == 0:
            statuses.append("rejected")
            reasons.append("no_symptom_detected")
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
    return out


def format_chatbot_reply(result: Dict[str, Any], dataset_key: str, model_key: str) -> str:
    """Sinh câu trả lời chuẩn y tế 100% tiếng Việt (Offline Template)."""
    if result.get("no_feature_matched"):
        return (
            f"### Chưa đủ thông tin triệu chứng (`{dataset_key}` | `{model_key}`)\n"
            "- Hệ thống chưa trích xuất được từ khóa triệu chứng phù hợp với dữ liệu của bộ này.\n"
            "- **Gợi ý:** Hãy mô tả rõ hơn bằng tiếng Việt (VD: *sốt cao, đau đầu, buồn nôn, phát ban, ho, khó thở...*), "
            "hoặc chuyển sang bộ **`symptom2disease`** để phân tích mô tả tự nhiên tốt hơn."
        )

    preds = result["predictions"]
    top1 = preds[0]
    disease_display = get_disease_display_name(top1["disease"])
    conf_str = f"`{top1['confidence']}%`" if top1["confidence"] is not None else "`Không hỗ trợ điểm xác suất`"

    lines = [
        f"### Kết quả phân tích (`{dataset_key}` | `{model_key}`)",
        f"- **Dự đoán khả năng cao nhất (trong phạm vi bộ dữ liệu):** **{disease_display}** ({conf_str})",
        f"- **Thông tin bệnh lý:** {get_disease_description(top1['disease'])}",
    ]
    if len(preds) > 1:
        others = ", ".join(
            f"{get_disease_display_name(p['disease'])} ({p['confidence']}%)"
            if p["confidence"] is not None
            else get_disease_display_name(p["disease"])
            for p in preds[1:]
        )
        lines.append(f"- **Các khả năng liên quan khác:** {others}")

    if result["vi_matches"]:
        lines.append(f"- **Triệu chứng đã nhận diện:** {', '.join(result['vi_matches'])}")
    if result["matched_tabular_features"]:
        lines.append(f"- **Đặc trưng triệu chứng khớp:** `{', '.join(result['matched_tabular_features'])}`")

    lines.append(f"- **Thời gian suy luận:** `{result['inference_ms']} ms`")
    symptom_count = len(result.get("vi_matches", [])) + len(result.get("matched_tabular_features", []))
    if (top1["confidence"] is not None and float(top1["confidence"]) < 40.0) or symptom_count <= 1:
        lines.append(
            "- **Gợi ý bổ sung:** Thông tin triệu chứng còn ít hoặc giao thoa nhiều bệnh (có thể thuộc bệnh khác ngoài phạm vi bộ dữ liệu). "
            "Bạn nên mô tả thêm triệu chứng đi kèm để đối chiếu chính xác hơn."
        )
    lines.append(
        "\n> **Lưu ý y tế:** Kết quả trên chỉ mang tính chất tham khảo dựa trên mô hình Học máy, "
        "**không thay thế** chẩn đoán của bác sĩ chuyên khoa. Nếu triệu chứng kéo dài hoặc nghiêm trọng, "
        "bạn nên đến cơ sở y tế để được thăm khám trực tiếp."
    )
    return "\n".join(lines)
