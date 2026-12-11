"""
Tải tập dữ liệu tiếng Việt độc lập PB3002/ViMedical_Disease từ HuggingFace,
chạy đánh giá thực tế trên cả 15 tổ hợp mô hình (3 datasets x 5 models),
đối chiếu với tập QA tiếng Việt nội bộ (tap_kiem_thu_tieng_viet.json)
và xuất báo cáo Excel nhiều sheet tại 09_ket_qua/bao_cao_danh_gia_he_thong.xlsx.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Tuple

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
import pandas as pd
from datasets import load_dataset
from sklearn.metrics import accuracy_score, f1_score

BASE_DIR = Path(__file__).resolve().parents[1]
CODE_DIR = BASE_DIR / "01_ma_nguon" / "Code"
APP_DATA_DIR = BASE_DIR / "02_du_lieu" / "03_du_lieu_app"
RESULT_DIR = BASE_DIR / "09_ket_qua"

sys.path.insert(0, str(CODE_DIR))

from ung_dung.bo_nap_tai_nguyen import load_experiment_metrics, load_model_bundle  # noqa: E402
from ung_dung.bo_tra_loi_chatbot import (  # noqa: E402
    DISEASE_VI_MAP,
    get_disease_display_name,
    predict_top_k,
)
from ung_dung.cau_hinh import DATASETS, MODELS  # noqa: E402

# Ánh xạ 1-1 chính xác từ nhãn tiếng Việt của PB3002/ViMedical_Disease sang nhãn tiếng Anh chuẩn (lowercase)
VIMEDICAL_TO_EN_MAP: Dict[str, str] = {
    "Mụn Trứng Cá": "acne",
    "Viêm Khớp": "arthritis",
    "Hen Suyễn": "bronchial asthma",
    "Bệnh Thủy Đậu": "chicken pox",
    "Sốt Xuất Huyết": "dengue",
    "Đái Tháo Đường": "diabetes",
    "Bệnh Trĩ": "dimorphic hemorrhoids",
    "Trào Ngược Dạ Dày Thực Quản": "gastroesophageal reflux disease",
    "Tăng Huyết Áp": "hypertension",
    "Sốt Rét": "malaria",
    "Đau Nửa Đầu": "migraine",
    "Viêm Loét Dạ Dày Tá Tràng": "peptic ulcer disease",
    "Viêm Phổi": "pneumonia",
    "Nhiễm Khuẩn Đường Tiết Niệu": "urinary tract infection",
    "Suy Giãn Tĩnh Mạch Chi Dưới": "varicose veins",
    "Viêm Mũi Dị Ứng": "allergy",
    # Nhóm bổ sung khớp riêng cho disease_symptom_extensive
    "Bệnh Viêm Tụy Cấp": "acute pancreatitis",
    "Rối Loạn Lo Âu": "anxiety",
    "Viêm Túi Mật": "cholecystitis",
    "Táo Bón": "chronic constipation",
    "Viêm Bàng Quang": "cystitis",
    "Trầm Cảm": "depression",
    "Viêm Da Cơ Địa": "eczema",
    "Xuất Huyết Tiêu Hóa": "gastrointestinal hemorrhage",
    "Bệnh Gout": "gout",
    "Hạ Đường Huyết": "hypoglycemia",
    "Ngưng Thở Khi Ngủ": "obstructive sleep apnea (osa)",
    "Viêm Tai Giữa": "otitis media",
    "Viêm Mũi Dị Ứng Thời Tiết": "seasonal allergies (hay fever)",
}

OUT_OF_SCOPE_DISEASES = [
    "Alzheimer",
    "Đột Quỵ",
    "Bệnh Quai Bị",
    "Cận Thị",
    "Sỏi Bàng Quang",
]

BEST_MODEL_BY_DS = {
    "symptom2disease": "linear_svc",
    "symptom_to_diagnosis": "logistic_regression",
    "disease_symptom_extensive": "naive_bayes",
}


def prepare_external_dataset() -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Đọc tập ViMedical đã lưu cục bộ (hoặc tải từ HuggingFace nếu chưa có)."""
    ext_csv = APP_DATA_DIR / "vimedical_external_test.csv"
    if ext_csv.exists():
        combined = pd.read_csv(ext_csv)
        combined["expected_en"] = combined["expected_en"].fillna("")
        in_scope_df = combined[combined["scope"] == "in_scope"].copy().reset_index(drop=True)
        oos_df = combined[combined["scope"] == "out_of_scope"].copy().reset_index(drop=True)
        return in_scope_df, oos_df

    ds = load_dataset("PB3002/ViMedical_Disease")["train"].to_pandas()
    ds["Question"] = ds["Question"].astype(str).str.replace(r"\s+", " ", regex=True).str.strip()
    ds["Disease"] = ds["Disease"].astype(str).str.strip()

    in_scope_df = ds[ds["Disease"].isin(VIMEDICAL_TO_EN_MAP)].copy()
    in_scope_df["expected_en"] = in_scope_df["Disease"].map(VIMEDICAL_TO_EN_MAP)
    in_scope_df["scope"] = "in_scope"

    oos_df = ds[ds["Disease"].isin(OUT_OF_SCOPE_DISEASES)].copy()
    oos_df["expected_en"] = ""
    oos_df["scope"] = "out_of_scope"

    combined = pd.concat([in_scope_df, oos_df], ignore_index=True)
    combined.insert(0, "id", [f"VM-{i:04d}" for i in range(1, len(combined) + 1)])

    APP_DATA_DIR.mkdir(parents=True, exist_ok=True)
    ext_csv = APP_DATA_DIR / "vimedical_external_test.csv"
    combined.to_csv(ext_csv, index=False, encoding="utf-8-sig")

    # Tạo file mẫu gọn 40 dòng (cột text) để người dùng tải trực tiếp lên Tab 3 (Dự đoán hàng loạt)
    sample_tab3 = (
        combined[combined["scope"] == "in_scope"]
        .groupby("Disease", group_keys=False)
        .head(1)
        .head(25)
        .copy()
    )
    sample_oos = oos_df.groupby("Disease", group_keys=False).head(1).copy()
    tab3_df = pd.concat([sample_tab3, sample_oos], ignore_index=True)[["Question", "Disease", "expected_en", "scope"]]
    tab3_df = tab3_df.rename(columns={"Question": "text", "Disease": "benh_tham_chieu_vn"})
    tab3_df.to_csv(APP_DATA_DIR / "vimedical_tab3_sample.csv", index=False, encoding="utf-8-sig")

    return in_scope_df, oos_df


def classify_error_reason(
    scope: str,
    res: Dict[str, Any],
    expected_en: str,
) -> str:
    """Phân loại nguyên nhân lỗi kỹ thuật chi tiết cho từng mẫu test."""
    status = res["status"]
    reason = res["reason"]
    preds = [p["disease"].lower() for p in res.get("predictions", [])]

    if scope == "out_of_scope":
        if status == "rejected":
            return f"Đúng (Từ chối câu ngoài phạm vi: {reason})"
        return "Lỗi: Gán nhầm bệnh cho câu ngoài phạm vi"

    # In-scope
    if status == "rejected":
        if reason == "general_info_query":
            return "Lỗi Parser: Câu có triệu chứng nhưng đuôi 'bệnh gì?' bị nhận nhầm là hỏi kiến thức chung"
        if reason == "no_symptom_detected":
            return "Lỗi Từ điển/Ánh xạ: Không khớp được triệu chứng sang từ khóa Anh"
        if reason == "out_of_scope_low_confidence":
            return "Lỗi OOD/Từ điển: Đã dịch nhưng từ vựng triệu chứng hoặc xác suất không khớp danh mục"
        if reason == "unsupported_zero_train_features":
            return "Lỗi Dữ liệu Tabular: Triệu chứng rơi vào 193 cột có 0 mẫu train"
        return f"Lỗi Từ chối khác ({reason})"

    if preds and preds[0] == expected_en:
        return "Đúng Top-1"
    if expected_en in preds[:3]:
        return "Đúng Top-3 (Sai Top-1)"
    return "Lỗi Phân loại ML (Nhận diện được triệu chứng nhưng dự đoán sai bệnh)"


def evaluate_qa_internal(bundles: Dict[Tuple[str, str], Dict[str, Any]]) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Đánh giá đủ 15 tổ hợp trên tập QA tiếng Việt nội bộ (20 câu)."""
    qa_path = APP_DATA_DIR / "tap_kiem_thu_tieng_viet.json"
    with open(qa_path, "r", encoding="utf-8") as f:
        cases = json.load(f)["cases"]

    summary_rows = []
    detail_rows = []

    for ds_key in DATASETS:
        for mk in MODELS:
            bundle = bundles[(ds_key, mk)]
            classes_lower = {str(c).lower() for c in bundle["label_encoder"].classes_}

            y_true, y_pred, top3_hits = [], [], []
            in_scope_eval_total = 0
            in_scope_rejected = 0
            should_reject_total = 0
            should_reject_hit = 0
            extracted_nonempty = 0

            for c in cases:
                res = predict_top_k(bundle, c["text"], top_k=3)
                preds = [p["disease"].lower() for p in res["predictions"]]
                rejected = res["status"] == "rejected"

                if res["vi_matches"] or res["matched_tabular_features"]:
                    extracted_nonempty += 1

                if c.get("should_reject"):
                    should_reject_total += 1
                    if rejected:
                        should_reject_hit += 1
                elif c.get("in_scope"):
                    in_scope_eval_total += 1
                    if rejected:
                        in_scope_rejected += 1

                exp_d = (c.get("expected_disease") or "").lower()
                in_ds_scope = bool(exp_d and exp_d in classes_lower)
                if in_ds_scope:
                    y_true.append(exp_d)
                    y_pred.append(preds[0] if (preds and not rejected) else "__rejected__")
                    top3_hits.append(1 if (not rejected and exp_d in preds) else 0)

                if mk == BEST_MODEL_BY_DS[ds_key]:
                    top1_d = preds[0] if preds else ""
                    top1_conf = res["predictions"][0]["confidence"] if res["predictions"] else None
                    top3_str = " | ".join(f"{p['disease']} ({p['confidence']}%)" for p in res["predictions"])
                    if c.get("should_reject"):
                        eval_note = "Đúng (Từ chối)" if rejected else "Lỗi: Không từ chối câu ngoài phạm vi"
                    elif not exp_d:
                        eval_note = "Câu mơ hồ (không gán nhãn chuẩn)"
                    elif not in_ds_scope:
                        eval_note = f"Ngoài danh mục nhãn của {ds_key}"
                    else:
                        eval_note = classify_error_reason("in_scope", res, exp_d)

                    detail_rows.append(
                        {
                            "ID": c["id"],
                            "Nhom_Cau": c["category"],
                            "Dataset": ds_key,
                            "Model": mk,
                            "Cau_Hoi": c["text"],
                            "Benh_Ky_Vong_EN": exp_d or "(Không có / Nên từ chối)",
                            "Co_Trong_Nhan_Dataset": "Có" if in_ds_scope else "Không",
                            "Trieu_Chung_Trich_Xuat": ", ".join(res["vi_matches"] or res["matched_tabular_features"]),
                            "Trang_Thai": res["status"],
                            "Ly_Do": res["reason"],
                            "Top1_Du_Doan": top1_d,
                            "Top1_Conf_Pct": top1_conf,
                            "Top3_Du_Doan": top3_str,
                            "Ket_Qua_Danh_Gia": eval_note,
                        }
                    )

            acc = accuracy_score(y_true, y_pred) if y_true else 0.0
            mf1 = f1_score(y_true, y_pred, average="macro", zero_division=0) if y_true else 0.0
            top3 = sum(top3_hits) / len(top3_hits) if top3_hits else 0.0
            summary_rows.append(
                {
                    "Dataset": ds_key,
                    "Model": mk,
                    "So_Cau_Co_Nhan_Thuoc_Dataset": len(y_true),
                    "Top1_Acc_Pct": round(acc * 100.0, 2),
                    "Top3_Acc_Pct": round(top3 * 100.0, 2),
                    "Macro_F1": round(mf1, 4),
                    "Tu_Choi_Dung_OutOfScope_Pct": round((should_reject_hit / max(1, should_reject_total)) * 100.0, 2),
                    "Tu_Choi_Nham_InScope_Pct": round((in_scope_rejected / max(1, in_scope_eval_total)) * 100.0, 2),
                    "Ty_Le_Trich_Xuat_Duoc_TC_Pct": round((extracted_nonempty / len(cases)) * 100.0, 2),
                }
            )

    return pd.DataFrame(summary_rows), pd.DataFrame(detail_rows)


def evaluate_vimedical_external(
    bundles: Dict[Tuple[str, str], Dict[str, Any]],
    in_scope_df: pd.DataFrame,
    oos_df: pd.DataFrame,
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Đánh giá đủ 15 tổ hợp trên bộ dữ liệu ngoài PB3002/ViMedical_Disease."""
    summary_rows = []
    detail_rows = []
    error_breakdown_rows = []

    for ds_key in DATASETS:
        ref_bundle = bundles[(ds_key, BEST_MODEL_BY_DS[ds_key])]
        classes_lower = {str(c).lower() for c in ref_bundle["label_encoder"].classes_}
        ds_in_df = in_scope_df[in_scope_df["expected_en"].isin(classes_lower)].copy().reset_index(drop=True)

        for mk in MODELS:
            bundle = bundles[(ds_key, mk)]
            y_true, y_pred, top3_hits = [], [], []
            accepted_top1_hits, accepted_top3_hits = 0, 0
            accepted_count = 0
            reject_reasons = Counter()
            err_types = Counter()
            has_extracted = 0

            for idx, row in ds_in_df.iterrows():
                res = predict_top_k(bundle, row["Question"], top_k=3)
                preds = [p["disease"].lower() for p in res["predictions"]]
                exp_en = row["expected_en"]
                rejected = res["status"] == "rejected"

                if res["vi_matches"] or res["matched_tabular_features"] or res.get("nmt_english_text"):
                    has_extracted += 1

                y_true.append(exp_en)
                if rejected:
                    reject_reasons[res["reason"]] += 1
                    y_pred.append("__rejected__")
                    top3_hits.append(0)
                else:
                    accepted_count += 1
                    top1_ok = bool(preds and preds[0] == exp_en)
                    top3_ok = exp_en in preds[:3]
                    y_pred.append(preds[0] if preds else "__empty__")
                    top3_hits.append(1 if top3_ok else 0)
                    if top1_ok:
                        accepted_top1_hits += 1
                    if top3_ok:
                        accepted_top3_hits += 1

                err_cls = classify_error_reason("in_scope", res, exp_en)
                err_types[err_cls] += 1

                if mk == BEST_MODEL_BY_DS[ds_key]:
                    top1_d = preds[0] if preds else ""
                    top1_conf = res["predictions"][0]["confidence"] if res["predictions"] else None
                    top3_str = " | ".join(f"{p['disease']} ({p['confidence']}%)" for p in res["predictions"])
                    detail_rows.append(
                        {
                            "Dataset": ds_key,
                            "Model": mk,
                            "Pham_Vi": "In-Scope",
                            "Benh_Goc_VN": row["Disease"],
                            "Nhan_Chuan_EN": exp_en,
                            "Cau_Hoi_ViMedical": row["Question"],
                            "Trieu_Chung_Trich_Xuat": ", ".join(res["vi_matches"] or res["matched_tabular_features"]),
                            "Trang_Thai": res["status"],
                            "Ly_Do": res["reason"],
                            "Top1_Du_Doan": top1_d,
                            "Top1_Conf_Pct": top1_conf,
                            "Top3_Du_Doan": top3_str,
                            "Dung_Top1": "Đúng" if (not rejected and preds and preds[0] == exp_en) else "Sai",
                            "Dung_Top3": "Đúng" if (not rejected and exp_en in preds[:3]) else "Sai",
                            "Phan_Loai_Loi": err_cls,
                        }
                    )

            # Đánh giá thêm 100 câu Out-of-Scope
            oos_rejected = 0
            oos_false_positive = 0
            for _, row in oos_df.iterrows():
                res = predict_top_k(bundle, row["Question"], top_k=3)
                preds = [p["disease"].lower() for p in res["predictions"]]
                if res["status"] == "rejected":
                    oos_rejected += 1
                else:
                    oos_false_positive += 1
                if mk == BEST_MODEL_BY_DS[ds_key]:
                    err_cls = classify_error_reason("out_of_scope", res, "")
                    top1_d = preds[0] if preds else ""
                    top1_conf = res["predictions"][0]["confidence"] if res["predictions"] else None
                    top3_str = " | ".join(f"{p['disease']} ({p['confidence']}%)" for p in res["predictions"])
                    detail_rows.append(
                        {
                            "Dataset": ds_key,
                            "Model": mk,
                            "Pham_Vi": "Out-of-Scope",
                            "Benh_Goc_VN": row["Disease"],
                            "Nhan_Chuan_EN": "(Ngoài danh mục bệnh)",
                            "Cau_Hoi_ViMedical": row["Question"],
                            "Trieu_Chung_Trich_Xuat": ", ".join(res["vi_matches"] or res["matched_tabular_features"]),
                            "Trang_Thai": res["status"],
                            "Ly_Do": res["reason"],
                            "Top1_Du_Doan": top1_d,
                            "Top1_Conf_Pct": top1_conf,
                            "Top3_Du_Doan": top3_str,
                            "Dung_Top1": "Đúng" if res["status"] == "rejected" else "Sai",
                            "Dung_Top3": "Đúng" if res["status"] == "rejected" else "Sai",
                            "Phan_Loai_Loi": err_cls,
                        }
                    )

            n_in = len(ds_in_df)
            n_oos = len(oos_df)
            acc_all = accuracy_score(y_true, y_pred) if y_true else 0.0
            mf1_all = f1_score(y_true, y_pred, average="macro", zero_division=0) if y_true else 0.0
            top3_all = sum(top3_hits) / max(1, n_in)

            summary_rows.append(
                {
                    "Dataset": ds_key,
                    "Model": mk,
                    "So_Benh_Khop": ds_in_df["expected_en"].nunique(),
                    "So_Mau_InScope": n_in,
                    "Ty_Le_Nhan_Dien_Duoc_Trieu_Chung_Pct": round((has_extracted / max(1, n_in)) * 100.0, 2),
                    "Ty_Le_Bi_Tu_Choi_Nham_InScope_Pct": round(((n_in - accepted_count) / max(1, n_in)) * 100.0, 2),
                    "Tu_Choi_Do_GeneralInfo_Pct": round((reject_reasons["general_info_query"] / max(1, n_in)) * 100.0, 2),
                    "Tu_Choi_Do_NoSymptom_Pct": round((reject_reasons["no_symptom_detected"] / max(1, n_in)) * 100.0, 2),
                    "Tu_Choi_Do_OODLowConf_Pct": round((reject_reasons["out_of_scope_low_confidence"] / max(1, n_in)) * 100.0, 2),
                    "Tu_Choi_Do_ZeroTrainFeat_Pct": round((reject_reasons["unsupported_zero_train_features"] / max(1, n_in)) * 100.0, 2),
                    "Top1_Acc_Toan_Bo_Pct": round(acc_all * 100.0, 2),
                    "Top3_Acc_Toan_Bo_Pct": round(top3_all * 100.0, 2),
                    "Macro_F1_Toan_Bo": round(mf1_all, 4),
                    "Top1_Acc_Khi_Duoc_Du_Doan_Pct": round((accepted_top1_hits / max(1, accepted_count)) * 100.0, 2),
                    "Top3_Acc_Khi_Duoc_Du_Doan_Pct": round((accepted_top3_hits / max(1, accepted_count)) * 100.0, 2),
                    "OOS_Tu_Choi_Dung_Pct": round((oos_rejected / max(1, n_oos)) * 100.0, 2),
                    "OOS_Gan_Nham_Benh_Pct": round((oos_false_positive / max(1, n_oos)) * 100.0, 2),
                }
            )

            for err_label, cnt in err_types.most_common():
                error_breakdown_rows.append(
                    {
                        "Dataset": ds_key,
                        "Model": mk,
                        "Phan_Loai_Ket_Qua": err_label,
                        "So_Luong_Mau": cnt,
                        "Ty_Le_Pct": round((cnt / max(1, n_in)) * 100.0, 2),
                    }
                )

    return pd.DataFrame(summary_rows), pd.DataFrame(detail_rows), pd.DataFrame(error_breakdown_rows)


def style_worksheet(ws: openpyxl.worksheet.worksheet.Worksheet, freeze_cell: str = "A2") -> None:
    """Định dạng bảng Excel gọn, dễ đọc, căn cột tự động."""
    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    body_font = Font(name="Calibri", size=10.5)
    alt_fill = PatternFill(start_color="F5F8FC", end_color="F5F8FC", fill_type="solid")

    ws.freeze_panes = freeze_cell
    ws.auto_filter.ref = ws.dimensions

    for col_idx, cell in enumerate(ws[1], start=1):
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    for row_idx in range(2, ws.max_row + 1):
        for cell in ws[row_idx]:
            cell.font = body_font
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            if row_idx % 2 == 0:
                cell.fill = alt_fill

    for col_idx in range(1, ws.max_column + 1):
        col_letter = get_column_letter(col_idx)
        max_len = 0
        for row_idx in range(1, min(ws.max_row + 1, 200)):
            val = ws.cell(row=row_idx, column=col_idx).value
            s = str(val) if val is not None else ""
            max_len = max(max_len, min(len(s), 55))
        ws.column_dimensions[col_letter].width = max(13, min(max_len + 4, 58))


def main() -> None:
    in_scope_df, oos_df = prepare_external_dataset()

    bundles: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for ds_key in DATASETS:
        for mk in MODELS:
            b = load_model_bundle(ds_key, mk)
            if b is None:
                raise RuntimeError(f"Thiếu bundle {ds_key}/{mk}")
            bundles[(ds_key, mk)] = b

    df_internal_ml = load_experiment_metrics()
    df_internal_ml = df_internal_ml[df_internal_ml["model"] != "dummy_baseline"].copy()

    qa_summary_df, qa_detail_df = evaluate_qa_internal(bundles)
    vm_summary_df, vm_detail_df, vm_error_df = evaluate_vimedical_external(bundles, in_scope_df, oos_df)

    # Sheet 1: Tổng quan hợp nhất 3 tầng đánh giá cho cả 15 tổ hợp
    overview_df = df_internal_ml[
        ["dataset", "model", "test_macro_f1", "test_accuracy", "test_top3_accuracy", "test_ece_10bins"]
    ].rename(
        columns={
            "dataset": "Dataset",
            "model": "Model",
            "test_macro_f1": "Test_NoiBo_MacroF1",
            "test_accuracy": "Test_NoiBo_Acc",
            "test_top3_accuracy": "Test_NoiBo_Top3",
            "test_ece_10bins": "Test_NoiBo_ECE",
        }
    )
    overview_df["Test_NoiBo_Acc_Pct"] = (overview_df["Test_NoiBo_Acc"] * 100.0).round(2)
    overview_df["Test_NoiBo_Top3_Pct"] = (overview_df["Test_NoiBo_Top3"] * 100.0).round(2)

    overview_df = overview_df.merge(
        qa_summary_df[["Dataset", "Model", "Top1_Acc_Pct", "Top3_Acc_Pct", "Tu_Choi_Nham_InScope_Pct"]].rename(
            columns={
                "Top1_Acc_Pct": "QA_VN_Top1_Pct",
                "Top3_Acc_Pct": "QA_VN_Top3_Pct",
                "Tu_Choi_Nham_InScope_Pct": "QA_VN_TuChoiNham_Pct",
            }
        ),
        on=["Dataset", "Model"],
    ).merge(
        vm_summary_df[
            [
                "Dataset",
                "Model",
                "So_Mau_InScope",
                "Ty_Le_Bi_Tu_Choi_Nham_InScope_Pct",
                "Top1_Acc_Toan_Bo_Pct",
                "Top3_Acc_Toan_Bo_Pct",
                "Top1_Acc_Khi_Duoc_Du_Doan_Pct",
                "Top3_Acc_Khi_Duoc_Du_Doan_Pct",
                "OOS_Gan_Nham_Benh_Pct",
            ]
        ].rename(
            columns={
                "So_Mau_InScope": "ViMed_SoMau_InScope",
                "Ty_Le_Bi_Tu_Choi_Nham_InScope_Pct": "ViMed_TuChoiNham_Pct",
                "Top1_Acc_Toan_Bo_Pct": "ViMed_Top1_ToanBo_Pct",
                "Top3_Acc_Toan_Bo_Pct": "ViMed_Top3_ToanBo_Pct",
                "Top1_Acc_Khi_Duoc_Du_Doan_Pct": "ViMed_Top1_KhiDuDoan_Pct",
                "Top3_Acc_Khi_Duoc_Du_Doan_Pct": "ViMed_Top3_KhiDuDoan_Pct",
                "OOS_Gan_Nham_Benh_Pct": "ViMed_OOS_GanNhamBenh_Pct",
            }
        ),
        on=["Dataset", "Model"],
    )

    overview_df = overview_df[
        [
            "Dataset",
            "Model",
            "Test_NoiBo_MacroF1",
            "Test_NoiBo_Acc_Pct",
            "Test_NoiBo_Top3_Pct",
            "Test_NoiBo_ECE",
            "QA_VN_Top1_Pct",
            "QA_VN_Top3_Pct",
            "QA_VN_TuChoiNham_Pct",
            "ViMed_SoMau_InScope",
            "ViMed_TuChoiNham_Pct",
            "ViMed_Top1_ToanBo_Pct",
            "ViMed_Top3_ToanBo_Pct",
            "ViMed_Top1_KhiDuDoan_Pct",
            "ViMed_Top3_KhiDuDoan_Pct",
            "ViMed_OOS_GanNhamBenh_Pct",
        ]
    ]

    out_xlsx = RESULT_DIR / "bao_cao_danh_gia_he_thong.xlsx"
    with pd.ExcelWriter(out_xlsx, engine="openpyxl") as writer:
        overview_df.to_excel(writer, sheet_name="Tong_Quan_15_To_Hop", index=False)
        vm_summary_df.to_excel(writer, sheet_name="Ket_Qua_ViMedical_15", index=False)
        qa_summary_df.to_excel(writer, sheet_name="Ket_Qua_QA_VN_15", index=False)
        vm_error_df.to_excel(writer, sheet_name="Phan_Loai_Loi_ViMedical", index=False)
        vm_detail_df.to_excel(writer, sheet_name="Chi_Tiet_ViMedical", index=False)
        qa_detail_df.to_excel(writer, sheet_name="Chi_Tiet_QA_VN", index=False)

    wb = openpyxl.load_workbook(out_xlsx)
    for sheet_name in wb.sheetnames:
        style_worksheet(wb[sheet_name])
    wb.save(out_xlsx)

    print("=== ĐÃ XUẤT BÁO CÁO EXCEL:", out_xlsx)
    print(overview_df.to_string(index=False))


if __name__ == "__main__":
    main()
