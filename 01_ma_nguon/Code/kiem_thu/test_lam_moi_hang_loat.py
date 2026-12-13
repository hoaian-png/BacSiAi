"""Kiểm tra nút làm mới không giữ lại đầu vào và kết quả lần trước."""

import sys
import io
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ung_dung import khu_vuc_hang_loat


def _app():
    return AppTest.from_string('''
from ung_dung.khu_vuc_hang_loat import render_khu_vuc_hang_loat
render_khu_vuc_hang_loat("symptom2disease", "naive_bayes", {"feature_cols": []})
''').run()


def test_reset_clears_text_and_results(monkeypatch):
    monkeypatch.setattr(khu_vuc_hang_loat, "_predict_text_lines",
                        lambda bundle, lines: pd.DataFrame({"text": lines}))
    at = _app()
    at.text_area[0].set_value("Mô tả cho lần thử trước").run()
    next(b for b in at.button if b.label == "Chạy dự đoán").click().run()
    assert "batch_result_payload" in at.session_state
    at.button(key="btn_reset_batch").click().run()
    assert not at.exception
    assert at.text_area[0].value == ""
    assert "batch_result_payload" not in at.session_state
    assert next(b for b in at.button if b.label == "Chạy dự đoán").disabled


def test_reset_recreates_csv_uploader_and_preserves_mode():
    at = _app()
    at.radio[0].set_value("Tải tệp CSV").run()
    assert at.get("file_uploader")[0].key == "batch_upload_0"
    at.button(key="btn_reset_batch").click().run()
    assert not at.exception
    assert at.radio[0].value == "Tải tệp CSV"
    assert at.get("file_uploader")[0].key == "batch_upload_1"


@pytest.mark.parametrize("dataset", ["symptom2disease", "disease_symptom_extensive"])
def test_csv_upload_predicts_and_preserves_rejected_rows(monkeypatch, dataset):
    from ung_dung.bo_nap_tai_nguyen import load_model_bundle

    bundle = load_model_bundle(dataset, "logistic_regression")
    if bundle["dataset_type"] == "text":
        frame = pd.DataFrame({"text": ["Tôi bị sốt cao và đau đầu.", "hello"]})
    else:
        frame = pd.DataFrame(0, index=range(2), columns=bundle["feature_cols"])
        frame.loc[0, "cough"] = 1
        zero_feature = bundle["zero_train_feature_cols"][0]
        frame.loc[1, zero_feature] = 1
    csv_text = frame.to_csv(index=False)
    monkeypatch.setattr(khu_vuc_hang_loat.st, "file_uploader",
                        lambda *args, **kwargs: io.StringIO(csv_text))
    at = AppTest.from_string(f'''
from ung_dung.bo_nap_tai_nguyen import load_model_bundle
from ung_dung.khu_vuc_hang_loat import render_khu_vuc_hang_loat
bundle = load_model_bundle({dataset!r}, "logistic_regression")
render_khu_vuc_hang_loat({dataset!r}, "logistic_regression", bundle)
''', default_timeout=30).run()
    at.radio[0].set_value("Tải tệp CSV").run()
    next(b for b in at.button if b.label == "Chạy dự đoán").click().run()
    assert not at.exception
    assert not at.error
    result = at.session_state["batch_result_payload"]["df"]
    assert result["status"].tolist() == ["ok", "rejected"]
    assert result["benh_du_doan"].tolist() == result["predicted_disease"].tolist()
    assert result.loc[0, "benh_du_doan"]
    assert result.loc[1, "benh_du_doan"] == ""
