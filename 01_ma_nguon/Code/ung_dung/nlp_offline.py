"""
Module NLP chạy 100% Offline từ 03_mo_hinh/nlp_offline/:
1. Dịch máy Việt -> Anh bằng VietAI/envit5-translation (chỉ kích hoạt với câu tiếng Việt có dấu, có LRU cache).
2. Semantic Symptom Matching bằng all-MiniLM-L6-v2 cho các cụm triệu chứng sang 377 đặc trưng bộ Tabular.
"""

from __future__ import annotations

import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

from ung_dung.cau_hinh import MODEL_DIR

NLP_OFFLINE_DIR = MODEL_DIR / "nlp_offline"
ENVIT5_DIR = NLP_OFFLINE_DIR / "envit5-translation"
MINILM_DIR = NLP_OFFLINE_DIR / "all-MiniLM-L6-v2"

_VI_ACCENT_RE = re.compile(
    r"[àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵđ"
    r"ÀÁẢÃẠĂẰẮẲẴẶÂẦẤẨẪẬÈÉẺẼẸÊỀẾỂỄỆÌÍỈĨỊÒÓỎÕỌÔỒỐỔỖỘƠỜỚỞỠỢÙÚỦŨỤƯỪỨỬỮỰỲÝỶỸỴĐ]"
)

# Ánh xạ bổ sung một số cụm từ Y học Anh-Anh mà envit5 hay dịch sát nghĩa sang cụm chuẩn của dữ liệu train
EN_NMT_CLINICAL_NORMALIZATION: Dict[str, str] = {
    "orbital pain": "pain behind the eyes",
    "eye socket pain": "pain behind the eyes",
    "pain in the eye sockets": "pain behind the eyes",
    "epigastric pain": "upper abdominal pain burning",
    "epigastrium pain": "upper abdominal pain burning",
    "painful swallowing": "difficulty in swallowing sore throat",
    "hurts to swallow": "difficulty in swallowing sore throat",
    "low-grade fever": "mild fever",
    "low grade fever": "mild fever",
    "high temperature": "high fever",
    "heartburned": "heartburn",
    "acid up my neck": "acid reflux regurgitation",
    "acid reflux into the throat": "acid reflux regurgitation",
    "red rash": "skin rash",
    "skin redness": "skin rash",
    "itchy skin": "itching of skin",
    "itchiness": "itching",
    "muscle aches": "muscle pain",
    "body aches": "body ache muscle pain",
    "short of breath": "shortness of breath",
    "difficulty breathing": "shortness of breath breathlessness",
    "trouble breathing": "shortness of breath",
    "frequent urination": "frequent urination",
    "painful urination": "painful urination burning sensation when urinating",
    "burning urination": "painful urination burning sensation when urinating",
    "bloody urine": "blood in urine",
    "blood in the urine": "blood in urine",
    "bloody stool": "blood in stool",
    "forgetfulness": "memory loss disturbance of memory",
    "difficulty concentrating": "difficulty concentrating",
    "spinning dizziness": "dizziness vertigo",
    "lightheadedness": "dizziness",
}


def has_vietnamese_diacritics(text: str) -> bool:
    """Kiểm tra văn bản có dấu tiếng Việt không (envit5 chỉ dịch chính xác câu có dấu)."""
    return bool(text and _VI_ACCENT_RE.search(text))


def uses_vietnamese_negation_context(text: str, folded: str) -> bool:
    """Recognize Vietnamese context before interpreting an English negator."""
    return has_vietnamese_diacritics(text) or bool(re.search(
        r"\b(?:an no|no bung|no bu|toi|minh|khong|dau bung|dau hong|buon non|kho tho)\b",
        folded,
    ))


def is_nmt_available() -> bool:
    return ENVIT5_DIR.exists() and (ENVIT5_DIR / "config.json").exists()


def is_semantic_available() -> bool:
    return MINILM_DIR.exists() and (MINILM_DIR / "config.json").exists()


@lru_cache(maxsize=1)
def _load_envit5():
    if os.environ.get("BACSIAI_DISABLE_NMT") == "1" or not is_nmt_available():
        return None, None
    try:
        from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

        tok = AutoTokenizer.from_pretrained(str(ENVIT5_DIR), local_files_only=True)
        mod = AutoModelForSeq2SeqLM.from_pretrained(str(ENVIT5_DIR), local_files_only=True)
        mod.eval()
        return tok, mod
    except Exception:
        return None, None


@lru_cache(maxsize=1)
def _load_minilm():
    if os.environ.get("BACSIAI_DISABLE_SEMANTIC") == "1" or not is_semantic_available():
        return None
    try:
        from sentence_transformers import SentenceTransformer

        return SentenceTransformer(str(MINILM_DIR), local_files_only=True)
    except Exception:
        return None


@lru_cache(maxsize=4)
def _encode_feature_catalog(feature_cols_tuple: Tuple[str, ...]):
    model = _load_minilm()
    if model is None:
        return None
    col_texts = [c.replace("_", " ").strip().lower() for c in feature_cols_tuple]
    return model.encode(col_texts, normalize_embeddings=True, show_progress_bar=False)


def normalize_nmt_clinical_english(text_en: str) -> str:
    """Chuẩn hóa một số cách dịch y khoa của envit5 về từ khóa đồng nhất với tập train."""
    out = text_en
    lowered = out.lower()
    for src, dst in sorted(EN_NMT_CLINICAL_NORMALIZATION.items(), key=lambda x: -len(x[0])):
        pat = rf"(?<!\w){re.escape(src)}(?!\w)"
        if re.search(pat, lowered) and dst not in lowered:
            out = f"{out} {dst}"
            lowered = out.lower()
    return re.sub(r"\s+", " ", out).strip()


@lru_cache(maxsize=1024)
def translate_vi_to_en_offline(text: str) -> Optional[str]:
    """
    Dịch một đoạn tiếng Việt có dấu sang tiếng Anh bằng VietAI/envit5-translation cục bộ.
    Trả về None nếu không có dấu tiếng Việt hoặc mô hình NMT chưa sẵn sàng.
    """
    clean = re.sub(r"\s+", " ", (text or "")).strip()
    if not clean or not has_vietnamese_diacritics(clean):
        return None

    tok, mod = _load_envit5()
    if tok is None or mod is None:
        return None

    try:
        import torch

        prompt = f"vi: {clean}"
        enc = tok([prompt], return_tensors="pt", truncation=True, max_length=256)
        with torch.no_grad():
            out = mod.generate(**enc, max_new_tokens=160, num_beams=1)
        decoded = tok.decode(out[0], skip_special_tokens=True).strip()
        if decoded.lower().startswith("en:"):
            decoded = decoded[3:].strip()
        return normalize_nmt_clinical_english(decoded) if decoded else None
    except Exception:
        return None


def split_english_symptom_phrases(text_en: str) -> List[str]:
    """Tách câu tiếng Anh đã dịch thành các cụm triệu chứng ngắn để đối chiếu ngữ nghĩa chính xác."""
    if not text_en or not text_en.strip():
        return []
    cleaned = re.sub(
        r"\b(?:i(?:'m| am| have been| have| had| feel| currently)?|currently|experiencing|suffering from|symptoms?\s+(?:like|such as)|lately|recently)\b",
        " ",
        text_en,
        flags=re.IGNORECASE,
    )
    parts = re.split(r"[,;.&]+|\b(?:and|with|as well as)\b", cleaned, flags=re.IGNORECASE)
    out: List[str] = []
    for p in parts:
        p_clean = re.sub(r"\s+", " ", p).strip(" .,:;-")
        if len(p_clean) >= 3 and any(ch.isalpha() for ch in p_clean):
            out.append(p_clean.lower())
    return out


@lru_cache(maxsize=1024)
def _semantic_match_cached(
    english_text: str,
    feature_cols_tuple: Tuple[str, ...],
    threshold: float,
) -> Tuple[str, ...]:
    model = _load_minilm()
    if model is None or not english_text or not feature_cols_tuple:
        return ()

    phrases = split_english_symptom_phrases(english_text)
    if not phrases:
        return ()

    col_vecs = _encode_feature_catalog(feature_cols_tuple)
    if col_vecs is None:
        return ()

    p_vecs = model.encode(phrases, normalize_embeddings=True, show_progress_bar=False)
    sims = p_vecs @ col_vecs.T

    matched: List[str] = []
    seen = set()
    for i in range(len(phrases)):
        best_idx = int(np.argmax(sims[i]))
        best_sim = float(sims[i, best_idx])
        if best_sim >= threshold:
            col_name = feature_cols_tuple[best_idx]
            if col_name not in seen:
                seen.add(col_name)
                matched.append(col_name)
    return tuple(matched)


def semantic_match_tabular_features(
    english_text: str,
    feature_cols: List[str],
    threshold: float = 0.72,
) -> List[str]:
    """
    Khớp ngữ nghĩa từng cụm triệu chứng tiếng Anh sang danh sách 377 cột của bộ Tabular.
    So sánh trên TOÀN BỘ 377 cột (kể cả 193 cột zero-train) để không đánh tráo cột unsupported sang cột khác.
    """
    if not english_text or not feature_cols:
        return []
    return list(_semantic_match_cached(english_text, tuple(feature_cols), float(threshold)))
