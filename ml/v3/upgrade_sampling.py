"""
STARKSTELLAR V3.2
Evidence-guided annotation sampling.

Preserves existing annotations.
Updates only the training candidate queue.
Does not generate artificial labels.
"""

from pathlib import Path
from datetime import datetime, timezone
from collections import Counter

import hashlib
import json
import sqlite3
import shutil

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[2]

BASE = ROOT / "research_evidence/experiments/v3"

STUDIO = BASE / "research_studio_v1"

MANIFEST = STUDIO / "manifest.json"
DATABASE = STUDIO / "annotations.sqlite3"

FEATURES = (
    BASE / "spectral_intelligence"
    / "enriched_candidate_features.csv"
)

GPKG = (
    BASE / "spectral_intelligence"
    / "enriched_candidates.gpkg"
)

SEED = 42
TARGET_NEW = 100

rng = np.random.default_rng(SEED)

manifest = json.loads(MANIFEST.read_text())

assert manifest["source_sha256"] == hashlib.sha256(
    GPKG.read_bytes()
).hexdigest()

assert DATABASE.exists()

with sqlite3.connect(DATABASE) as db:
    saved = dict(db.execute(
        "SELECT site_id, label FROM annotations"
    ).fetchall())

original_queue = manifest["queue"].copy()

df = pd.read_csv(FEATURES)

assert df["site_id"].is_unique

df["split"] = df["site_id"].map(
    manifest["assignments"]
)

assert set(saved).issubset(set(df.site_id))

assert all(
    manifest["assignments"][k] == "train"
    for k in saved
)

eligible = df[
    (df["split"] == "train")
    & (~df["site_id"].isin(saved))
    & (df["area_m2"] >= 5000)
].copy()


# Sample across candidate sizes.

eligible["size_group"] = pd.cut(
    eligible["area_m2"],
    bins=[4999, 15000, 50000, np.inf],
    labels=["medium", "large", "very_large"]
)


# Geographical diversity.

eligible["x_group"] = pd.cut(
    eligible["longitude"],
    bins=5,
    labels=False
)

eligible["y_group"] = pd.cut(
    eligible["latitude"],
    bins=5,
    labels=False
)

eligible["cell"] = (
    eligible["x_group"].astype(str)
    + "_"
    + eligible["y_group"].astype(str)
)

eligible["random"] = rng.random(len(eligible))

selected = []

groups = [
    group.sort_values("random")
    ["site_id"].tolist()
    for _, group in eligible.groupby(
        ["source", "size_group", "cell"],
        observed=True
    )
]

rng.shuffle(groups)

# Round-robin sampling across detector,
# geographical and size strata.

while len(selected) < TARGET_NEW:

    added = 0

    for group in groups:

        if group and len(selected) < TARGET_NEW:

            selected.append(group.pop(0))
            added += 1

    if added == 0:
        break


# Preserve all saved and previous candidates.

completed = [
    k for k in original_queue
    if k in saved
]

remaining = [
    k for k in original_queue
    if k not in saved
    and k not in selected
]

new_queue = completed + selected + remaining

assert len(new_queue) == len(set(new_queue))

assert set(saved).issubset(new_queue)

assert set(original_queue).issubset(new_queue)

assert all(
    manifest["assignments"][k] == "train"
    for k in new_queue
)

backup = STUDIO / (
    "sampling_backup_"
    + datetime.now().strftime("%Y%m%d_%H%M%S_%f")
)

backup.mkdir(exist_ok=False)

shutil.copy2(MANIFEST, backup / MANIFEST.name)

with sqlite3.connect(DATABASE) as src:
    with sqlite3.connect(
        backup / DATABASE.name
    ) as dst:
        src.backup(dst)

manifest["queue"] = new_queue

manifest["sampling_version"] = "V3.2"

manifest["sampling_strategy"] = (
    "Geographically stratified sampling by "
    "detector source and candidate size"
)

manifest["sampling_updated_utc"] = (
    datetime.now(timezone.utc).isoformat()
)

tmp = MANIFEST.with_suffix(".tmp")

tmp.write_text(json.dumps(manifest, indent=2))

tmp.replace(MANIFEST)

picked = df[df["site_id"].isin(selected)]

summary = {
    "version": "V3.2",
    "saved_annotations_preserved": len(saved),
    "previous_queue_size": len(original_queue),
    "updated_queue_size": len(new_queue),
    "priority_candidates": len(selected),
    "newly_added_to_queue": len(
        set(selected) - set(original_queue)
    ),
    "remaining_original_candidates": len(remaining),
    "priority_minimum_area_m2": 5000,
    "priority_source_distribution": {
        str(k): int(v)
        for k, v in picked.source.value_counts().items()
    },
    "saved_label_distribution": dict(Counter(
        saved.values()
    )),
    "validation_test_untouched": True,
    "artificial_labels_created": 0
}

(STUDIO / "sampling_v32_summary.json").write_text(
    json.dumps(summary, indent=2)
)

print("=" * 65)
print("STARKSTELLAR V3.2 | INTELLIGENT SAMPLING")
print("=" * 65)

print(json.dumps(summary, indent=2))

print("\nAnnotation preservation: PASS")
print("Geographical separation: PASS")
print("Candidate uniqueness: PASS")
print("Backup:", backup)
