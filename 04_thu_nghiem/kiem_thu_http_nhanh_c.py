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
parser.add_argument("suite", choices=("50", "200", "200multi"))
parser.add_argument("phase")
parser.add_argument("model", nargs="?", default="random_forest")
parser.add_argument("--output-dir", type=Path, default=original_results)
parser.add_argument("--candidate-bundle", type=Path)
parser.add_argument("--rank-profile", type=Path)
args = parser.parse_args()
if args.candidate_bundle and (args.candidate_bundle.stem != args.model or not args.candidate_bundle.is_file()):
    parser.error("Tên file bundle thử nghiệm phải khớp khóa mô hình của nhánh C.")
if args.rank_profile and (args.candidate_bundle or not args.rank_profile.is_file()):
    parser.error("Hồ sơ xếp hạng dùng với bundle chính thức của nhánh C.")
OUT = args.output_dir
OUT.mkdir(exist_ok=True)
MODELS = {"A": ("symptom2disease", "linear_svc"), "B": ("symptom_to_diagnosis", "logistic_regression"),
          "C": ("disease_symptom_extensive", args.model)}
suite, phase = args.suite, args.phase
if args.candidate_bundle:
    candidate_digest = hashlib.sha256(args.candidate_bundle.read_bytes()).hexdigest()
rank_file = args.rank_profile or ROOT / "03_mo_hinh/disease_symptom_extensive/symptom_rank_profiles.npz"
rank_digest = (
    hashlib.sha256(rank_file.read_bytes()).hexdigest()
    if args.model == "naive_bayes" and not args.candidate_bundle and rank_file.is_file() else None
)
chat_file = ROOT / "03_mo_hinh/disease_symptom_extensive/chat/chat_sparse.joblib"
chat_digest = hashlib.sha256(chat_file.read_bytes()).hexdigest() if chat_file.is_file() and not args.candidate_bundle else None
cases = []
if suite in ("200", "200multi"):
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
if suite == "200multi":
    sys.path.insert(0, str(ROOT / "01_ma_nguon/Code"))
    from ung_dung.bo_tra_loi_chatbot import text_to_tabular_vector
    metadata = json.loads((ROOT / "03_mo_hinh/disease_symptom_extensive/feature_scope_metadata.json").read_text("utf-8"))
    profile_path = ROOT / "03_mo_hinh/disease_symptom_extensive/clarification_profiles.json"
    oracle_profiles = json.loads(profile_path.read_text("utf-8"))["profiles"]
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


def simulated_answer(structured, expected):
    profile = oracle_profiles[expected]
    choices = []
    for index, item in enumerate(structured.get("clarification_items", []), 1):
        if item["kind"] != "yes_no":
            continue
        feature = item.get("feature")
        if feature:
            columns = [feature]
        else:
            _, columns = text_to_tabular_vector(item["yes_clause"], metadata["supported_feature_cols"], nmt_en_text="")
        if columns:
            present = any(profile.get(column, 0) >= .15 for column in columns)
            choices.append(f"{index}: {'có' if present else 'không'}")
    return ", ".join(choices)


launch = """import sys
from pathlib import Path
import joblib
import uvicorn
from ung_dung import bo_nap_tai_nguyen as loader
loader.CHAT_HISTORY_PATH = Path(sys.argv[2])
if sys.argv[4]:
    from ung_dung import xep_hang_trieu_chung as ranking
    ranking.PROFILE_PATH = Path(sys.argv[4])
if sys.argv[3]:
    from ung_dung import mo_hinh_chat_bang
    mo_hinh_chat_bang.load_chat_model = lambda: None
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
    rank_profile = str(args.rank_profile.resolve()) if args.rank_profile else ""
    server = subprocess.Popen([sys.executable, "-c", launch, str(port), str(Path(tmp) / "history.json"), candidate, rank_profile],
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
            followups = []
            if suite == "200multi" and expected:
                for _ in range(2):
                    if st["reason"] != "tabular_needs_clarification":
                        break
                    answer = simulated_answer(st, expected)
                    if not answer:
                        break
                    followups.append({"question_items": st["clarification_items"], "answer": answer})
                    st = post_chat(answer, dataset, model, sid)
                    followups[-1]["result"] = st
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
            if code == "C" and rank_digest:
                rows[-1]["rank_profile_sha256"] = rank_digest
            if code == "C" and chat_digest:
                rows[-1]["chat_bundle_sha256"] = chat_digest
            if suite == "200multi":
                rows[-1]["followups"] = followups
            if len(rows) % 25 == 0:
                print(len(rows), flush=True)
        (OUT / f"http_{suite}_{phase}.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf8")
        if suite == "200" and phase == "after":
            dataset, model = MODELS["C"]
            sid = uuid.uuid4().hex
            initial = post_chat("Hôm nay tôi đi tiểu buốt.", dataset, model, sid)
            answer = post_chat("Có.", dataset, model, sid)
            assert initial["reason"] == "tabular_needs_clarification" and initial["clarifying_questions"]
            assert initial["matched_tabular_features"] == ["painful urination"]
            assert {"painful urination", "blood in urine"} <= set(answer["matched_tabular_features"])
            (OUT / "http_hoi_lam_ro.json").write_text(json.dumps(
                {"session_id": sid, "initial": initial, "answer": answer}, indent=2, ensure_ascii=False
            ) + "\n", encoding="utf8")
        print({b: (sum(r["top1"] for r in rows if r["branch"] == b), sum(r["branch"] == b for r in rows)) for b in MODELS}, flush=True)
    finally:
        server.terminate()
        server.wait(timeout=15)
