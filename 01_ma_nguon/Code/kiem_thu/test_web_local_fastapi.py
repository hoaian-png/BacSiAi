"""Kiểm thử API cho ứng dụng Web Local FastAPI (100% Offline)."""

from __future__ import annotations

import io
import sys
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

SRC_ROOT = Path(__file__).resolve().parents[1]
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from ung_dung.bo_nap_tai_nguyen import load_chat_history, load_model_bundle, save_chat_history  # noqa: E402
from web_local.app_fastapi import app  # noqa: E402


@pytest.fixture()
def client():
    old_history = load_chat_history()
    try:
        yield TestClient(app)
    finally:
        save_chat_history(old_history)


def test_web_local_static_and_config(client: TestClient) -> None:
    res_index = client.get("/")
    assert res_index.status_code == 200
    assert "Bác Sĩ AI" in res_index.text

    res_health = client.get("/api/health")
    assert res_health.status_code == 200
    assert res_health.json() == {"status": "ok", "offline": True}

    res_cfg = client.get("/api/config")
    assert res_cfg.status_code == 200
    cfg = res_cfg.json()
    assert len(cfg["datasets"]) == 3
    assert len(cfg["models"]) == 5


def test_web_local_experiments_and_image(client: TestClient) -> None:
    res_exp = client.get("/api/experiments")
    assert res_exp.status_code == 200
    payload = res_exp.json()
    assert len(payload["metrics"]) == 18
    assert len(payload["dataset_stats"]) == 3

    res_img = client.get(
        "/api/experiments/image/confusion_matrix/symptom2disease?model_key=naive_bayes"
    )
    assert res_img.status_code == 200
    assert res_img.headers["content-type"].startswith("image/png")


def test_web_local_chat_and_batch_flow(client: TestClient) -> None:
    sid = "pytest_session_local"
    res_new = client.post("/api/chat/new-case", json={"session_id": sid})
    assert res_new.status_code == 200
    assert res_new.json()["dialogue_state"]["active"] is False

    res_chat = client.post(
        "/api/chat",
        json={
            "message": "Tôi bị sốt cao, đau đầu, đau hốc mắt và phát ban",
            "dataset_key": "symptom2disease",
            "model_key": "naive_bayes",
            "use_ensemble": False,
            "session_id": sid,
        },
    )
    assert res_chat.status_code == 200
    chat_data = res_chat.json()
    assert chat_data["assistant_message"]["structured"]["status"] == "ok"
    assert len(chat_data["assistant_message"]["structured"]["predictions"]) >= 1
    assert chat_data["dialogue_state"]["active"] is True

    res_batch = client.post(
        "/api/batch/text",
        json={
            "dataset_key": "symptom2disease",
            "model_key": "logistic_regression",
            "lines": [
                "Tôi bị sốt cao và đau hốc mắt",
                "hello",
            ],
        },
    )
    assert res_batch.status_code == 200
    bdata = res_batch.json()
    assert bdata["total"] == 2
    assert bdata["ok_count"] == 1
    assert bdata["rejected_count"] == 1

    bundle = load_model_bundle("symptom2disease", "logistic_regression")
    assert bundle is not None
    df_csv = pd.DataFrame({"text": ["Tôi bị sốt cao và đau đầu", "hello"]})
    csv_buf = io.BytesIO(df_csv.to_csv(index=False).encode("utf-8"))
    res_csv = client.post(
        "/api/batch/csv",
        data={"dataset_key": "symptom2disease", "model_key": "logistic_regression"},
        files={"file": ("test.csv", csv_buf, "text/csv")},
    )
    assert res_csv.status_code == 200
    assert res_csv.json()["ok_count"] == 1
    assert res_csv.json()["rejected_count"] == 1
