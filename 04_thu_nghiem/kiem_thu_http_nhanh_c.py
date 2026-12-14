import argparse
import csv
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import uuid
from pathlib import Path

ROOT = Path.cwd()
original_results = ROOT / "09_ket_qua/nghiem_thu_nhanh_c_20261214"
parser = argparse.ArgumentParser()
parser.add_argument("suite", choices=("50", "200"))
parser.add_argument("phase")
parser.add_argument("model", nargs="?", default="random_forest")
parser.add_argument("--output-dir", type=Path, default=original_results)
parser.add_argument("--candidate-bundle", type=Path)
args = parser.parse_args()
if args.candidate_bundle and (args.candidate_bundle.stem != args.model or not args.candidate_bundle.is_file()):
    parser.error("Tên file bundle thử nghiệm phải khớp khóa mô hình của nhánh C.")
OUT = args.output_dir
OUT.mkdir(exist_ok=True)
MODELS = {"A": ("symptom2disease", "linear_svc"), "B": ("symptom_to_diagnosis", "logistic_regression"),
          "C": ("disease_symptom_extensive", args.model)}
suite, phase = args.suite, args.phase
if args.candidate_bundle:
    candidate_digest = hashlib.sha256(args.candidate_bundle.read_bytes()).hexdigest()
cases = []
if suite == "200":
    with (original_results / "bo_200_cau.csv").open(encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            cases.append((row["id"], "C", row["group"], row["question"], row["expected"]))
    assert len(cases) == 200
else:
    for line in (ROOT / "09_ket_qua/bo_50_cau_hoi_kiem_thu_ba_dataset.md").read_text(encoding="utf8").splitlines():
        if not re.match(r"^\|\s*\d{2}\s*\|", line):
            continue
        _, ident, question, labels, scope, *_ = map(str.strip, line.split("|"))
        names = re.findall(r"\x60([^\x60]+)\x60(?: \(([ABC])\))?", labels)
        for code in MODELS:
            if code not in scope and ident not in ("49", "50"):
                continue
            label = next((name for name, ds in names if ds == code), names[0][0] if names and not names[0][1] else "")
            if label or ident in ("49", "50"):
                cases.append((ident, code, code, question, label))
assert len(set((c[0], c[1]) for c in cases)) == len(cases)
with socket.socket() as sock:
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
url = f"http://127.0.0.1:{port}"
env = os.environ | {"PYTHONPATH": str(ROOT / "01_ma_nguon/Code"), "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"}


def post_chat(question, dataset, model, session):
    payload = dict(message=question, dataset_key=dataset, model_key=model, session_id=session, use_ensemble=False)
    request = urllib.request.Request(url + "/api/chat", data=json.dumps(payload).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(request, timeout=120) as resp:
        structured = json.load(resp)["assistant_message"]["structured"]
    assert structured["dataset_key"] == dataset and structured["model_key"] == model
    return structured


launch = """import sys
from pathlib import Path
import joblib
import uvicorn
from ung_dung import bo_nap_tai_nguyen as loader
loader.CHAT_HISTORY_PATH = Path(sys.argv[2])
if sys.argv[3]:
    path = Path(sys.argv[3])
    default_loader = loader.load_model_bundle
    def load_evaluation_bundle(dataset_key, model_key):
        if (dataset_key, model_key) == ("disease_symptom_extensive", path.stem):
            candidate = joblib.load(path)
            assert candidate["dataset"] == dataset_key and candidate["model_key"] == model_key
            return candidate
        return default_loader(dataset_key, model_key)
    loader.load_model_bundle = load_evaluation_bundle
uvicorn.run('web_local.app_fastapi:app',host='127.0.0.1',port=int(sys.argv[1]),log_level='warning')
"""
with tempfile.TemporaryDirectory() as tmp, (ROOT / "08_nhat_ky_chuong_trinh" / f"nhanh_c_{suite}_{phase}.log").open("w", encoding="utf8") as log:
    candidate = str(args.candidate_bundle.resolve()) if args.candidate_bundle else ""
    server = subprocess.Popen([sys.executable, "-c", launch, str(port), str(Path(tmp) / "history.json"), candidate],
                              env=env, stdout=log, stderr=log)
    try:
        for attempt in range(140):
            if server.poll() is not None:
                raise RuntimeError("Uvicorn stopped")
            try:
                with urllib.request.urlopen(url + "/api/health", timeout=1) as response:
                    assert json.load(response)["offline"]
                break
            except OSError:
                time.sleep(.25)
        else:
            raise RuntimeError("Health timeout")
        rows = []
        for ident, code, group, question, expected in cases:
            dataset, model = MODELS[code]
            sid = uuid.uuid4().hex
            st = post_chat(question, dataset, model, sid)
            labels = [p["disease_en"].casefold() for p in st["predictions"]]
            rejected = st["status"] == "rejected"
            needs_clarification = st["reason"] == "tabular_needs_clarification"
            first_matches = not rejected and labels[:1] == [expected.casefold()]
            rows.append(dict(id=ident, branch=code, group=group, session_id=sid, question=question, expected=expected,
                             model=model, status=st["status"], reason=st["reason"], predictions=st["predictions"],
                             top1=(first_matches and not needs_clarification) if expected else rejected,
                             ranked_top1=first_matches if expected else None,
                             top3=(not rejected and expected.casefold() in labels[:3]) if expected else None,
                             features=st.get("matched_tabular_features", []),
                             questions=st.get("clarifying_questions", [])))
            if code == "C" and args.candidate_bundle:
                rows[-1]["candidate_sha256"] = candidate_digest
            if len(rows) % 25 == 0:
                print(len(rows), flush=True)
        (OUT / f"http_{suite}_{phase}.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf8")
        if suite == "200" and phase == "after":
            dataset, model = MODELS["C"]
            sid = uuid.uuid4().hex
            initial = post_chat("Hôm nay tôi đi tiểu buốt.", dataset, model, sid)
            answer = post_chat("Có.", dataset, model, sid)
            assert initial["reason"] == "tabular_needs_clarification" and len(initial["clarifying_questions"]) == 1
            assert initial["matched_tabular_features"] == ["painful urination"]
            assert {"painful urination", "blood in urine"} <= set(answer["matched_tabular_features"])
            (OUT / "http_hoi_lam_ro.json").write_text(json.dumps(
                {"session_id": sid, "initial": initial, "answer": answer}, indent=2, ensure_ascii=False
            ) + "\n", encoding="utf8")
        print({b: (sum(r["top1"] for r in rows if r["branch"] == b), sum(r["branch"] == b for r in rows)) for b in MODELS}, flush=True)
    finally:
        server.terminate()
        server.wait(timeout=15)
