"""
STARKSTELLAR V3.4
Model-driven, geographically diverse sample selection.

No automatic labels.
No validation or test samples.
Preserves existing annotations.
"""

from pathlib import Path
from datetime import datetime
import json
import shutil
import sqlite3
import hashlib

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "research_evidence/experiments/v3"

STUDIO = BASE / "research_studio_v1"
MANIFEST = STUDIO / "manifest.json"
DATABASE = STUDIO / "annotations.sqlite3"
ANNOTATIONS = STUDIO / "training_annotations.csv"

RUN = (
    BASE / "classification"
    / "v33_20261205_234857_994811"
)

PREDICTIONS = (
    RUN / "inference/classified_candidates.csv"
)

FEATURES = (
    BASE / "spectral_intelligence"
    / "enriched_candidate_features.csv"
)

manifest = json.loads(MANIFEST.read_text())
summary = json.loads(
    (RUN / "summary.json").read_text()
)

assert hashlib.sha256(
    FEATURES.read_bytes()
).hexdigest() == summary["feature_sha256"]

assert hashlib.sha256(
    ANNOTATIONS.read_bytes()
).hexdigest() == summary["annotation_sha256"], \
    "Annotations changed since training. Review before proceeding."

original_queue = list(manifest["queue"])
assignments = manifest["assignments"]

with sqlite3.connect(DATABASE) as connection:
    annotations = pd.read_sql_query(
        "SELECT site_id, label FROM annotations",
        connection
    )

assert annotations.site_id.is_unique

completed = set(annotations.site_id)

assert all(
    assignments.get(k) == "train"
    for k in completed
)

df = pd.read_csv(PREDICTIONS)

assert df.site_id.is_unique

df = df[
    df.site_id.map(assignments).eq("train")
    & ~df.site_id.isin(completed)
    & df.area_m2.ge(1000)
].copy()

assert len(df) >= 40

df["gx"] = pd.cut(
    df.longitude,
    bins=5,
    labels=False,
    duplicates="drop"
)

df["gy"] = pd.cut(
    df.latitude,
    bins=5,
    labels=False,
    duplicates="drop"
)

df["geo_group"] = (
    df.gx.astype(str)
    + "_"
    + df.gy.astype(str)
)

c = df.construction_score
a = df.agriculture_score

df["construction_priority"] = c * (1-a)

df["uncertainty_priority"] = (
    1 - 2 * abs(c - 0.5)
)

df["development_priority"] = (
    np.log1p(df.area_m2)
    * (0.25 + c)
    * (1 - 0.5*a)
)

df["lookalike_priority"] = c*a

selected = []
selected_ids = set()

def select_group(pool, score, strategy, limit=10):

    pool = pool[
        ~pool.site_id.isin(selected_ids)
    ].sort_values(
        [score, "site_id"],
        ascending=[False, True]
    )

    groups = {
        str(k): g.to_dict("records")
        for k,g in pool.groupby("geo_group")
    }

    count = 0

    # Round-robin selection encourages
    # geographical diversity.
    while count < limit and groups:

        keys = sorted(
            groups,
            key=lambda k: groups[k][0][score],
            reverse=True
        )

        for key in keys:

            if count >= limit:
                break

            item = groups[key].pop(0)

            selected.append({
                "site_id": item["site_id"],
                "strategy": strategy,
                "geo_group": item["geo_group"],
                "area_m2": float(item["area_m2"]),
                "construction_score": float(
                    item["construction_score"]
                ),
                "agriculture_score": float(
                    item["agriculture_score"]
                )
            })

            selected_ids.add(item["site_id"])
            count += 1

            if not groups[key]:
                del groups[key]

    print(strategy, "| selected:", count)

    return count

print("=" * 65)
print("STARKSTELLAR V3.4 | ACTIVE LEARNING")
print("=" * 65)

print("Existing annotations:", len(completed))
print("Eligible unlabelled candidates:", len(df))

select_group(
    df,
    "construction_priority",
    "potential_construction"
)

select_group(
    df[df.experimental_class.eq("unresolved_change")],
    "uncertainty_priority",
    "ambiguous_prediction"
)

select_group(
    df[
        df.experimental_class.eq("unresolved_change")
        & df.area_m2.ge(10000)
    ],
    "development_priority",
    "large_unresolved_site"
)

select_group(
    df,
    "lookalike_priority",
    "agricultural_lookalike"
)

if len(selected) < 40:
    select_group(
        df,
        "uncertainty_priority",
        "additional_uncertainty",
        limit=40-len(selected)
    )

assert len(selected) == 40
assert len(selected_ids) == 40
assert not selected_ids.intersection(completed)

assert all(
    assignments.get(k) == "train"
    for k in selected_ids
)

# Preserve existing review order.
done = [
    k for k in original_queue
    if k in completed
]

done.extend(sorted(completed-set(done)))

# Interleave selection strategies so the
# annotator does not review one category at a time.
batches = {}

for item in selected:
    batches.setdefault(
        item["strategy"], []
    ).append(item["site_id"])

priority = []

while any(batches.values()):
    for batch in batches.values():
        if batch:
            priority.append(batch.pop(0))

remaining = [
    k for k in original_queue
    if k not in completed
    and k not in selected_ids
]

new_queue = done + priority + remaining

assert len(new_queue) == len(set(new_queue))
assert set(original_queue).issubset(set(new_queue))
assert completed.issubset(set(new_queue))

stamp = datetime.now().strftime(
    "%Y%m%d_%H%M%S_%f"
)

backup = STUDIO / f"active_learning_backup_{stamp}"
backup.mkdir()

shutil.copy2(MANIFEST, backup / MANIFEST.name)
shutil.copy2(ANNOTATIONS, backup / ANNOTATIONS.name)

with sqlite3.connect(DATABASE) as source:
    with sqlite3.connect(
        backup / DATABASE.name
    ) as destination:
        source.backup(destination)

audit = {
    "version": "V3.4",
    "source_model": RUN.name,
    "existing_annotations": len(completed),
    "new_priority_candidates": len(priority),
    "previous_queue_size": len(original_queue),
    "new_queue_size": len(new_queue),
    "target_annotation_count": len(completed)+40,
    "training_territory_only": True,
    "automatic_labels_created": 0,
    "selection_strategy":
        "Model-score ranking with spatial diversity",
    "independent_accuracy_verified": False
}

# Save selection evidence separately.
# Do not expose it in the annotation interface.
evidence = RUN / "active_learning" / stamp
evidence.mkdir(parents=True)

pd.DataFrame(selected).to_csv(
    evidence / "selected_candidates.csv",
    index=False
)

(evidence / "summary.json").write_text(
    json.dumps(audit, indent=2)
)

manifest["queue"] = new_queue

manifest["active_learning_v34"] = {
    "target_annotation_count": len(completed)+40,
    "priority_candidates": 40,
    "source_model": RUN.name
}

temporary = MANIFEST.with_suffix(".tmp")

temporary.write_text(
    json.dumps(manifest, indent=2)
)

temporary.replace(MANIFEST)

print("\n" + "=" * 65)
print("ACTIVE LEARNING QUEUE UPDATED")
print("=" * 65)

print(json.dumps(audit, indent=2))
print("\nExisting annotations preserved: PASS")
print("Duplicate selections: NONE")
print("Validation/test territory protection: PASS")
print("Automatic labelling: DISABLED")
print("Backup:", backup)
print("Selection evidence:", evidence)
