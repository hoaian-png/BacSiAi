"""Đối chiếu 170 ca sai của nhánh C theo dữ liệu HTTP đã lưu."""
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path("09_ket_qua")
PREVIOUS = ROOT / "nghiem_thu_nhanh_c_anh_xa_20261214"
OUT = ROOT / "nghiem_thu_nhanh_c_xep_hang_20261214"
ORIGINAL = ROOT / "nghiem_thu_nhanh_c_20261214" / "bo_200_cau.csv"


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def summarize(rows):
    in_scope = [row for row in rows if row["expected"]]
    return {
        "n": len(rows), "correct": sum(row["top1"] for row in rows),
        "top1": sum(row["top1"] for row in in_scope),
        "ranked_top1": sum(row["ranked_top1"] for row in in_scope),
        "top3": sum(row["top3"] for row in in_scope),
        "clarification": sum(row["reason"] == "tabular_needs_clarification" for row in in_scope),
        "false_rejection": sum(row["status"] == "rejected" for row in in_scope),
        "blocked": sum(row["top1"] for row in rows if not row["expected"]),
    }


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    old = load_json(PREVIOUS / "http_200_after.json")
    errors = [row for row in old if not row["top1"]]
    direct_wrong = [row for row in errors if row["reason"] == "ok"]
    assert len(errors) == 170 and len(direct_wrong) == 87
    signatures = defaultdict(set)
    for row in old:
        if row["expected"]:
            signatures[tuple(sorted(row["features"]))].add(row["expected"].casefold())
    summary = {
        "before": summarize(old), "wrong": len(errors), "direct_wrong": len(direct_wrong),
        "direct_wrong_in_top3": sum(bool(row["top3"]) for row in direct_wrong),
        "direct_wrong_by_feature_count": dict(Counter(len(row["features"]) for row in direct_wrong)),
        "direct_wrong_with_conflicting_expected_labels_for_same_features": sum(
            len(signatures[tuple(sorted(row["features"]))]) > 1 for row in direct_wrong
        ),
    }
    new_path = OUT / "http_200_after.json"
    new = load_json(new_path) if new_path.exists() else None
    with ORIGINAL.open(encoding="utf-8-sig") as file:
        fields = ("id", "group", "question", "expected")
        fixture = [tuple(row[key] for key in fields) for row in csv.DictReader(file)]
    for rows in (old, new) if new is not None else (old,):
        assert len({row["session_id"] for row in rows}) == 200
        assert [tuple(row[key] for key in fields) for row in rows] == fixture
    by_id = {row["id"]: row for row in new or []}
    with (OUT / "phan_tich_170_ca.csv").open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["id", "nhom", "cau_hoi", "nhan_ky_vong", "loai_loi", "cot",
                         "top3_truoc", "nhan_ky_vong_trong_top3", "trung_vector_khac_nhan",
                         "top3_sau", "ket_qua_sau"])
        for row in errors:
            after = by_id.get(row["id"], {})
            writer.writerow([
                row["id"], row["group"], row["question"], row["expected"], row["reason"],
                " | ".join(row["features"]), " | ".join(p["disease_en"] for p in row["predictions"]),
                row["top3"], len(signatures[tuple(sorted(row["features"]))]) > 1,
                " | ".join(p["disease_en"] for p in after.get("predictions", [])), after.get("top1", ""),
            ])

    if new is not None:
        profile = Path("03_mo_hinh/disease_symptom_extensive/symptom_rank_profiles.npz")
        profile_sha = hashlib.sha256(profile.read_bytes()).hexdigest()
        assert all(row["rank_profile_sha256"] == profile_sha for row in new)
        assert all((a["status"], a["reason"], a["features"]) == (b["status"], b["reason"], b["features"])
                   for a, b in zip(old, new))
        summary["rank_profile_sha256"] = profile_sha
        summary["after"] = summarize(new)
        summary["fixed"] = [b["id"] for a, b in zip(old, new) if not a["top1"] and b["top1"]]
        summary["regressions"] = [b["id"] for a, b in zip(old, new) if a["top1"] and not b["top1"]]
        summary["fixed_from_wrong_ranking"] = [row["id"] for row in direct_wrong if by_id[row["id"]]["top1"]]
        summary["top3_added"] = [b["id"] for a, b in zip(old, new) if not a["top3"] and b["top3"]]
        summary["top3_lost"] = [b["id"] for a, b in zip(old, new) if a["top3"] and not b["top3"]]
        assert summary["after"]["blocked"] == 20
        old_ab = load_json(PREVIOUS / "http_50_after.json")
        after_ab = load_json(OUT / "http_50_after.json")
        summary["text_regression"] = {}
        for branch in ("A", "B"):
            fields = ("id", "question", "expected", "predictions", "reason", "top1", "top3")
            before = [tuple(row[key] for key in fields) for row in old_ab if row["branch"] == branch]
            after = [tuple(row[key] for key in fields) for row in after_ab if row["branch"] == branch]
            assert before == after, branch
            summary["text_regression"][branch] = summarize([row for row in after_ab if row["branch"] == branch])
    manifest = load_json(ROOT / "nghiem_thu_nhanh_c_thua_20261214" / "huan_luyen.json")
    for name, digest in manifest["data_sha256"].items():
        assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest, name
    model = Path("03_mo_hinh/disease_symptom_extensive/naive_bayes.joblib")
    assert hashlib.sha256(model.read_bytes()).hexdigest() == manifest["official_sha256"]
    (OUT / "doi_chieu.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
