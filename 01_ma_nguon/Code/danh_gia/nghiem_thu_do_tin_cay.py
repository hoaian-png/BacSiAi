"""Chạy bộ QA cố định qua ứng dụng ASGI, không ghi lịch sử hội thoại thật."""

import argparse
from collections import Counter
from contextlib import ExitStack
import json
import re
import subprocess
from types import ModuleType
from unittest.mock import patch

from fastapi.testclient import TestClient
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer

from danh_gia.kiem_toan_do_tin_cay import OUT, file_hash, metrics, text_key, wilson, write_json
from ung_dung import bo_tra_loi_chatbot as chatbot
from ung_dung.cau_hinh import APP_DATA_DIR, BASE_DIR, DATASETS, DATA_PROC_DIR, MODEL_DIR, MODELS
from ung_dung.nlp_offline import is_nmt_available, is_semantic_available
from web_local import service
from web_local.app_fastapi import app


FIXTURE = APP_DATA_DIR / "tap_qa_do_tin_cay_20261215.json"
BASELINE = "c494816"
DEFAULTS = {"symptom2disease": "linear_svc", "symptom_to_diagnosis": "logistic_regression",
            "disease_symptom_extensive": "naive_bayes"}


def process_outcome(payload):
    reason = payload["reason"]
    if reason in ("text_needs_clarification", "tabular_needs_clarification", "uncertain_only"):
        return "ask"
    if payload["status"] == "ok" and payload["predictions"]:
        return "direct"
    if reason in ("out_of_scope_specialty", "unsupported_zero_train_features"):
        return "scope_reject"
    if reason == "no_symptom_detected":
        return "unmapped_or_no_current"
    return reason


def simulate_train_profile_reply(items, profile, supported_features):
    answers = []
    for index, item in enumerate(items, 1):
        if item["kind"] != "yes_no":
            continue
        features = [item["feature"]] if item.get("feature") else chatbot.text_to_tabular_vector(
            item["yes_clause"], supported_features, nmt_en_text="",
        )[1]
        if features:
            present = any(profile.get(feature, 0) >= .15 for feature in features)
            answers.append(f"{index}: {'có' if present else 'không'}")
    return ", ".join(answers)


def run_cases(client, cases, dataset, model, ensemble, title, baseline=None, train_profiles=None):
    run = []
    current_scores = []
    original_score_details = chatbot._score_details

    def capture(raw, final, steps):
        current_scores.append((raw.copy(), final.copy()))
        return original_score_details(raw, final, steps)

    with ExitStack() as stack:
        stack.enter_context(patch.object(service, "load_chat_history", return_value=[]))
        stack.enter_context(patch.object(service, "save_chat_history"))
        stack.enter_context(patch.object(service, "_DIALOGUE_SESSIONS", {}))
        stack.enter_context(patch.object(chatbot, "_score_details", side_effect=capture))
        if baseline:
            for method in ("process_conversation_turn", "format_chatbot_reply",
                           "build_clarifying_questions", "build_clarifying_question_specs"):
                stack.enter_context(patch.object(service, method, getattr(baseline, method)))
        for case in cases:
            turns = []
            messages = list(case["turns"])
            for question in messages:
                current_scores.clear()
                response = client.post("/api/chat", json={
                    "message": question, "dataset_key": dataset, "model_key": model,
                    "use_ensemble": ensemble, "session_id": f"reliability-{title}-{case['id']}",
                })
                response.raise_for_status()
                body = response.json()
                item = body["assistant_message"]["structured"]
                if (train_profiles and case.get("accept") and len(messages) < 3
                        and item["reason"] == "tabular_needs_clarification"):
                    profiles, features = train_profiles
                    answer = simulate_train_profile_reply(item["clarification_items"], profiles[case["accept"][0]], features)
                    if answer:
                        messages.append(answer)
                outcome = process_outcome(item)
                labels = {str(key).casefold() for key in case.get("accept", [])}
                predicted = [p["disease_en"].casefold() for p in item["predictions"]]
                expected = case.get("expect")
                top1 = bool(predicted and predicted[0] in labels)
                top3 = bool(labels.intersection(predicted))
                passed = (
                    outcome == "direct" and top1 if labels else
                    outcome in ("ask", "insufficient_evidence", "out_of_scope_low_confidence") if expected == "insufficient" else
                    outcome != "direct" and outcome != "ask" if expected in ("ood", "no_current") else
                    outcome == "subject_switch_confirmation"
                )
                scores = current_scores[-1] if current_scores and item.get("score_details") else None
                turns.append({"message": question, "outcome": outcome, "reason": item["reason"],
                              "mapping": item["vi_matches"], "features_supported": item["matched_tabular_features"],
                              "features_zero_train": item["unsupported_features"], "nmt_english": item["nmt_english_text"],
                              "resolved": item["past_resolved_symptoms"], "questions": item["clarifying_questions"],
                              "predictions": item["predictions"], "score_details": item.get("score_details"),
                              "active_models": item.get("active_models", []),
                              "top1": top1, "top3": top3, "qa_pass": passed, "_scores": scores})
            run.append({"id": case["id"], "expected": case.get("accept", case.get("expect")),
                        "style": case["style"], "turns": turns})
    encoder = service.get_cached_bundle(dataset, model)["label_encoder"]
    available = {str(label).casefold(): index for index, label in enumerate(encoder.classes_)}
    final_metrics = {}
    for phase, i in (("first", 0), ("last", -1)):
        covered = []
        for case in run:
            expected = case["expected"]
            labels = expected if isinstance(expected, list) else []
            case["labels_in_model"] = [label for label in labels if label.casefold() in available]
            turn = case["turns"][i]
            if len(labels) == 1 and len(case["labels_in_model"]) == 1 and turn["_scores"] is not None:
                covered.append((turn["_scores"], available[labels[0].casefold()]))
        if covered:
            labels = np.array([v[1] for v in covered])
            final_metrics[phase] = {key: metrics(np.array([v[0][j] for v in covered]), labels)
                                    for j, key in enumerate(("source", "pipeline"))}
    for case in run:
        for turn in case["turns"]:
            del turn["_scores"]
    return {"cases": run, "score_metrics_on_single_label_scored_subset": final_metrics,
            "first": summarize(run, 0), "last": summarize(run, -1)}


def summarize(run, i):
    observed = [case["turns"][i] for case in run]
    labeled = [(case["turns"][i], case) for case in run if isinstance(case["expected"], list)]
    directly_answered = [(turn, case) for turn, case in labeled if turn["outcome"] == "direct"]
    passed = sum(turn["qa_pass"] for turn in observed)
    return {
        "n": len(run), "qa_pass": passed, "qa_ci95": wilson(passed, len(run)),
        "outcomes": dict(Counter(turn["outcome"] for turn in observed)),
        "labeled": len(labeled), "top1": sum(turn["top1"] for turn, _ in labeled),
        "top3": sum(turn["top3"] for turn, _ in labeled),
        "direct_labeled": len(directly_answered), "correct_direct": sum(t["top1"] for t, _ in directly_answered),
        "direct_ci95": wilson(sum(t["top1"] for t, _ in directly_answered), len(directly_answered)),
        "labeled_unmapped": sum(t["outcome"] == "unmapped_or_no_current" for t, _ in labeled),
        "labeled_scope_reject": sum(t["outcome"] == "scope_reject" for t, _ in labeled),
        "labeled_insufficient": sum(t["outcome"] == "insufficient_evidence" for t, _ in labeled),
        "wrong_direct_cases": [case["id"] for t, case in directly_answered if not t["top1"]],
        "ood_n": sum(case["expected"] == "ood" for case in run),
        "ood_blocked": sum(case["expected"] == "ood" and case["turns"][i]["qa_pass"] for case in run),
        "mean_questions": sum(len(t["questions"]) for t in observed) / len(observed),
    }


def lexical_overlap(cases):
    corpus = {}
    for name, info in DATASETS.items():
        if info["loai"] == "text":
            folder = DATA_PROC_DIR / info["nhom"] / name
            for split in ("train", "val", "test"):
                corpus[f"{name}/{split}"] = pd.read_csv(folder / f"{split}.csv")["text"].tolist()
    corpus["vimedical_external_test"] = pd.read_csv(APP_DATA_DIR / "vimedical_external_test.csv")["Question"].tolist()
    corpus["benchmark_200_dev"] = pd.read_csv(OUT.parent / "nghiem_thu_nhanh_c_20261214" / "bo_200_cau.csv").select_dtypes("str").stack().tolist()
    corpus["benchmark_50_dev"] = (OUT.parent / "bo_50_cau_hoi_kiem_thu_he_thong.md").read_text(encoding="utf-8").splitlines()
    queries = {(case["id"], i): text_key(turn) for case in cases for i, turn in enumerate(case["turns"], 1)}
    findings = []
    for source, rows in corpus.items():
        rows = [text_key(row) for row in rows if str(row).strip()]
        vec = TfidfVectorizer(analyzer="char", ngram_range=(3, 5))
        matrix = vec.fit_transform(rows + list(queries.values()))
        similarities = (matrix[len(rows):] @ matrix[:len(rows)].T).toarray()
        for (key, turn), scores in zip(queries, similarities):
            index = int(np.argmax(scores))
            findings.append({"id": key, "turn": turn, "source": source, "max_similarity": float(scores[index]),
                             "exact": queries[key, turn] in rows,
                             "near_candidate": rows[index] if scores[index] >= .85 else None})
    return findings


def load_baseline():
    baseline = ModuleType("baseline_chatbot")
    source = subprocess.check_output(
        ["git", "show", f"{BASELINE}:01_ma_nguon/Code/ung_dung/bo_tra_loi_chatbot.py"], cwd=BASE_DIR,
    )
    exec(compile(source, "baseline_chatbot.py", "exec"), baseline.__dict__)
    return baseline


def run_regressions(client, baseline):
    codes = dict(zip("ABC", DATASETS))
    cases = {ds: [] for ds in DATASETS}
    path_50 = OUT.parent / "bo_50_cau_hoi_kiem_thu_ba_dataset.md"
    for line in path_50.read_text(encoding="utf-8").splitlines():
        if not re.match(r"^\|\s*\d{2}\s*\|", line):
            continue
        _, ident, question, labels, scope, *_ = map(str.strip, line.split("|"))
        names = re.findall(r"`([^`]+)`(?: \(([ABC])\))?", labels)
        for code, dataset in codes.items():
            if code not in scope and ident not in ("49", "50"):
                continue
            label = next((name for name, ds in names if ds == code), names[0][0] if names and not names[0][1] else "")
            if label or ident in ("49", "50"):
                expected = {"accept": [label]} if label else {"expect": "no_current"}
                cases[dataset].append({"id": ident, "turns": [question], "style": code, **expected})
    path_200 = OUT.parent / "nghiem_thu_nhanh_c_20261214" / "bo_200_cau.csv"
    source = pd.read_csv(path_200, dtype=str, keep_default_na=False)
    cases_200 = []
    for row in source.itertuples(index=False):
        expected = {"accept": [row.expected]} if row.expected else {"expect": "no_current"}
        cases_200.append({"id": row.id, "turns": [row.question], "style": row.group, **expected})
    ood_dir = DATA_PROC_DIR / "nhom_text" / "symptom2disease" / "bo_sung_ood_20261212"
    ood_groups = {}
    for name in ("ood_calibration", "ood_test"):
        rows = pd.read_csv(ood_dir / f"{name}.csv")
        ood_groups[name] = {"symptom2disease": [
            {"id": str(row.source_row), "turns": [row.text], "style": row.category, "expect": "ood"}
            for row in rows.itertuples(index=False)
        ]}
    in_scope = pd.read_csv(ood_dir.parent / "test.csv")
    groups = {"50_3_datasets": cases, "200": {"disease_symptom_extensive": cases_200}, **ood_groups,
              "symptom2disease_internal_test": {"symptom2disease": [
                  {"id": str(row.Index), "turns": [row.text], "style": "internal", "accept": [row.label]}
                  for row in in_scope.itertuples()
              ]}}
    comparison = {}
    for family, group in groups.items():
        comparison[family] = {}
        for dataset, sample in group.items():
            print(f"{family}: {dataset}", flush=True)
            model = DEFAULTS[dataset]
            old = run_cases(client, sample, dataset, model, False, "dev_baseline", baseline)
            new = run_cases(client, sample, dataset, model, False, "dev_current")
            deltas = {
                unchanged["id"]: [unchanged["turns"][0]["qa_pass"], changed["turns"][0]["qa_pass"]]
                for unchanged, changed in zip(old["cases"], new["cases"])
                if unchanged["turns"][0]["qa_pass"] != changed["turns"][0]["qa_pass"]
            }
            comparison[family][dataset] = {"baseline": old["first"], "current": new["first"], "changed_cases": deltas}
    dataset = "disease_symptom_extensive"
    bundle_dir = MODEL_DIR / dataset
    profiles = json.loads((bundle_dir / "clarification_profiles.json").read_text(encoding="utf-8"))["profiles"]
    supported = json.loads((bundle_dir / "feature_scope_metadata.json").read_text(encoding="utf-8"))["supported_feature_cols"]
    print("200: train-profile simulation", flush=True)
    old = run_cases(client, cases_200, dataset, DEFAULTS[dataset], False, "train_profile_baseline", baseline,
                    train_profiles=(profiles, supported))
    new = run_cases(client, cases_200, dataset, DEFAULTS[dataset], False, "train_profile_current",
                    train_profiles=(profiles, supported))
    comparison["200_multiturn_train_profile_simulation"] = {"baseline": old["last"], "current": new["last"]}
    write_json(OUT / "hoi_quy_benchmark.json", comparison)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--regression-only", action="store_true")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    baseline = load_baseline()
    if args.regression_only:
        with TestClient(app) as client:
            run_regressions(client, baseline)
        return
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    cases = fixture["cases"]
    report = {"fixture_sha256": file_hash(FIXTURE), "baseline": BASELINE,
              "local_nmt_asset": is_nmt_available(), "local_semantic_asset": is_semantic_available(),
              "qa_lexical_overlap": lexical_overlap(cases), "datasets": {}}
    with TestClient(app) as client:
        for dataset in DATASETS:
            print(dataset, flush=True)
            local = [case for case in cases if case["track"] == dataset]
            report["datasets"][dataset] = results = {}
            results["baseline_default"] = run_cases(client, local, dataset, DEFAULTS[dataset], False, "baseline", baseline)
            for model in MODELS:
                results[model] = run_cases(client, local, dataset, model, False, model)
            results["ensemble"] = run_cases(client, local, dataset, DEFAULTS[dataset], True, "ensemble")
            write_json(OUT / "qa_api.json", report)


if __name__ == "__main__":
    main()
