"""
STARKSTELLAR V3.5
Experimental candidate-level inference.
Preserves all detected candidates and human annotations.
"""

from pathlib import Path
import json
import time
import hashlib

import numpy as np
import pandas as pd
import geopandas as gpd
import joblib

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "research_evidence/experiments/v3"

RUN = (
    BASE / "classification"
    / "v35_20261206_000835_645592"
)

SOURCE = (
    BASE / "spectral_intelligence"
    / "enriched_candidates.gpkg"
)

FEATURES = (
    BASE / "spectral_intelligence"
    / "enriched_candidate_features.csv"
)

OUT = RUN / "inference"
OUT.mkdir(parents=True, exist_ok=True)

started = time.perf_counter()

summary = json.loads(
    (RUN / "summary.json").read_text()
)

assert hashlib.sha256(
    FEATURES.read_bytes()
).hexdigest() == summary["feature_sha256"]

df = gpd.read_file(
    SOURCE,
    layer="candidates"
)

table = pd.read_csv(FEATURES)

assert df.site_id.is_unique
assert table.site_id.is_unique
assert set(df.site_id) == set(table.site_id)

table = table.set_index("site_id").loc[
    df.site_id
].reset_index()

print("=" * 65)
print("STARKSTELLAR V3.5 | DECISION ENGINE")
print("=" * 65)

for target in ["construction", "agriculture"]:

    bundle = joblib.load(
        RUN / f"{target}_model.joblib"
    )

    assert bundle["target"] == target

    X = table[bundle["features"]].astype(float).copy()

    for column in bundle["log1p_features"]:
        X[column] = np.log1p(X[column])

    assert np.isfinite(X.to_numpy()).all()

    model = bundle["model"]

    positive_index = list(model.classes_).index(1)

    scores = model.predict_proba(X)[
        :, positive_index
    ]

    assert np.isfinite(scores).all()

    df[f"{target}_score"] = scores

    print(
        target,
        "| scored candidates:",
        len(scores)
    )

c = df.construction_score.to_numpy()
a = df.agriculture_score.to_numpy()

# Exploratory thresholds, not calibrated confidence.
HIGH = 0.75
LOW = 0.35

conditions = [
    (c >= HIGH) & (a <= LOW),
    (a >= HIGH) & (c <= LOW),
    (c >= HIGH) & (a >= HIGH)
]

classes = [
    "construction_candidate",
    "agricultural_change",
    "conflicting_evidence"
]

df["experimental_class"] = np.select(
    conditions,
    classes,
    default="unresolved_change"
)

df["model_version"] = "V3.5"
df["legal_status"] = "unverified"
df["independently_verified"] = False

# Preserve both classifier scores.
# Do not treat human training labels as predictions.

assert len(df) == 9197
assert df.site_id.is_unique

gpkg = OUT / "classified_candidates.gpkg"

if gpkg.exists():
    gpkg.unlink()

df.to_file(
    gpkg,
    layer="candidates",
    driver="GPKG"
)

df.drop(columns="geometry").to_csv(
    OUT / "classified_candidates.csv",
    index=False
)

stats = []

for label, group in df.groupby("experimental_class"):

    stats.append({
        "class": label,
        "candidates": int(len(group)),
        "area_ha": float(group.area_ha.sum()),
        "mean_construction_score": float(
            group.construction_score.mean()
        ),
        "mean_agriculture_score": float(
            group.agriculture_score.mean()
        )
    })

result = {
    "version": "V3.5",
    "total_candidates": len(df),
    "classifications": stats,
    "high_score_threshold": HIGH,
    "low_score_threshold": LOW,
    "thresholds_validated": False,
    "scores_calibrated": False,
    "local_accuracy_verified": False,
    "legal_status_verified": False,
    "duration_seconds": time.perf_counter()-started
}

(OUT / "summary.json").write_text(
    json.dumps(result, indent=2)
)

print(json.dumps(result, indent=2))

print("\nINFERENCE COMPLETE")
print("All candidates preserved.")
print("Output:", OUT)
