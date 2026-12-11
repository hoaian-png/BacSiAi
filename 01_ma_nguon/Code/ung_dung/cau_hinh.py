"""Cấu hình đường dẫn và danh mục chuẩn cho ứng dụng Streamlit (chạy nội bộ)."""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[3]
DATA_PROC_DIR = BASE_DIR / "02_du_lieu" / "02_da_xu_ly"
APP_DATA_DIR = BASE_DIR / "02_du_lieu" / "03_du_lieu_app"
MODEL_DIR = BASE_DIR / "03_mo_hinh"
RESULT_DIR = BASE_DIR / "09_ket_qua"

CHAT_HISTORY_PATH = APP_DATA_DIR / "lich_su_chat.json"
METRICS_CSV_PATH = RESULT_DIR / "ket_qua_15_to_hop.csv"
DATA_STATS_PATH = RESULT_DIR / "thong_ke_du_lieu.json"

DATASETS = {
    "symptom2disease": {
        "ten_hien_thi": "Symptom2Disease (Văn bản · 24 bệnh)",
        "ten_ngan": "Symptom2Disease",
        "loai": "text",
        "nhom": "nhom_text",
        "mo_ta": "Mô tả triệu chứng bằng ngôn ngữ tự nhiên (Kaggle).",
    },
    "symptom_to_diagnosis": {
        "ten_hien_thi": "Symptom to Diagnosis (Văn bản · 22 bệnh)",
        "ten_ngan": "Symptom to Diagnosis",
        "loai": "text",
        "nhom": "nhom_text",
        "mo_ta": "Mô tả triệu chứng lâm sàng dạng câu ngắn (HuggingFace).",
    },
    "disease_symptom_extensive": {
        "ten_hien_thi": "Disease Symptom Extensive (Bảng · 50 bệnh · 52,8k mẫu)",
        "ten_ngan": "Disease Symptom Extensive",
        "loai": "tabular",
        "nhom": "nhom_tabular",
        "mo_ta": "377 cột triệu chứng nhị phân 0/1 (52.750 mẫu sạch sau khử trùng lặp).",
    },
}

MODELS = {
    "naive_bayes": "Naive Bayes",
    "logistic_regression": "Logistic Regression",
    "linear_svc": "LinearSVC (Calibrated)",
    "random_forest": "Random Forest",
    "xgboost": "XGBoost",
}

ALL_MODELS_DISPLAY = {
    **MODELS,
    "dummy_baseline": "Dummy Baseline",
}

SAMPLE_QUESTIONS = [
    {
        "nhan": "Sốt cao, đau đầu, đau hốc mắt",
        "noi_dung": "Tôi bị sốt cao, đau đầu, phát ban đỏ và đau hốc mắt.",
    },
    {
        "nhan": "Ho, tức ngực, sụt cân",
        "noi_dung": "Tôi bị ho, tức ngực, sốt và sụt cân.",
    },
    {
        "nhan": "Tiểu nhiều, tiểu buốt, đau bụng dưới",
        "noi_dung": "Tôi bị đi tiểu nhiều, tiểu buốt, tiểu rắt và đau bụng.",
    },
    {
        "nhan": "Ợ nóng, trào ngược, đau thượng vị",
        "noi_dung": "Tôi bị ợ nóng, trào ngược và đau thượng vị.",
    },
]

SHORT_MEDICAL_ADVICE = (
    "Kết quả từ mô hình Học máy chỉ phục vụ tham khảo, không thay thế chẩn đoán của bác sĩ. "
    "Nếu triệu chứng kéo dài hoặc nặng hơn, hãy đến cơ sở y tế để được thăm khám."
)
