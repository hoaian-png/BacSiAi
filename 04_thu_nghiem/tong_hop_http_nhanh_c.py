import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

root = Path("09_ket_qua/nghiem_thu_nhanh_c_20261214")
def read(name):
    return json.loads((root / name).read_text(encoding="utf8"))

before = read("http_200_before.json")
after = read("http_200_after.json")
expected = list(csv.DictReader((root / "bo_200_cau.csv").open(encoding="utf8")))
for rows in (before, after):
    assert len({r["session_id"] for r in rows}) == 200
    assert [tuple(r[key] for key in ("id", "question", "expected", "group")) for r in rows] == [
        tuple(r[key] for key in ("id", "question", "expected", "group")) for r in expected
    ]
assert not any(p["disease_en"].casefold() == p["disease_vi"].casefold() for r in after for p in r["predictions"])
def stats(rows):
    clinical = [r for r in rows if r["expected"]]
    controls = [r for r in rows if not r["expected"]]
    top1 = sum(r["top1"] for r in clinical)
    return {
        "n": len(rows), "correct": sum(r["top1"] for r in rows), "scope_n": len(clinical),
        "top1": top1, "top1_wrong": len(clinical) - top1, "top3": sum(r["top3"] for r in clinical),
        "rejected_in_scope": sum(r["status"] == "rejected" for r in clinical),
        "clarification_in_scope": sum(r["reason"] == "tabular_needs_clarification" for r in clinical),
        "wrong_prediction": sum(not r["top1"] and r["status"] != "rejected"
                                and r["reason"] != "tabular_needs_clarification" for r in clinical),
        "ranked_top1": sum(r.get("ranked_top1", r["top1"]) is True for r in clinical),
        "control_n": len(controls), "control_correct": sum(r["top1"] for r in controls),
    }
case_groups = list(dict.fromkeys(r["group"] for r in after if r["expected"]))
summary = {
    "case_sha256": hashlib.sha256((root / "bo_200_cau.csv").read_bytes()).hexdigest(),
    "before": stats(before), "after": stats(after),
    "by_group": {group: stats([r for r in after if r["group"] == group]) for group in case_groups},
    "refusal_reasons": dict(Counter(r["reason"] for r in after if not r["expected"])),
}
regression_before = read("http_50_before.json")
regression_after = read("http_50_after.json")
summary["regression"] = {}
for branch in ["A", "B"]:
    key = lambda r: (r["id"], r["expected"], r["question"])
    baseline = {key(r): r for r in regression_before if r["branch"] == branch}
    updated = {key(r): r for r in regression_after if r["branch"] == branch}
    assert baseline.keys() == updated.keys()
    loses = [r["id"] for k, r in baseline.items() if r["top1"] and not updated[k]["top1"]]
    assert not loses, loses
    summary["regression"][branch] = {
        "n": len(baseline), "before": sum(r["top1"] for r in baseline.values()),
        "after": sum(r["top1"] for r in updated.values()), "regression": loses,
        "top3_before": sum(r["top3"] is True for r in baseline.values()),
        "top3_after": sum(r["top3"] is True for r in updated.values()),
    }
for split, metrics in read("benchmark_sparse.json").items():
    file = Path("02_du_lieu/02_da_xu_ly/nhom_tabular/disease_symptom_extensive") / f"{split}.csv"
    assert hashlib.sha256(file.read_bytes()).hexdigest() == metrics["sha256"]
(root / "tong_hop_http.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
print(json.dumps(summary, ensure_ascii=False, indent=2))
