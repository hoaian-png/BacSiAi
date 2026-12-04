"""Kiểm tra nút làm mới không giữ lại đầu vào và kết quả lần trước."""

import sys
from pathlib import Path

import pandas as pd
from streamlit.testing.v1 import AppTest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "01_ma_nguon"))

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
