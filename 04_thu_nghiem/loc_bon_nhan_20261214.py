import hashlib
import json
import re
import shutil
import sys
import unicodedata
from collections import Counter
from pathlib import Path

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer

root = Path("02_du_lieu")
raw = root / "01_goc/nhom_text"
sources = raw / "huggingface"
processed = root / "02_da_xu_ly"
text_dir = processed / "nhom_text"
branch = text_dir / "symptom2disease"
out = Path("09_ket_qua/nghiem_thu_bon_nhan_20261214")
train_path = branch / "train.csv"
benchmark = Path("09_ket_qua/bo_50_cau_hoi_kiem_thu_he_thong.md")

aliases = {
    "Common Cold": r"common cold|viral cold|viral upper respiratory (?:tract )?infection",
    "Fungal infection": r"(?:cutaneous |skin )?fungal (?:skin )?infection|tinea (?:corporis|cruris|pedis)|ringworms?|athlete s foot|jock itch",
    "drug reaction": r"(?:allergic|adverse) reaction (?:to|from|due to) (?:the |this |your )?(?:medicine|medication|drug|antibiotics?|amoxicillin|penicillin|augmentin|cephalexin|ciprofloxacin|doxycycline|azithromycin|injection)|drug (?:allergy|reaction|eruption|rash|hypersensitivity)|allergic to (?:the |this |your )?(?:amoxicillin|penicillin|augmentin|antibiotics?|medication)",
    "Typhoid": r"typhoid(?: fever)?|enteric fever",
}
cues = {
    "Common Cold": [
        r"sore throat|scratchy throat|throat (?:pain|irritation)|throat (?:is |feels |has been )?(?:sore|scratchy)|pain (?:in (?:my |the ))?throat",
        r"runny nose|running nose|nasal congestion|stuffy nose|blocked nose|nose (?:is |was |has been )?(?:stuffy|stuffed|blocked|running)|sneez\w*|congest\w*",
        r"tired\w*|fatigu\w*|headache|malaise|body aches?|fever|cough\w*",
    ],
    "Fungal infection": [
        r"groin|inner thighs?|between (?:my |the )?toes|toe webs?|toes|feet|foot|rings?|round|circular|borders?|edges?",
        r"itch\w*|rash|peel\w*|flak\w*|crack\w*|scal\w*|redd\w*|patch\w*|burn\w*",
        r"groin|inner thighs?|between (?:my |the )?toes|toe webs?|ring shaped|raised border|round|circular",
    ],
    "drug reaction": [
        r"after|since|then|following|subsequently|when i (?:took|started)|(?:day|dose|hour)s? (?:later|after)",
        r"antibiotic\w*|medication\w*|medicine\w*|drugs?|injection\w*|dose\w*|tablets?|pills?|amoxicillin|penicillin|augmentin|cephalexin|ciprofloxacin|doxycycline|azithromycin|ibuprofen|aspirin|bactrim|z ?pack",
        r"rash\w*|hives|itch\w*|welts|red bumps|red spots",
        r"stomach (?:ache|pain|upset)|abdominal (?:pain|cramps?)|nausea|diarrh\w*|vomit\w*",
    ],
    "Typhoid": [
        r"fever|temperature",
        r"abdominal|belly|stomach|appetite|diarrh\w*|constipat\w*|bloat\w*",
        r"days|week\w*|persist\w*|continu\w*|high fever|stepladder fever|fever 39|temperature (?:of )?(?:10[1-5]|39|40)",
        r"weak\w*|fatigu\w*|tired\w*|appetite",
    ],
}
def norm(text):
    folded = unicodedata.normalize("NFKD", str(text).casefold()).replace("đ", "d")
    return " ".join(re.findall(r"[a-z0-9]+", "".join(c for c in folded if not unicodedata.combining(c))))

def match(pattern, text):
    return re.search(r"\b(?:" + pattern + r")\b", text)

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

pii = re.compile(r"[\w.+-]+@[\w.-]+\.\w+|https?://|(?:\+?\d[ .()–-]*){9,}|\b(?:my name is|my address|date of birth|phone number|(?:dr|mr|mrs)\.?\s+[A-Z][a-z]+)\b")
other_dx = r"psoriasis|eczema|allergic rhinitis|hay fever|pneumonia|asthma|dengue|malaria|influenza|peptic ulcer|gastric ulcer|diabetes|covid|strep throat|sinusitis|impetigo|urticaria"
forbidden_feature = r"typhos|salmonella|widal|fungus|fungal|antifungal|antihistamine|drug allergies|allergic to|" + other_dx + "|" + "|".join(aliases.values())
candidates = []
scanned = Counter()

def add(path, index, label, text, source, diagnostic=None):
    text = " ".join(text.split())
    q = norm(text)
    if pii.search(text) or match(forbidden_feature, q) or not 5 <= len(q.split()) <= 135:
        return
    hits = [bool(match(term, q)) for term in cues[label]]
    required = 3 if label == "drug reaction" else 2
    if not all(hits[:required]) or (label == "Typhoid" and not hits[2]):
        return
    row = dict(text=text, label=label, source=source, source_path=str(path), source_row=int(index), score=sum(hits))
    candidates.append((row, diagnostic))

paths = {}
chat = "lavita/ChatDoctor-HealthCareMagic-100k"
wiki = "medalpaca/medical_meadow_wikidoc_patient_information"
prog = "prognosis/symptoms_disease_v1"
dux = "dux-tecblic/symptom-disease-dataset"
chat_path = next((sources / "chatdoctor").glob("*.parquet"))
paths[chat] = [chat_path]
for i, row in enumerate(pd.read_parquet(chat_path, columns=["input", "output"]).itertuples(index=False, name=None)):
    question, answer = row
    scanned[chat] += 1
    question, answer = question or "", answer or ""
    # Keep only original symptom spans when a reviewed row also names a diagnosis.
    if i == 31773:
        text = question.split("is there any medicine", 1)[0].split("he take medicine", 1)[1]
        fever = "on and off" + text.split("on and off", 1)[1].rstrip(", ")
        text = fever + ". " + question.split("he suffered", 1)[1].split(", what are", 1)[0]
        add(chat_path, i, "Typhoid", text, chat, "Previously diagnosed in patient history")
    if i == 58291:
        add(chat_path, i, "Typhoid", re.split(r"Is it typhoid", question, flags=re.I)[0], chat, answer.split(".")[0])
    if i == 5993:
        question = "started him on a z-pak" + question.split("started him on a z-pak", 1)[1].split("Is there anything", 1)[0]
    if i == 60104:
        symptom = question.split("Is this related", 1)[0]
        timing = question.split("the presented", 1)[1].strip()
        question = symptom + timing
    answer_norm = norm(answer)
    labels = [label for label, alias in aliases.items() if match(alias, answer_norm)]
    drug_link = r"(?:allergic reaction|rash|hives) .{0,55}(?:from|due to|caused by|related to|secondary to|after taking) .{0,20}(?:" + cues["drug reaction"][1] + r")"
    if not labels and match(drug_link, answer_norm):
        labels = ["drug reaction"]
    if len(labels) != 1:
        continue
    label = labels[0]
    for sentence in re.split(r"(?<=[.!?;])\s+|[\r\n]+", answer):
        s = norm(sentence)
        target = match(aliases[label], s)
        if label == "drug reaction" and not target:
            target = match(drug_link, s)
        if not target or match(r"not|no|or|if|rule out|unlikely|could|might|may|possibly|differential|" + other_dx, s):
            continue
        cue = match(r"you have|suffering from|consistent with|suggestive of|suggests|diagnos\w*|appears to be|looks like|sounds like|this is|it is|it s|these are|symptoms of|due to|caused by|developed|experienced|indicat\w*|likely|looks to be", s)
        if (cue and abs(cue.start() - target.start()) <= 65) or label == "drug reaction":
            add(chat_path, i, label, question, chat, sentence.strip())
            break

for source, path, field in (
    (wiki, next((sources / "wikidoc_patient_information").glob("*.json")), "input"),
    (prog, next((sources / "prognosis").glob("*.json")), "instruction"),
):
    paths[source] = [path]
    rows = json.loads(path.read_text(encoding="utf-8-sig"))
    scanned[source] = len(rows)
    for i, row in enumerate(rows):
        prompt = norm(row[field])
        target = re.fullmatch(r"what are the (?:symptoms|signs and symptoms) of (.+)", prompt)
        if not target:
            continue
        label = next((name for name, alias in aliases.items() if re.fullmatch(alias, target[1])), None)
        if label is None:
            continue
        description = row["output"]
        if source == wiki and re.fullmatch(r"athlete s foot", target[1]):
            description = description.split("If the fungus spreads", 1)[0]
        if source == wiki and label == "Common Cold":
            description = description.partition(":")[2].split("Adults and older children", 1)[0]
        elif source == prog or ":" in description:
            description = description.partition(":")[2] or description
        if source == prog:
            description = re.sub(r",? toxic look \(typhos\)", "", description, flags=re.I)
        add(path, i, label, description, source)

dux_path = sources / "dux-tecblic"
mapping_path = dux_path / "mapping.json"
mapping = {str(value): norm(key) for key, value in json.loads(mapping_path.read_text()).items()}
dux_train = dux_path / "symptom-disease-train-dataset.csv"
dux_test = dux_path / "symptom-disease-test-dataset.csv"
paths[dux] = [mapping_path, dux_train, dux_test]
# The source's published test split is reserved exclusively for overlap checks.
for i, row in enumerate(pd.read_csv(dux_train, dtype=str).itertuples(index=False)):
    scanned[dux] += 1
    key = mapping.get(row.label, "")
    label = next((name for name, alias in aliases.items() if re.fullmatch(alias, key)), None)
    if label and isinstance(row.text, str):
        description = row.text
        if i == 1229:
            timing = description.split("within an hour", 1)[1].split("Drug allergy symptoms", 1)[0]
            symptoms = description.split("Skin rash", 1)[1].split("Fever", 1)[0]
            description = "within an hour" + timing + "Skin rash" + symptoms
        if i == 1823:
            description = description.partition(":")[2].split("The discharge", 1)[0]
        add(dux_train, i, label, description, dux)

protected = sorted(processed.glob("**/val.csv")) + sorted(processed.glob("**/test.csv"))
protected += [
    root / "03_du_lieu_app/vimedical_external_test.csv", benchmark,
    *sorted(branch.glob("bo_sung_ood_*/ood_*.csv")), dux_test,
]
references = set()
for path in set(protected) | set(raw.glob("symptom*/*.csv")) | set(text_dir.glob("*/train.csv")):
    if path == benchmark:
        references.update(norm(line.split("|")[2]) for line in path.read_text(encoding="utf-8").splitlines()
                          if re.match(r"^\|\s*\d{2}\s*\|", line))
        continue
    frame = pd.read_csv(path, dtype=str)
    for field in ("Question", "question", "text", "input_text"):
        if field in frame:
            references.update(norm(s) for s in frame[field].dropna())
            break
protected_sha = {str(path): digest(path) for path in protected}
old = pd.read_csv(train_path)
before = old.label.value_counts().to_dict()
assert len(before) == 24 and aliases.keys() <= before.keys()
train_norm = old.text.map(norm)
tfidf = TfidfVectorizer(analyzer="char", ngram_range=(3, 5), sublinear_tf=True).fit(train_norm)
references.discard("")
matrix = tfidf.transform(sorted(references))
from collections import defaultdict
grams_index = defaultdict(list)
def trigrams(text):
    words = text.split()
    return set(zip(words, words[1:], words[2:]))
for j, item in enumerate(sorted(references)):
    grams = trigrams(item)
    if len(grams) >= 8:
        for gram in grams:
            grams_index[gram].append((j, len(grams)))

priority = {chat: 0, wiki: 1, dux: 2, prog: 3}
passed = []
seen = set()
flags = Counter()
for row, evidence in sorted(candidates, key=lambda item: (-item[0]["score"], priority[item[0]["source"]], item[0]["source_row"])):
    q = norm(row["text"])
    if q in references or q in seen:
        flags["exact"] += 1
        continue
    vec = tfidf.transform([q])
    similarity = float((vec @ matrix.T).max())
    grams = trigrams(q)
    counts = Counter(key for gram in grams for key in grams_index.get(gram, []))
    if similarity >= .8 or any(n / min(len(grams), size) >= .75 for (_, size), n in counts.items() if min(len(grams), size) >= 8):
        flags["near"] += 1
        continue
    row["reference_max_char_cosine"] = round(similarity, 6)
    seen.add(q)
    passed.append((row, evidence))

print("scanned:", dict(scanned))
print("screen passed:", dict(Counter((row["source"], row["label"]) for row, _ in passed)))
print("counts:", {label: before[label] for label in aliases}, "max", max(before.values()))
print("blocked:", dict(flags))
if len(sys.argv) == 1:
    temp = Path(__import__("os").environ["TEMP"]) / "bsai_four_review.json"
    temp.write_text(json.dumps(passed, ensure_ascii=False, indent=2), encoding="utf8")
    sys.exit()

approved = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
selected = []
totals = Counter()
for row, _ in passed:
    if [row["source"], row["source_row"]] not in approved or totals[row["label"]] >= min(8, max(before.values()) - before[row["label"]]):
        continue
    q = norm(row["text"])
    if selected:
        selected_text = [norm(item["text"]) for item in selected]
        if float((tfidf.transform([q]) @ tfidf.transform(selected_text).T).max()) >= .8:
            continue
        grams = trigrams(q)
        if any(len(grams & other) / min(len(grams), len(other)) >= .75
               for other in map(trigrams, selected_text) if min(len(grams), len(other)) >= 8):
            continue
    selected.append(row)
    totals[row["label"]] += 1
assert selected and set(totals) <= set(aliases)
added = pd.DataFrame(selected)
combined = pd.concat([old, added[["text", "label"]]], ignore_index=True)
combined = combined.assign(normalized=combined.text.map(norm)).drop_duplicates(subset="normalized").drop(columns="normalized")
assert len(combined) == len(old) + len(added)
assert all(combined.label.value_counts()[label] == count + totals[label] for label, count in before.items())
assert {str(path): digest(path) for path in protected} == protected_sha
assert not {norm(item) for item in added.text} & references
audit = {
    "before": before, "added": {label: totals[label] for label in aliases},
    "after": combined.label.value_counts().to_dict(),
    "sources": {source: {"scanned": scanned[source], "file_sha256": {str(path): digest(path) for path in files},
                        "used": sum(row["source"] == source for row in selected)} for source, files in paths.items()},
    "leakage_overlap_rows": 0, "excluded": dict(flags), "protected_sha256": protected_sha,
    "char_tfidf_dedup": {"ngram_range": [3, 5], "reject_at_cosine": .8, "trigram_containment": .75, "fit": "original train.csv only"},
}
backup = branch / "backup_truoc_bon_nhan_20261214"
backup.mkdir(exist_ok=False)
manifest_path = processed / "split_manifest.json"
for path in (train_path, manifest_path):
    shutil.copy2(path, backup / path.name)
manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
manifest["split_run_id"] += "_four_20261214"
entry = next(item for item in manifest["datasets"] if item["dataset"] == "symptom2disease")
entry["split_hashes"]["train_hash"] = hashlib.sha256(pd.util.hash_pandas_object(combined, index=False).values.tobytes()).hexdigest()[:16]
entry["four_label_augmentation"] = audit["added"]
added.to_csv(branch / "bo_sung_bon_nhan_20261214.csv", index=False, encoding="utf-8-sig")
combined.to_csv(train_path, index=False, encoding="utf-8-sig")
manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
assert {str(path): digest(path) for path in protected} == protected_sha
(out / "du_lieu.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(audit["added"])
