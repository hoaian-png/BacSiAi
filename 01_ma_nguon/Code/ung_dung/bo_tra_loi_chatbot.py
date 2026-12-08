"""
Bộ xử lý Chatbot 100% Offline:
- Ánh xạ triệu chứng Việt -> Anh (từ điển mở rộng gồm từ địa phương & lỗi gõ phổ biến)
- Dự đoán Top-k bệnh từ mô hình ML đã train sẵn
- Hiển thị 100% tiếng Việt kèm mô tả ngắn bệnh lý (Template) không gọi LLM API ngoài
"""

from __future__ import annotations

import hashlib
import json
import re
import time
import unicodedata
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd

from ung_dung.cau_hinh import MODEL_DIR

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
    "van sot": "vẫn sốt",
    "con sot": "còn sốt",
    "bi sot": "bị sốt",
    "van ho": "vẫn ho",
    "con ho": "còn ho",
    "bi ho": "bị ho",
    "van non": "vẫn nôn",
    "bi non": "bị nôn",
    "bi ngua": "bị ngứa",
    "lạnh run": "ớn lạnh",
    "rét run": "ớn lạnh",
    "nhức mình": "đau cơ",
    "mình mẩy": "cơ thể",
    "kiểm nó bu": "kiến bu",
    "kiến nó bu": "kiến bu",
    "nước tiểu bị kiến": "kiến bu",
    "đi đái": "đi tiểu",
    "tiểu đêm": "đi tiểu nhiều",
    "nhìu": "nhiều",
    "khác nước": "khát nước",
    "sụt kí": "sụt cân",
    "sụt kg": "sụt cân",
    "giảm cân": "sụt cân",
    "đi tướt": "tiêu chảy",
    "tháo dạ": "tiêu chảy",
    "đi ngoài toàn nước": "tiêu chảy",
    "vọp bẻ": "chuột rút",
}

VI_TO_EN_SYMPTOMS: Dict[str, str] = {
    "đau nửa đầu": "throbbing headache",
    "nhức nửa đầu": "throbbing headache",
    "đầu đau như búa bổ": "severe throbbing headache",
    "đau đầu dữ dội": "severe headache",
    "giật theo nhịp": "throbbing headache",
    "sốt cao": "high fever",
    "sốt nhẹ": "mild fever",
    "sốt": "fever",
    "đau đầu": "headache",
    "nhức đầu": "headache",
    "đau hốc mắt": "pain behind the eyes",
    "phát ban": "skin rash",
    "nổi mẩn": "skin rash",
    "nổi mề đay": "skin rash itching",
    "nước ăn chân": "foot skin peeling itching",
    "bong tróc": "skin peeling scaliness",
    "ngứa": "itching of skin",
    "ho sù sụ": "cough coughing",
    "ho khan": "dry cough",
    "ho có đờm": "coughing up sputum phlegm",
    "khạc đờm": "coughing up sputum phlegm",
    "đờm đặc": "coughing up sputum phlegm",
    "ho": "cough coughing",
    "khó thở": "shortness of breath breathlessness",
    "thở khò khè": "wheezing",
    "tức ngực": "chest pain tightness",
    "đau thắt ngực": "chest pain",
    "đau ngực": "chest pain",
    "buồn nôn": "nausea",
    "nôn": "vomiting",
    "tiêu chảy": "diarrhea diarrhoea",
    "táo bón": "constipation",
    "đau bụng dưới": "lower abdominal pain pelvic pain",
    "đau dạ dày": "stomach pain upper abdominal pain",
    "đau quặn bụng": "sharp abdominal pain cramps and spasms",
    "đau rát thượng vị": "upper abdominal pain burning",
    "đau bụng": "abdominal pain",
    "đau thượng vị": "upper abdominal pain burning",
    "bụng sôi": "passage of gases bloating",
    "sôi bụng": "passage of gases bloating",
    "đánh rắm": "passage of gases flatulence",
    "xì hơi": "passage of gases flatulence",
    "đầy bụng": "indigestion bloating",
    "khó tiêu": "indigestion",
    "chóng mặt": "dizziness",
    "mệt mỏi": "fatigue",
    "suy nhược": "weakness",
    "đau khớp": "joint pain",
    "sưng khớp": "joint swelling",
    "đau cơ": "muscle pain",
    "đau lưng": "back pain lower back pain",
    "đau cổ": "neck pain",
    "đau bắp chân": "leg pain",
    "bắp chân bị đau": "leg pain",
    "nhức bắp chân": "leg pain",
    "bắp chân bị vọp bẻ": "leg cramps or spasms cramps and spasms",
    "bắp chân bị chuột rút": "leg cramps or spasms cramps and spasms",
    "vọp bẻ bắp chân": "leg cramps or spasms cramps and spasms",
    "chuột rút bắp chân": "leg cramps or spasms cramps and spasms",
    "méo miệng": "focal weakness facial drooping",
    "yếu liệt nửa người": "weakness focal weakness",
    "yếu nửa người": "weakness focal weakness",
    "nhức mỏi": "body ache muscle pain",
    "sụt cân": "weight loss",
    "đi tiểu nhiều": "frequent urination",
    "kiến bu": "sugar in urine sweet urine",
    "nước tiểu có đường": "sugar in urine sweet urine",
    "kiến bò": "paresthesia tingling",
    "châm chích": "paresthesia tingling",
    "tê bì": "paresthesia numbness",
    "đi tiểu": "urination",
    "ăn rất nhiều": "excessive hunger",
    "ăn nhiều": "excessive hunger",
    "mau đói": "excessive hunger",
    "nhanh đói": "excessive hunger",
    "tiểu buốt": "painful urination burning sensation when urinating",
    "tiểu rắt": "frequent urination burning sensation when urinating",
    "tiểu ra máu": "blood in urine",
    "vàng da": "yellowish skin jaundice",
    "vàng mắt": "yellowing of eyes",
    "hắt hơi": "continuous sneezing",
    "sổ mũi": "runny nose nasal discharge",
    "nghẹt mũi": "nasal congestion",
    "cổ họng rát": "sore throat throat irritation",
    "rát họng": "sore throat throat irritation",
    "nuốt đau": "sore throat throat irritation",
    "đau họng": "sore throat throat irritation",
    "khàn tiếng": "hoarse voice",
    "ớn lạnh": "chills shivering",
    "đổ mồ hôi": "sweating",
    "ợ nước chua": "acid reflux sour taste",
    "ợ chua": "heartburn acid reflux sour taste",
    "nóng ran vùng ức": "heartburn burning chest pain",
    "ợ nóng": "heartburn acid reflux",
    "trào ngược": "acid reflux regurgitation",
    "khát nước": "excessive thirst",
    "mờ mắt": "blurred vision",
    "đỏ mắt": "redness of eyes",
    "ngứa mắt": "itchiness of eye",
    "đau tai": "ear pain",
    "đau răng": "toothache",
    "chảy máu chân răng": "bleeding gums",
    "lo âu": "anxiety and nervousness",
    "căng thẳng": "nervousness",
    "trầm cảm": "depression",
    "mất ngủ": "insomnia",
    "tim đập nhanh": "palpitations",
    "tê tay chân": "paresthesia tingling numbness",
    "phù chân": "leg swelling",
    "chuột rút": "cramps and spasms",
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
    "paresthesia", "flatulence", "bloating", "sputum", "phlegm", "peeling", "regurgitation",
)

FOLK_CONCEPTS = ("nóng trong", "gan yếu", "trúng gió", "phong hàn", "âm hư", "hư nhiệt")
TREATMENT_PATTERNS = (
    "uống thuốc gì", "thuốc gì", "liều bao nhiêu", "liều lượng", "kê đơn", "mua thuốc",
    "chữa như thế nào", "điều trị thế nào", "what medicine", "dosage", "prescription",
)
RED_FLAG_PATTERNS = (
    "đau ngực dữ dội", "đau thắt ngực", "ngất xỉu", "bất tỉnh", "nôn ra máu", "khó thở dữ dội",
    "yếu liệt nửa người", "méo miệng", "liệt mặt", "co giật", "tiểu ra máu", "sốt cao liên tục kèm co giật",
    "vã mồ hôi lạnh",
)

_SCOPE_META_CACHE: Dict[str, set[str]] = {}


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


def _extract_symptom_ids_from_raw(raw_text: str) -> List[str]:
    """Trích xuất symptom ID từ đoạn văn bản đã được tách riêng (không gọi lại strip_negated_clauses)."""
    if not raw_text.strip():
        return []
    normalized = normalize_vietnamese_text(raw_text)
    ids: List[str] = []
    for vi_term, en_term in sorted(VI_TO_EN_SYMPTOMS.items(), key=lambda x: -len(x[0])):
        pattern = rf"(?<!\w){re.escape(vi_term)}(?!\w)"
        if re.search(pattern, normalized):
            ids.append(en_term)
            normalized = re.sub(pattern, " ", normalized)
    if normalized.strip():
        unaccented_norm = _strip_vi_accents(normalized)
        for vi_term, en_term in sorted(VI_TO_EN_SYMPTOMS.items(), key=lambda x: -len(x[0])):
            if len(vi_term.split()) < 2:
                continue
            vi_no_acc = _strip_vi_accents(vi_term)
            pattern_no_acc = rf"(?<!\w){re.escape(vi_no_acc)}(?!\w)"
            if re.search(pattern_no_acc, unaccented_norm):
                ids.append(en_term)
                unaccented_norm = re.sub(pattern_no_acc, " ", unaccented_norm)
    norm_en = re.sub(r"[^a-z0-9\s]", " ", raw_text.lower())
    for anchor in EN_SYMPTOM_ANCHORS:
        if re.search(rf"\b{re.escape(anchor)}\b", norm_en) and anchor not in " ".join(ids):
            ids.append(anchor)
    return ids


def parse_symptom_clauses(text: str) -> Dict[str, Any]:
    """
    Phân tách câu đầu vào thành:
    - current_text: triệu chứng hiện tại đang khẳng định
    - past_resolved_text / past_resolved_symptoms: triệu chứng tiền sử hoặc đã hết
    - negated_text: mệnh đề phủ định
    - is_general_info_query: câu hỏi kiến thức chung, không mô tả người dùng đang mắc
    Hỗ trợ đồng nhất tiếng Việt có dấu, thiếu dấu và trộn hai kiểu.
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

    # 1. Bảo toàn ngoại lệ khẳng định "không chỉ ... mà còn" (có dấu & thiếu dấu) / "not only ... but also"
    cleaned = lowered
    cleaned = re.sub(r"(?<!\w)(?:không chỉ|không những|khong chi|khong nhung)\b", " ", cleaned)
    cleaned = re.sub(r"(?<!\w)(?:mà còn|ma con)\b", " , ", cleaned)
    cleaned = re.sub(r"\bnot only\b", " ", cleaned)
    cleaned = re.sub(r"\bbut also\b", " , ", cleaned)

    # 2. Tách mệnh đề tại dấu câu, liên từ đối lập, chuyển tiếp thời gian/chủ thể/đuôi hỏi (có dấu & thiếu dấu)
    clauses = re.split(
        r"[.;!?]+|\b(?:but|however|yet|nhưng|nhung|mà|ma|song|tuy nhiên|tuy nhien)\b"
        r"|,\s*(?=(?:chỉ|chi|chỉ còn|chi con|vẫn còn|van con|còn|con|vẫn|van|nay|hôm nay|hom nay|hiện tại|hien tai|có nguy hiểm|co nguy hiem|chỉ muốn hỏi|chi muon hoi)\b)"
        r"|(?<=\bchỉ)\s+(?=[a-zà-ỹ])|(?<=\bchi)\s+(?=[a-z])"
        r"|(?<!\w)(?:chỉ còn|chi con|nhưng còn|nhung con|nhưng vẫn|nhung van)(?!\w)"
        r"|(?<!\w)(?:và|va|and)\s+(?=(?:tôi|toi|em|anh|chị|chi|mình|minh|bệnh nhân|benh nhan|người nhà|nguoi nha|i)\s+(?:bị|bi|có|co|thấy|thay|đang|dang|gặp|gap|have|has|had|am|feel)\b)",
        cleaned,
    )

    neg_cue = re.compile(
        r"(?<!\w)(?:khong con|khong bi|khong|ko|chu chua|chua\s+(?:bi|co|thay|tung|oi|non|sot|ho|dau|chong\s+mat|tieu|tieu\s+chay)|chang|ngung|no|not|without|never|denies)(?!\w)"
    )
    ongoing_cue = re.compile(
        r"(?<!\w)(?:van con|van|lien tuc|chua het|chua khoi|den gio|den nay|tro lai|tai phat)(?!\w)"
    )
    resolved_cue = re.compile(
        r"(?<!\w)(?:da het|het ca|het roi|resolved|may hom truoc|hom qua|toi qua|truoc day|truoc co|truoc kia"
        r"|het(?!\s+(?:suc|co|muc|cho\s+noi)))(?!\w)"
    )
    question_clause_cue = re.compile(
        r"(?:^muon hoi\b|co nguy hiem khong|la gi\b|la (?:dau hieu|trieu chung|benh) (?:cua benh )?gi"
        r"|co nhung nguyen nhan nao|nguyen nhan nao|khi nao can (?:di )?cap cuu)"
    )

    # Giữ nguyên danh sách phủ định; tách tại dấu phẩy khi đổi từ đã hết sang đang còn,
    # sau cấu trúc đối lập cục bộ ("chứ chưa ..."), hoặc khi vế sau mở ngữ cảnh/triệu chứng mới ("đứng dậy thì ...").
    new_context_cue = re.compile(r"^\s*(?:dung day|khi dung|nam xuong|sau an|luc |sang |chieu |toi )")
    scoped_clauses: List[str] = []
    for clause in clauses:
        parts = clause.split(",")
        pending = parts[0]
        for part in parts[1:]:
            pending_fold = _strip_vi_accents(pending)
            part_fold = _strip_vi_accents(part)
            split_for_timeline = (
                resolved_cue.search(pending_fold)
                and not neg_cue.search(pending_fold)
                and not ongoing_cue.search(pending_fold)
                and ongoing_cue.search(part_fold)
                and _extract_symptom_ids_from_raw(part)
            )
            split_after_local_contrast = bool(
                re.search(r"\bchu\s+chua\b", pending_fold) and _extract_symptom_ids_from_raw(part)
            )
            split_for_new_context = bool(
                new_context_cue.search(part_fold) and _extract_symptom_ids_from_raw(part)
            )
            if split_for_timeline or split_after_local_contrast or split_for_new_context:
                scoped_clauses.append(pending)
                pending = part
            else:
                pending += "," + part
        scoped_clauses.append(pending)

    current_clauses: List[str] = []
    past_resolved_clauses: List[str] = []
    negated_clauses: List[str] = []
    question_clauses: List[str] = []

    for clause in scoped_clauses:
        c_raw = clause.strip(" ,")
        if not c_raw:
            continue
        c_fold = _strip_vi_accents(c_raw)

        # Đuôi hỏi không làm mất mô tả của người bệnh, kể cả khi không có dấu phẩy.
        question_match = question_clause_cue.search(c_fold)
        if question_match:
            prefix = c_raw[: question_match.start()].strip(" ,")
            question_clauses.append(c_raw[question_match.start() :])
            if not prefix or not active_subject_pattern.search(_strip_vi_accents(prefix)):
                continue
            c_raw = prefix
            c_fold = _strip_vi_accents(c_raw)

        m_neg = neg_cue.search(c_fold)
        if m_neg:
            prefix = c_raw[: m_neg.start()].strip(" ,")
            if prefix:
                current_clauses.append(prefix)
            negated_clauses.append(c_raw[m_neg.start() :].strip(" ,"))
            continue

        # Nếu mệnh đề có dấu hiệu đang tiếp diễn ("vẫn", "từ ... đến giờ", "liên tục", "chưa hết", "trở lại") -> giữ ở hiện tại
        if ongoing_cue.search(c_fold):
            current_clauses.append(c_raw)
            continue

        m_res = resolved_cue.search(c_fold)
        if m_res:
            tail = c_raw[m_res.start() :].strip(" ,")
            prefix = c_raw[: m_res.start()].strip(" ,")
            # Nếu tín hiệu "hết/đã hết/hết rồi" nằm sau triệu chứng ("Chóng mặt hết rồi."), toàn bộ mệnh đề thuộc past_resolved.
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

    # Chỉ coi là câu hỏi thông tin chung khi không có triệu chứng khẳng định hiện tại của người bệnh
    is_general_info = bool(
        (general_info_pattern.search(folded_full) or question_clauses)
        and not current_text
        and not past_resolved_text
    )
    # Trường hợp câu dạng "Đau ngực có những nguyên nhân nào?" (chưa tách được ở trên nếu không có dấu phẩy và câu hỏi nằm cuối)
    if not is_general_info and general_info_pattern.search(folded_full) and not has_active_subject and not past_resolved_text:
        is_general_info = True
        current_text = ""

    past_ids = _extract_symptom_ids_from_raw(past_resolved_text)
    current_ids = set(_extract_symptom_ids_from_raw(current_text))
    past_resolved_symptoms = [s for s in past_ids if s not in current_ids]

    return {
        "raw_text": raw,
        "current_text": current_text,
        "past_resolved_text": past_resolved_text,
        "past_resolved_symptoms": past_resolved_symptoms,
        "negated_text": negated_text,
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
    """Trả về phần văn bản mô tả triệu chứng hiện tại đang khẳng định (loại phủ định và tiền sử đã hết)."""
    return parse_symptom_clauses(text)["current_text"]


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

    # Fallback cho cụm đa từ tiếng Việt thiếu dấu (không áp dụng cho từ đơn ngắn để tránh nhiễu)
    if normalized.strip():
        unaccented_norm = _strip_vi_accents(normalized)
        for vi_term, en_term in sorted(VI_TO_EN_SYMPTOMS.items(), key=lambda x: -len(x[0])):
            if len(vi_term.split()) < 2:
                continue
            vi_no_acc = _strip_vi_accents(vi_term)
            pattern_no_acc = rf"(?<!\w){re.escape(vi_no_acc)}(?!\w)"
            if re.search(pattern_no_acc, unaccented_norm):
                matched_pairs.append(f"{vi_term} → {en_term}")
                extracted_en.append(en_term)
                unaccented_norm = re.sub(pattern_no_acc, " ", unaccented_norm)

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


def _rejected_result(
    reason: str,
    start_time: float,
    vi_matches: List[str] | None = None,
    flags: Dict[str, bool] | None = None,
    unsupported_features: List[str] | None = None,
    past_resolved_symptoms: List[str] | None = None,
) -> Dict[str, Any]:
    fl = flags or {}
    return {
        "status": "rejected",
        "reason": reason,
        "predictions": [],
        "vi_matches": vi_matches or [],
        "matched_tabular_features": [],
        "unsupported_features": unsupported_features or [],
        "past_resolved_symptoms": past_resolved_symptoms or [],
        "no_feature_matched": True,
        "empty_input": reason == "empty_input",
        "is_treatment_request": fl.get("is_treatment_request", False),
        "red_flag_detected": fl.get("red_flag_detected", False),
        "has_folk_concept": fl.get("has_folk_concept", False),
        "is_general_info_query": fl.get("is_general_info_query", False),
        "degraded_to_single_model": False,
        "active_models": [],
        "inference_ms": round((time.perf_counter() - start_time) * 1000.0, 2),
    }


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


def predict_top_k(bundle: Dict[str, Any], user_input: str, top_k: int = 3) -> Dict[str, Any]:
    """Dự đoán Top-k bệnh từ bundle model đã train sẵn với hợp đồng từ chối và sàng lọc an toàn."""
    t0 = time.perf_counter()
    if not user_input or not str(user_input).strip():
        return _rejected_result("empty_input", t0)

    parsed = parse_symptom_clauses(user_input)
    flags = detect_query_flags(user_input, parsed=parsed)
    positive_only = parsed["current_text"]
    past_resolved = parsed["past_resolved_symptoms"]

    if flags["is_general_info_query"]:
        return _rejected_result(
            "general_info_query",
            t0,
            flags=flags,
            past_resolved_symptoms=past_resolved,
        )

    if not positive_only:
        reason = "past_resolved_only" if past_resolved else "all_negated"
        return _rejected_result(reason, t0, flags=flags, past_resolved_symptoms=past_resolved)

    ds_type = bundle["dataset_type"]
    model = bundle["model"]
    le = bundle["label_encoder"]

    mapped_text, vi_matches = map_vietnamese_to_english(user_input)
    matched_features: List[str] = []
    unsupported_features: List[str] = []

    if flags["has_folk_concept"] and not vi_matches and not has_english_symptom_anchor(positive_only):
        return _rejected_result(
            "folk_concept_needs_symptoms",
            t0,
            vi_matches,
            flags=flags,
            past_resolved_symptoms=past_resolved,
        )

    if ds_type == "text":
        if not vi_matches and not has_english_symptom_anchor(positive_only):
            return _rejected_result("no_symptom_detected", t0, vi_matches, flags=flags, past_resolved_symptoms=past_resolved)

        X = [mapped_text] if bundle.get("uses_raw_text_pipeline") else bundle["vectorizer"].transform([mapped_text])
        if bundle.get("uses_raw_text_pipeline"):
            tfidf = model.named_steps["tfidf"] if hasattr(model, "named_steps") else model.calibrated_classifiers_[0].estimator.named_steps["tfidf"]
            if tfidf.transform(X).nnz == 0:
                return _rejected_result("no_symptom_detected", t0, vi_matches, flags=flags, past_resolved_symptoms=past_resolved)
        elif X.nnz == 0:
            return _rejected_result("no_symptom_detected", t0, vi_matches, flags=flags, past_resolved_symptoms=past_resolved)
    else:
        feat_cols = bundle["feature_cols"]
        supported_set = get_tabular_supported_features(bundle)
        X_raw, all_matched = text_to_tabular_vector(user_input, feat_cols)
        unsupported_features = [c for c in all_matched if c not in supported_set]
        matched_features = [c for c in all_matched if c in supported_set]

        if len(all_matched) == 0:
            return _rejected_result("no_symptom_detected", t0, vi_matches, flags=flags, past_resolved_symptoms=past_resolved)
        if len(matched_features) == 0 and unsupported_features:
            return _rejected_result(
                "unsupported_zero_train_features",
                t0,
                vi_matches,
                flags=flags,
                unsupported_features=unsupported_features,
                past_resolved_symptoms=past_resolved,
            )
        X = _zero_unsupported_tabular_columns(X_raw, feat_cols, supported_set)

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
        "query_text": user_input,
        "predictions": predictions,
        "vi_matches": vi_matches,
        "matched_tabular_features": matched_features,
        "unsupported_features": unsupported_features,
        "past_resolved_symptoms": past_resolved,
        "no_feature_matched": False,
        "empty_input": False,
        "is_treatment_request": flags["is_treatment_request"],
        "red_flag_detected": flags["red_flag_detected"],
        "has_folk_concept": flags["has_folk_concept"],
        "is_general_info_query": flags["is_general_info_query"],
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
        feat_cols = ref["feature_cols"]
        supported_set = get_tabular_supported_features(ref)
        X_tab_raw, all_matched = text_to_tabular_vector(user_input, feat_cols)
        matched_features = [c for c in all_matched if c in supported_set]
        X_tab = _zero_unsupported_tabular_columns(X_tab_raw, feat_cols, supported_set)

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
        "query_text": user_input,
        "predictions": predictions,
        "vi_matches": vi_matches,
        "matched_tabular_features": matched_features,
        "unsupported_features": gate_res.get("unsupported_features", []),
        "past_resolved_symptoms": gate_res.get("past_resolved_symptoms", []),
        "no_feature_matched": False,
        "empty_input": False,
        "is_treatment_request": gate_res.get("is_treatment_request", False),
        "red_flag_detected": gate_res.get("red_flag_detected", False),
        "has_folk_concept": gate_res.get("has_folk_concept", False),
        "is_general_info_query": gate_res.get("is_general_info_query", False),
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


def build_clarifying_question_specs(result: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Tạo danh sách câu hỏi làm rõ kèm metadata loại câu hỏi và slot cập nhật cho hội thoại nhiều lượt."""
    if result.get("status", "ok") != "ok" or result.get("red_flag_detected") or result.get("is_general_info_query"):
        return []

    query = result.get("query_text", "")
    parsed = parse_symptom_clauses(query) if query else {}
    current = " ".join(
        _extract_symptom_ids_from_raw(parsed["current_text"]) if query else
        list(result.get("vi_matches", [])) + list(result.get("matched_tabular_features", []))
    ).lower()
    # Câu trả lời phủ định/đã hết cũng là thông tin đã biết, không hỏi lại như chưa có.
    known = " ".join([
        current,
        " ".join(_extract_symptom_ids_from_raw(parsed.get("negated_text", ""))),
        " ".join(result.get("past_resolved_symptoms", parsed.get("past_resolved_symptoms", []))),
    ]).lower()
    current_raw = _strip_vi_accents(parsed.get("current_text", ""))
    negated_raw = _strip_vi_accents(parsed.get("negated_text", ""))

    def has(text: str, pattern: str) -> bool:
        return bool(re.search(rf"\b(?:{pattern})\b", text))

    specs: List[Dict[str, Any]] = []
    coughing = has(current, r"cough|coughing")
    if coughing:
        if not has(known, r"dry cough|phlegm|sputum"):
            specs.append({"text": "Bạn ho khan hay ho có đờm?", "kind": "choice"})
        else:
            accompanying = [
                (label, pos_c, neg_c)
                for pattern, label, pos_c, neg_c in [
                    (r"shortness of breath|breathlessness|difficulty breathing", "khó thở", "khó thở", "không khó thở"),
                    (r"chest pain|chest tightness", "tức ngực", "tức ngực", "không tức ngực"),
                ]
                if not has(known, pattern)
            ]
            if len(accompanying) == 1:
                label, pos_c, neg_c = accompanying[0]
                specs.append({
                    "text": f"Khi ho, bạn có {label} không?",
                    "kind": "yes_no",
                    "yes_clause": pos_c,
                    "no_clause": neg_c,
                })
            elif len(accompanying) > 1:
                labels = " hoặc ".join(item[0] for item in accompanying)
                specs.append({"text": f"Khi ho, bạn có {labels} không?", "kind": "multi_yes_no"})

    if has(current, r"nausea"):
        if not has(known, r"vomiting"):
            specs.append({"text": "Bạn chỉ buồn nôn hay đã nôn thành lần?", "kind": "choice"})
        elif coughing and not re.search(r"sau (?:con )?ho", current_raw) and not re.search(r"khong sau (?:con )?ho", negated_raw):
            specs.append({
                "text": "Buồn nôn có xuất hiện ngay sau cơn ho không?",
                "kind": "yes_no",
                "yes_clause": "buồn nôn sau cơn ho",
                "no_clause": "buồn nôn không sau cơn ho",
            })
    elif has(current, r"vomiting") and not re.search(r"\d+\s*lan", current_raw):
        specs.append({"text": "Bạn đã nôn bao nhiêu lần?", "kind": "open_detail"})

    if has(current, r"dizziness") and not re.search(r"quay cuong|xoay tron|dung day|dung len|xay xam|toi sam", current_raw):
        specs.append({"text": "Bạn chóng mặt kiểu quay cuồng hay xây xẩm khi đứng dậy?", "kind": "choice"})

    if has(current, r"(?:abdominal|stomach|pelvic) pain"):
        if not has(current, r"(?:upper|lower) abdominal pain|pelvic pain") and not re.search(r"thuong vi|bung duoi|quanh ron", current_raw):
            specs.append({"text": "Bạn đau bụng ở vị trí nào: thượng vị, quanh rốn hay bụng dưới?", "kind": "choice"})
        else:
            accompanying = [
                (label, pos_c, neg_c, kind)
                for pattern, label, pos_c, neg_c, kind in [
                    (r"diarrhea|diarrhoea", "tiêu chảy", "tiêu chảy", "không tiêu chảy", "yes_no"),
                    (r"nausea|vomiting", "buồn nôn hoặc nôn", None, None, "multi_yes_no"),
                ]
                if not has(known, pattern)
            ]
            if len(accompanying) == 1:
                label, pos_c, neg_c, kind = accompanying[0]
                if kind == "yes_no":
                    specs.append({
                        "text": f"Ngoài đau bụng, bạn có {label} không?",
                        "kind": "yes_no",
                        "yes_clause": pos_c,
                        "no_clause": neg_c,
                    })
                else:
                    specs.append({
                        "text": f"Ngoài đau bụng, bạn có {label} không?",
                        "kind": "multi_yes_no",
                    })
            elif len(accompanying) > 1:
                labels = " hoặc ".join(item[0] for item in accompanying)
                specs.append({"text": f"Ngoài đau bụng, bạn có {labels} không?", "kind": "multi_yes_no"})

    if has(current, r"heartburn|acid reflux|regurgitation") and not re.search(r"sau an|sau khi an|khi nam|nam xuong", current_raw):
        specs.append({"text": "Ợ chua hoặc nóng rát có xuất hiện sau ăn hay khi nằm xuống không?", "kind": "choice"})

    if has(current, r"urination|urinating|urine"):
        if not has(known, r"blood in urine"):
            specs.append({
                "text": "Bạn có thấy máu trong nước tiểu không?",
                "kind": "yes_no",
                "yes_clause": "tiểu ra máu",
                "no_clause": "không tiểu ra máu",
            })
        elif not re.search(r"mau|mui|duc", current_raw):
            specs.append({"text": "Nước tiểu có đục, đổi màu hoặc mùi khác thường không?", "kind": "multi_yes_no"})

    if has(current, r"itching|skin rash|skin peeling|scaliness"):
        if not re.search(r"ke chan|da dau|tay|chan|lung|mat|toan than", current_raw):
            specs.append({"text": "Vùng ngứa hoặc nổi mẩn nằm ở đâu trên cơ thể?", "kind": "open_detail"})
        elif not has(known, r"peeling|scaliness") and not re.search(r"mun nuoc|ri dich|dong vay", current_raw):
            specs.append({"text": "Vùng da đó có mụn nước, rỉ dịch hay bong tróc không?", "kind": "multi_yes_no"})

    if has(current, r"headache") and not re.search(r"nua dau|mot ben|hai ben|vung tran|sau gay", current_raw):
        specs.append({"text": "Bạn đau đầu ở một bên, hai bên hay vị trí nào cụ thể?", "kind": "choice"})

    if has(current, r"fever") and not re.search(r"\d+(?:[.,]\d+)?\s*(?:do|°c|°)\b", current_raw):
        specs.append({"text": "Bạn đã đo nhiệt độ chưa, cao nhất bao nhiêu độ?", "kind": "open_detail"})

    duration_known = bool(re.search(
        r"(?:\d+|mot|hai|ba|bon|nam|sau|bay|tam|chin|muoi)\s*(?:ngay|hom|gio|phut|tuan|thang|nam)\b"
        r"|hom qua|toi qua|sang nay|tu sang|tu toi|tu trua",
        current_raw,
    ))
    if current and not duration_known:
        specs.append({"text": "Các triệu chứng bạn vừa mô tả bắt đầu từ khi nào?", "kind": "duration"})
    return specs[:3]


def build_clarifying_questions(result: Dict[str, Any]) -> List[str]:
    """Hỏi tối đa 3 chi tiết còn thiếu từ triệu chứng, không suy ngược từ nhãn bệnh."""
    return [spec["text"] for spec in build_clarifying_question_specs(result)]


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

    if result.get("no_feature_matched"):
        lines = prefix_lines + [
            f"### Chưa đủ thông tin triệu chứng (`{dataset_key}` | `{model_key}`)",
            "- Hệ thống chưa trích xuất được từ khóa triệu chứng phù hợp với dữ liệu của bộ này.",
            "- **Gợi ý:** Hãy mô tả rõ hơn bằng tiếng Việt (VD: *sốt cao, đau đầu, buồn nôn, phát ban, ho, tiểu buốt...*), "
            "hoặc chuyển sang bộ **`symptom2disease`** để phân tích mô tả tự nhiên tốt hơn.",
        ]
        return "\n".join(lines)

    preds = result["predictions"]
    top1 = preds[0]
    disease_display = get_disease_display_name(top1["disease"])
    conf_str = f"`{top1['confidence']}%`" if top1["confidence"] is not None else "`Không hỗ trợ điểm xác suất`"

    lines = prefix_lines + [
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
    if result.get("past_resolved_symptoms"):
        lines.append(f"- **Triệu chứng đã hết / tiền sử (không dùng để dự đoán hiện tại):** `{', '.join(result['past_resolved_symptoms'])}`")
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
        "current_clauses": [],
        "negated_clauses": [],
        "past_resolved_clauses": [],
        "duration_text": "",
        "pending_questions": [],
        "pending_question_specs": [],
        "known_details": [],
        "dataset_key": None,
        "model_key": None,
        "turn_count": 0,
    }


def _split_atomic_clauses(text: str) -> List[str]:
    if not text or not text.strip():
        return []
    parts = re.split(
        r"\s*,\s*|\s+(?:và|va|and|kèm theo|kem theo|kèm|kem|cùng với|cung voi|cùng|cung|với|voi)\s+",
        text.strip(),
    )
    return [p.strip(" ,.") for p in parts if p.strip(" ,.")]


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


def _remove_symptoms_from_clauses(clauses: List[str], target_ids: set[str]) -> List[str]:
    """Loại bỏ đúng triệu chứng trong target_ids khỏi danh sách mệnh đề mà không xóa các triệu chứng khác."""
    if not target_ids:
        return list(clauses)
    kept: List[str] = []
    for cl in clauses:
        sub_parts = _split_atomic_clauses(cl)
        for sub in sub_parts:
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
    - Tách câu hỏi kiến thức chung (không dự đoán từ ca cũ, không làm mất ca cũ).
    - Gắn câu trả lời Có/Không vào 1 câu hỏi yes_no đang chờ; từ chối mơ hồ nếu là câu hỏi lựa chọn/nhiều ý.
    - Hỗ trợ cập nhật hai chiều (khẳng định <-> phủ định <-> đã hết) và giữ các triệu chứng không liên quan.
    """
    t0 = time.perf_counter()
    new_state = {
        "active": bool(state.get("active")),
        "current_clauses": list(state.get("current_clauses", [])),
        "negated_clauses": list(state.get("negated_clauses", [])),
        "past_resolved_clauses": list(state.get("past_resolved_clauses", [])),
        "duration_text": str(state.get("duration_text", "")),
        "pending_questions": list(state.get("pending_questions", [])),
        "pending_question_specs": list(state.get("pending_question_specs", [])),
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

    parsed_turn = parse_symptom_clauses(raw)
    flags_turn = detect_query_flags(raw, parsed=parsed_turn)

    # 2. Câu hỏi kiến thức chung -> đi qua luồng kiến thức chung, không dự đoán trên ca cũ và giữ nguyên ca cũ
    if parsed_turn["is_general_info_query"]:
        return new_state, _rejected_result("general_info_query", t0, flags=flags_turn)

    # Nếu chưa có ca hoạt động -> xử lý như lượt đầu tiên
    if not new_state["active"]:
        res = _run_prediction_on_query(raw, bundle, ensemble_bundles=ensemble_bundles, top_k=top_k)
        if res["status"] == "ok":
            specs = build_clarifying_question_specs(res)
            new_state["active"] = True
            new_state["current_clauses"] = _split_atomic_clauses(parsed_turn["current_text"])
            new_state["negated_clauses"] = _split_atomic_clauses(parsed_turn["negated_text"])
            new_state["past_resolved_clauses"] = _split_atomic_clauses(parsed_turn["past_resolved_text"])
            new_state["pending_question_specs"] = specs
            new_state["pending_questions"] = [s["text"] for s in specs]
            new_state["dataset_key"] = dataset_key
            new_state["model_key"] = model_key
            new_state["turn_count"] += 1
        return new_state, res

    # 3. Đang trong hội thoại: kiểm tra câu trả lời ngắn Có/Không (có hoặc không có từ lễ phép)/Mơ hồ
    short_ans = _normalize_short_yes_no(fold)
    if short_ans is not None:
        pending_specs = new_state.get("pending_question_specs") or []
        pending_texts = new_state.get("pending_questions") or []
        if short_ans in ("yes", "no") and len(pending_specs) == 1 and pending_specs[0].get("kind") == "yes_no":
            spec = pending_specs[0]
            if short_ans == "yes" and spec.get("yes_clause"):
                new_state["current_clauses"] = _merge_unique_clauses(
                    new_state["current_clauses"], [spec["yes_clause"]]
                )
                new_state["known_details"] = _merge_unique_clauses(
                    new_state["known_details"], [spec["yes_clause"]]
                )
            elif short_ans == "no" and spec.get("no_clause"):
                new_state["negated_clauses"] = _merge_unique_clauses(
                    new_state["negated_clauses"], [spec["no_clause"]]
                )
                new_state["known_details"] = _merge_unique_clauses(
                    new_state["known_details"], [spec["no_clause"]]
                )
            composed = _compose_state_query(new_state)
            res = _run_prediction_on_query(composed, bundle, ensemble_bundles=ensemble_bundles, top_k=top_k)
            new_specs = build_clarifying_question_specs(res)
            new_state["pending_question_specs"] = new_specs
            new_state["pending_questions"] = [s["text"] for s in new_specs]
            new_state["dataset_key"] = dataset_key
            new_state["model_key"] = model_key
            new_state["turn_count"] += 1
            return new_state, res

        res = _rejected_result("ambiguous_reply", t0)
        res["pending_questions"] = pending_texts
        res["query_text"] = _compose_state_query(new_state)
        return new_state, res

    # 4. Kiểm tra đính chính & cập nhật hai chiều (khẳng định <-> phủ định <-> đã hết)
    is_correction = bool(
        re.search(r"(?:noi nham|nham roi|sua lai|bo\s+.+\s+di|thuc ra\s+khong|khong phai\s+bi)", fold)
    )
    turn_cur_ids = set(_extract_symptom_ids_from_raw(parsed_turn["current_text"]))
    turn_neg_ids = set(_extract_symptom_ids_from_raw(parsed_turn["negated_text"]))
    turn_past_ids = set(_extract_symptom_ids_from_raw(parsed_turn["past_resolved_text"]))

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

    # 4c. Thời gian hoặc triệu chứng khẳng định mới (đính chính phủ định -> khẳng định)
    duration_match = re.search(
        r"(?:\d+|mot|hai|ba|bon|nam|sau|bay|tam|chin|muoi)\s*(?:ngay|hom|gio|phut|tuan|thang|nam)\b"
        r"|tu\s+(?:hom qua|toi qua|sang nay|sang|toi|trua)\b",
        fold,
    )
    if duration_match and not turn_cur_ids and not turn_neg_ids and not turn_past_ids:
        new_state["duration_text"] = raw.strip(" .")
        new_state["known_details"] = _merge_unique_clauses(new_state["known_details"], [raw.strip(" .")])
    elif parsed_turn["current_text"]:
        # Gỡ phủ định/tiền sử cũ nếu lượt mới khẳng định lại cùng triệu chứng
        if turn_cur_ids:
            new_state["negated_clauses"] = _remove_symptoms_from_clauses(new_state["negated_clauses"], turn_cur_ids)
            new_state["past_resolved_clauses"] = _remove_symptoms_from_clauses(
                new_state["past_resolved_clauses"], turn_cur_ids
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
    new_specs = build_clarifying_question_specs(res)
    new_state["pending_question_specs"] = new_specs
    new_state["pending_questions"] = [s["text"] for s in new_specs]
    new_state["dataset_key"] = dataset_key
    new_state["model_key"] = model_key
    new_state["turn_count"] += 1
    return new_state, res
