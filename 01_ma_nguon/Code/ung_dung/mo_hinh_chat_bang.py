"""Biểu diễn ca bảng thành cụm triệu chứng cho mô hình hội thoại."""
import numpy as np
import joblib
from scipy.sparse import csr_matrix
from functools import lru_cache

from ung_dung.cau_hinh import MODEL_DIR


SPECIALTIES = (
    ("cough", "coughing up sputum", "wheezing", "nasal congestion", "coryza", "sneezing",
     "hoarse voice", "sore throat", "congestion in chest", "hemoptysis", "drainage in throat", "frontal headache"),
    ("upper abdominal pain", "lower abdominal pain", "sharp abdominal pain", "burning abdominal pain",
     "stomach bloating", "heartburn", "regurgitation", "burning chest pain", "diarrhea", "constipation", "rectal bleeding",
     "blood in stool", "pain of the anus", "mass or swelling around the anus", "flatulence", "melena", "vomiting blood"),
    ("skin rash", "skin lesion", "acne or pimples", "itching of skin", "abnormal appearing skin",
     "skin dryness, peeling, scaliness, or roughness", "skin irritation", "warts", "irregular appearing nails"),
    ("painful urination", "frequent urination", "blood in urine", "symptoms of bladder",
     "symptoms of prostate", "hesitancy", "unusual color or odor to urine", "retention of urine",
     "involuntary urination", "excessive urination at night", "pain in testicles", "swelling of scrotum"),
    ("joint pain", "joint stiffness or tightness", "foot or toe pain", "foot or toe swelling", "knee pain", "knee swelling",
     "shoulder pain", "wrist pain", "wrist swelling", "hip pain", "back pain", "low back pain", "neck pain"),
    ("toothache", "ear pain", "diminished hearing", "itchy ear(s)", "fluid in ear", "pus draining from ear",
     "eye redness", "pain in eye", "foreign body sensation in eye", "white discharge from eye", "gum pain", "bleeding gums",
     "plugged feeling in ear", "eyelid swelling", "ringing in ear"),
    ("headache", "dizziness", "seizures", "focal weakness", "slurring words", "abnormal involuntary movements",
     "disturbance of memory", "depression", "anxiety and nervousness", "delusions or hallucinations"),
    ("palpitations", "irregular heartbeat", "increased heart rate", "leg swelling", "peripheral edema",
     "weight gain", "recent weight loss", "feeling cold", "excessive appetite", "thirst"),
)


class TabularTextClassifier:
    def __init__(self, columns, classifier):
        self.columns = tuple(columns)
        self.classifier = classifier

    def texts(self, matrix):
        vectors = csr_matrix(matrix, copy=True)
        vectors.sort_indices()
        return [" ; ".join(self.columns[index].replace("_", " ") for index in indices)
                for indices in np.split(vectors.indices, vectors.indptr[1:-1])]

    def fit(self, matrix, labels):
        self.classifier.fit(self.texts(matrix), labels)
        self.classes_ = self.classifier.classes_
        return self

    def predict_proba(self, matrix):
        return self.classifier.predict_proba(self.texts(matrix))


def apply_training_prior(probabilities, prior, power):
    tempered = probabilities * prior ** power
    return tempered / tempered.sum(axis=-1, keepdims=True)


@lru_cache(maxsize=1)
def load_chat_model():
    path = MODEL_DIR / "disease_symptom_extensive" / "chat" / "chat_sparse.joblib"
    return joblib.load(path) if path.is_file() else None


def matching_chat_model(bundle):
    selected = load_chat_model()
    keys = ("model_key", "split_run_id", "feature_schema_hash")
    if selected and all(selected[key] == bundle.get(key) for key in keys):
        return selected
    return None


def chat_probabilities(bundle, X):
    """Áp dụng ứng viên đã kiểm tra provenance cho đúng tổ hợp hội thoại."""
    selected = matching_chat_model(bundle)
    if selected:
        result = selected["model"].predict_proba(X)[0]
        result = apply_training_prior(result, selected["prior"], selected["prior_power"])
        if np.count_nonzero(X) < 4:
            # Chỉ điều chỉnh các ứng viên sát điểm để chọn câu hỏi. Giữ khối
            # lượng xác suất của nhóm và không đưa ứng viên xa điểm lên trước.
            close = result >= .8 * result.max()
            if close.sum() > 1:
                mass = result[close].sum()
                result[close] = mass * apply_training_prior(result[close], selected["prior"][close], .25)
        return result
    return bundle["model"].predict_proba(X)[0]


def specialty_probabilities(probs, features, labels, profiles):
    """Hạ điểm ứng viên đi chéo nhóm khi có ít nhất hai dấu hiệu cùng nhóm."""
    observed = set(features)
    votes = np.array([len(observed.intersection(group)) for group in SPECIALTIES])
    group_id = int(np.argmax(votes))
    if votes[group_id] < 2 or votes[group_id] / votes.sum() < .75:
        return probs
    adjusted = probs.copy()
    for index, label in enumerate(labels):
        profile = profiles.get(label, {})
        if not profile:
            continue
        scores = [sum(sorted((profile.get(col, 0) for col in group), reverse=True)[:3])
                  for group in SPECIALTIES]
        relevant = scores[group_id]
        strongest = max(scores)
        if strongest >= .6 and relevant < .25 * strongest:
            adjusted[index] *= .08
    return adjusted / adjusted.sum()
