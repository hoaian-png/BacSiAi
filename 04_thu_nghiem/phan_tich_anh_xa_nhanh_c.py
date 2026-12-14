"""Phân tích lỗi trước sửa và đối chiếu các lượt HTTP của bộ câu hỏi cố định."""
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

previous = Path("09_ket_qua/nghiem_thu_nhanh_c_thua_20261214")
out = Path("09_ket_qua/nghiem_thu_nhanh_c_anh_xa_20261214")
cases = Path("09_ket_qua/nghiem_thu_nhanh_c_20261214/bo_200_cau.csv")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


manifest = read(previous / "huan_luyen.json")
for filename, expected_hash in manifest["data_sha256"].items():
    assert hashlib.sha256(Path(filename).read_bytes()).hexdigest() == expected_hash, filename
model = Path("03_mo_hinh/disease_symptom_extensive/naive_bayes.joblib")
assert hashlib.sha256(model.read_bytes()).hexdigest() == manifest["official_sha256"]

baseline = read(previous / "http_200_baseline.json")
updated = read(out / "http_200_after.json")
keys = ("id", "group", "question", "expected")
with cases.open(encoding="utf-8-sig") as file:
    reference = [tuple(row[key] for key in keys) for row in csv.DictReader(file)]
assert len(reference) == 200
for rows in (baseline, updated):
    assert len({row["session_id"] for row in rows}) == 200
    assert [tuple(row[key] for key in keys) for row in rows] == reference


def bucket(row):
    if not row["expected"]:
        return "doi_chung_tu_choi"
    if row["status"] == "rejected":
        return "khong_anh_xa_duoc" if not row["features"] else "bi_chan_du_co_cot"
    if row["reason"] == "tabular_needs_clarification":
        return "hoi_them_mot_cot" if len(row["features"]) == 1 else "hoi_them_diem_thap"
    return "xep_hang_lech"


errors = Counter()
with (out / "phan_tich_173_ca.csv").open("w", encoding="utf-8-sig", newline="") as file:
    writer = csv.writer(file)
    writer.writerow(["id", "nhom", "bien_hien", "nhan_ky_vong", "loi_quan_sat", "cot_truoc",
                     "ung_vien_truoc", "vi_tri_nhan_truoc", "cot_sau", "trang_thai_sau", "dung_sau"])
    for old, new in zip(baseline, updated):
        if old["top1"]:
            continue
        cause = bucket(old)
        errors[cause] += 1
        candidates = [candidate["disease_en"] for candidate in old["predictions"]]
        rank = next((i for i, label in enumerate(candidates, 1)
                     if label.casefold() == old["expected"].casefold()), "")
        writer.writerow([old["id"], old["group"], old["question"], old["expected"], cause,
                         " | ".join(old["features"]), " | ".join(candidates), rank, " | ".join(new["features"]),
                         new["reason"], new["top1"]])
assert sum(errors.values()) == 173


def summarize(rows):
    scoped = [row for row in rows if row["expected"]]
    return {
        "n": len(rows), "correct": sum(row["top1"] for row in rows),
        "top1": sum(row["top1"] for row in scoped), "rank1": sum(row["ranked_top1"] for row in scoped),
        "top3": sum(row["top3"] for row in scoped),
        "blocked": sum(row["top1"] for row in rows if not row["expected"]),
        "false_rejected": sum(row["status"] == "rejected" for row in scoped),
        "clarification": sum(row["reason"] == "tabular_needs_clarification" for row in scoped),
    }


groups = defaultdict(dict)
for phase, rows in (("before", baseline), ("after", updated)):
    for group in dict.fromkeys(row["group"] for row in rows):
        groups[group][phase] = summarize([row for row in rows if row["group"] == group])
summary = {
    "before": summarize(baseline), "after": summarize(updated), "baseline_error_types": dict(errors),
    "groups": groups,
    "false_rejection_recovered": [a["id"] for a, b in zip(baseline, updated) if
                                   a["expected"] and a["status"] == "rejected" and b["status"] != "rejected"],
    "new_false_rejections": [a["id"] for a, b in zip(baseline, updated) if
                              a["expected"] and a["status"] != "rejected" and b["status"] == "rejected"],
    "wrong_to_right": [b["id"] for a, b in zip(baseline, updated) if not a["top1"] and b["top1"]],
    "right_to_wrong": [b["id"] for a, b in zip(baseline, updated) if a["top1"] and not b["top1"]],
    "text_regression": {},
}
assert summary["after"]["blocked"] == 20
ab_before = read(previous / "http_50_baseline.json")
ab_after = read(out / "http_50_after.json")
for branch in ("A", "B"):
    fields = ("id", "question", "expected", "predictions", "reason", "top1", "top3")
    old = [tuple(row[key] for key in fields) for row in ab_before if row["branch"] == branch]
    new = [tuple(row[key] for key in fields) for row in ab_after if row["branch"] == branch]
    assert old == new, branch
    summary["text_regression"][branch] = summarize([row for row in ab_after if row["branch"] == branch])
(out / "doi_chieu.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({key: val for key, val in summary.items() if key != "groups"}, ensure_ascii=False, indent=2))
