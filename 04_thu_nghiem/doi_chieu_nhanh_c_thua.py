"""Đối chiếu hai lượt HTTP và kiểm tra nguồn dữ liệu của lần train thưa."""
import csv
import hashlib
import json
from pathlib import Path
import sys

baseline_root = Path("09_ket_qua/nghiem_thu_nhanh_c_thua_20261214")
root = Path(sys.argv[1]) if len(sys.argv) > 1 else baseline_root
run = json.loads((root / "huan_luyen.json").read_text(encoding="utf-8"))
questions = Path("09_ket_qua/nghiem_thu_nhanh_c_20261214/bo_200_cau.csv")
with questions.open(encoding="utf-8-sig") as f:
    expected = list(csv.DictReader(f))
assert len(expected) == 200 and sum(not r["expected"] for r in expected) == 20
for path, digest in run["data_sha256"].items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest, path
assert hashlib.sha256(Path(run["candidate_path"]).read_bytes()).hexdigest() == run["candidate_sha256"]


def load(suite, phase):
    directory = baseline_root if phase == "baseline" else root
    return json.loads((directory / f"http_{suite}_{phase}.json").read_text(encoding="utf-8"))


def summarize(rows):
    clinical = [r for r in rows if r["expected"]]
    return {
        "correct": sum(r["top1"] for r in rows),
        "n": len(rows),
        "top1_in_scope": sum(r["top1"] for r in clinical),
        "ranked_top1_in_scope": sum(r["ranked_top1"] for r in clinical),
        "top3_in_scope": sum(r["top3"] for r in clinical),
        "rejected_in_scope": sum(r["status"] == "rejected" for r in clinical),
        "clarification_in_scope": sum(r["reason"] == "tabular_needs_clarification" for r in clinical),
        "blocked": sum(r["top1"] for r in rows if not r["expected"]),
    }


before = load("200", "baseline")
after = load("200", "after")
fields = ("id", "group", "question", "expected")
for rows in (before, after):
    assert len({r["session_id"] for r in rows}) == len(rows) == 200
    assert [tuple(r[k] for k in fields) for r in rows] == [tuple(r[k] for k in fields) for r in expected]
assert all(r["candidate_sha256"] == run["candidate_sha256"] for r in after)
comparison = {
    "baseline": summarize(before),
    "retrained": summarize(after),
    "wrong_to_right": [a["id"] for b, a in zip(before, after) if not b["top1"] and a["top1"]],
    "right_to_wrong": [a["id"] for b, a in zip(before, after) if b["top1"] and not a["top1"]],
}
assert comparison["baseline"]["blocked"] == comparison["retrained"]["blocked"] == 20
old_regression = load("50", "baseline")
new_regression = load("50", "after")
comparison["text_regression"] = {}
for branch in ("A", "B"):
    old_rows = [r for r in old_regression if r["branch"] == branch]
    new_rows = [r for r in new_regression if r["branch"] == branch]
    assert len(old_rows) == len(new_rows)
    keys = ("id", "expected", "question", "predictions", "reason", "top1", "top3")
    assert all(all(b[k] == a[k] for k in keys) for b, a in zip(old_rows, new_rows)), branch
    comparison["text_regression"][branch] = {"n": len(new_rows), "correct": sum(r["top1"] for r in new_rows)}
(root / "doi_chieu.json").write_text(json.dumps(comparison, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps(comparison, ensure_ascii=False, indent=2))
