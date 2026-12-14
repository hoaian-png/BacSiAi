"""Tổng hợp nghiệm thu một lượt và đa lượt của nhánh C."""
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

RESULT = Path("09_ket_qua")
OUT = RESULT / "nghiem_thu_nhanh_c_da_luot_20261214"
CASES = RESULT / "nghiem_thu_nhanh_c_20261214/bo_200_cau.csv"
DATA = Path("02_du_lieu/02_da_xu_ly/nhom_tabular/disease_symptom_extensive")


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def summarize(rows):
    medical = [r for r in rows if r["expected"]]
    controls = [r for r in rows if not r["expected"]]
    success = sum(r["top1"] for r in rows)
    return {
        "n": len(rows), "correct": success, "wrong": len(rows) - success,
        "top1_in_scope": sum(r["top1"] for r in medical), "top3_in_scope": sum(r["top3"] for r in medical),
        "top1_ranked_in_scope": sum(r["ranked_top1"] for r in medical),
        "clarification": sum(r["reason"] == "tabular_needs_clarification" for r in medical),
        "false_reject": sum(r["status"] == "rejected" for r in medical),
        "blocked": sum(r["top1"] for r in controls),
    }


def main():
    with CASES.open(encoding="utf-8-sig") as file:
        cases = list(csv.DictReader(file))
    keys = ("id", "question", "group", "expected")
    signature = [tuple(r[k] for k in keys) for r in cases]
    old_worktree_report = RESULT / "nghiem_thu_nhanh_c_anh_xa_20261214/http_200_after.json"
    runs = {
        "baseline_6fa943c": load(old_worktree_report),
        "one_turn": load(OUT / "http_200_after.json"),
        "multi_turn": load(OUT / "http_200multi_after.json"),
    }
    for rows in runs.values():
        assert [tuple(r[k] for k in keys) for r in rows] == signature
        assert len({r["session_id"] for r in rows}) == 200
    summary = {key: summarize(rows) for key, rows in runs.items()}
    assert summary["baseline_6fa943c"]["correct"] == 30
    for name in ("one_turn", "multi_turn"):
        assert summary[name]["blocked"] == 20 and summary[name]["false_reject"] == 0
        assert all(len(r["features"]) >= 4 for r in runs[name] if r["expected"] and r["reason"] == "ok")
    dental = [r for r in runs["one_turn"] if r["expected"] == "dental caries"]
    assert dental and all(r["status"] != "rejected" and "toothache" in r["features"] for r in dental)
    summary["dental_queries_matched"] = len(dental)
    summary["groups"] = {
        group: {phase: summarize([row for row in runs[phase] if row["group"] == group])
                for phase in runs}
        for group in dict.fromkeys(case["group"] for case in cases) if group != "Từ chối"
    }
    followups = Counter(len(r["followups"]) for r in runs["multi_turn"] if r["expected"])
    assert not any(r["followups"] for r in runs["multi_turn"] if not r["expected"])
    assert max(followups) <= 2
    summary["followups_in_scope"] = dict(followups)
    baseline_ab = load(RESULT / "nghiem_thu_nhanh_c_xep_hang_20261214/http_50_after.json")
    new_ab = load(OUT / "http_50_after.json")
    summary["regression"] = {}
    compare = ("id", "question", "expected", "predictions", "reason", "top1", "top3")
    for branch in ("A", "B"):
        old = [r for r in baseline_ab if r["branch"] == branch]
        new = [r for r in new_ab if r["branch"] == branch]
        assert [tuple(r[k] for k in compare) for r in old] == [tuple(r[k] for k in compare) for r in new], branch
        summary["regression"][branch] = summarize(new)
    manifest = load(RESULT / "nghiem_thu_nhanh_c_thua_20261214/huan_luyen.json")
    for file, digest in manifest["data_sha256"].items():
        assert hashlib.sha256(Path(file).read_bytes()).hexdigest() == digest
    benchmark = load(OUT / "benchmark.json")
    for split, digest in benchmark["hashes"].items():
        assert hashlib.sha256((DATA / f"{split}.csv").read_bytes()).hexdigest() == digest
    candidate = Path("03_mo_hinh/disease_symptom_extensive/chat/chat_sparse.joblib")
    assert hashlib.sha256(candidate.read_bytes()).hexdigest() == benchmark["bundle_sha256"]
    for phase in ("one_turn", "multi_turn"):
        assert all(row["chat_bundle_sha256"] == benchmark["bundle_sha256"] for row in runs[phase])
    (OUT / "doi_chieu.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "groups"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
