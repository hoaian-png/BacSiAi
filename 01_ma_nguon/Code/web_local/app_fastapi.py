"""
Máy chủ Web Local FastAPI cho Hệ thống Bác Sĩ AI (100% Offline).
Chạy bằng:
    uvicorn web_local.app_fastapi:app --host 127.0.0.1 --port 8000
(từ thư mục 01_ma_nguon/Code/)
"""

from __future__ import annotations

import io
import sys
from pathlib import Path
from typing import List

import pandas as pd
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

SRC_DIR = Path(__file__).resolve().parents[1]
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from ung_dung.bo_nap_tai_nguyen import save_chat_history  # noqa: E402
from ung_dung.cau_hinh import DATASETS, MODELS, RESULT_DIR  # noqa: E402
from web_local import service  # noqa: E402

STATIC_DIR = Path(__file__).with_name("static")

app = FastAPI(
    title="Bác Sĩ AI · Web Local",
    description="Ứng dụng Web Local đối chiếu triệu chứng bằng Học máy (100% Offline).",
    version="2.0.0",
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=3000)
    dataset_key: str = "symptom2disease"
    model_key: str = "naive_bayes"
    use_ensemble: bool = False
    session_id: str = "default"


class NewCaseRequest(BaseModel):
    session_id: str = "default"


class BatchTextRequest(BaseModel):
    dataset_key: str = "symptom2disease"
    model_key: str = "naive_bayes"
    lines: List[str]


@app.get("/", include_in_schema=False)
def serve_index() -> FileResponse:
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Không tìm thấy giao diện index.html.")
    return FileResponse(index_path)


@app.get("/api/health")
def health_check() -> dict:
    return {"status": "ok", "offline": True}


@app.get("/api/config")
def get_config() -> dict:
    return service.get_initial_config_payload()


@app.get("/api/history")
def get_history(session_id: str = "default") -> dict:
    return {
        "messages": service.get_formatted_history(),
        "dialogue_state": service.serialize_dialogue_state(service.get_dialogue_state(session_id)),
    }


@app.delete("/api/history")
def clear_history(session_id: str = "default") -> dict:
    save_chat_history([])
    state = service.reset_dialogue_state(session_id)
    return {
        "cleared": True,
        "dialogue_state": service.serialize_dialogue_state(state),
    }


@app.post("/api/chat/new-case")
def start_new_case(req: NewCaseRequest) -> dict:
    state = service.reset_dialogue_state(req.session_id)
    return {"dialogue_state": service.serialize_dialogue_state(state)}


@app.post("/api/chat")
def post_chat(req: ChatRequest) -> dict:
    try:
        return service.handle_chat_turn(
            message=req.message,
            dataset_key=req.dataset_key,
            model_key=req.model_key,
            use_ensemble=req.use_ensemble,
            session_id=req.session_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Lỗi xử lý dự đoán: {exc}") from exc


@app.get("/api/experiments")
def get_experiments() -> dict:
    return service.get_experiments_payload()


@app.get("/api/experiments/image/{kind}/{dataset_key}")
def get_experiment_image(kind: str, dataset_key: str, model_key: str = "") -> FileResponse:
    if dataset_key not in DATASETS:
        raise HTTPException(status_code=404, detail="Bộ dữ liệu không hợp lệ.")
    if kind == "reliability":
        img_path = RESULT_DIR / f"reliability_{dataset_key}.png"
    elif kind == "confusion_matrix":
        if model_key not in MODELS:
            raise HTTPException(status_code=404, detail="Mô hình không hợp lệ.")
        img_path = RESULT_DIR / "confusion_matrix" / f"{dataset_key}_{model_key}.png"
    else:
        raise HTTPException(status_code=404, detail="Loại ảnh không hợp lệ.")

    if not img_path.exists():
        raise HTTPException(status_code=404, detail="Chưa có tệp ảnh đánh giá.")
    return FileResponse(img_path, media_type="image/png")


@app.post("/api/batch/text")
def batch_predict_text(req: BatchTextRequest) -> dict:
    try:
        return service.predict_batch_lines(req.dataset_key, req.model_key, req.lines)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/batch/csv")
async def batch_predict_csv(
    dataset_key: str = Form(...),
    model_key: str = Form(...),
    file: UploadFile = File(...),
) -> JSONResponse:
    if dataset_key not in DATASETS or model_key not in MODELS:
        raise HTTPException(status_code=400, detail="Bộ dữ liệu hoặc mô hình không hợp lệ.")
    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Tệp CSV tải lên đang trống.")
    try:
        df_up = pd.read_csv(io.BytesIO(raw_bytes))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Tệp CSV không hợp lệ: {exc}") from exc

    try:
        payload = service.predict_batch_csv_dataframe(dataset_key, model_key, df_up)
        return JSONResponse(content=payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/batch/sample/{dataset_key}")
def download_sample_csv(dataset_key: str) -> Response:
    csv_bytes = service.get_sample_csv_bytes(dataset_key)
    if csv_bytes is None:
        raise HTTPException(status_code=404, detail="Chưa có dữ liệu mẫu cho bộ này.")
    return Response(
        content=csv_bytes,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="mau_{dataset_key}.csv"'},
    )
