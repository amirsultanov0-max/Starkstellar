from pathlib import Path
from datetime import datetime
import json
import hashlib
import joblib
import numpy as np
import pandas as pd

from sklearn.base import clone
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import (
    RandomForestClassifier,
    GradientBoostingClassifier
)
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.metrics import (
    precision_score,
    recall_score,
    f1_score,
    balanced_accuracy_score,
    confusion_matrix
)

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "research_evidence/experiments/v3"

ANNOTATIONS = BASE / "research_studio_v1/training_annotations.csv"
FEATURES = BASE / "spectral_intelligence/enriched_candidate_features.csv"
MANIFEST = BASE / "research_studio_v1/manifest.json"

SEED = 42

OUT = BASE / "classification" / datetime.now().strftime(
    "v33_%Y%m%d_%H%M%S_%f"
)

COLUMNS = [
    "area_m2",
    "ndvi_before_mean",
    "ndvi_after_mean",
    "ndvi_delta_mean",
    "ndbi_delta_mean",
    "bsi_delta_mean",
    "visible_texture_delta_mean",
    "ai_mean_score",
    "agreement_fraction"
]

labels = pd.read_csv(ANNOTATIONS)
features = pd.read_csv(FEATURES)
manifest = json.loads(MANIFEST.read_text())

assert labels.site_id.is_unique
assert features.site_id.is_unique

assert all(
    manifest["assignments"].get(k) == "train"
    for k in labels.site_id
)

allowed = [
    "construction",
    "agriculture",
    "infrastructure",
    "other_change",
    "no_relevant_change"
]

usable = labels[labels.label.isin(allowed)].copy()

pool = features[
    features.site_id.map(
        manifest["assignments"]
    ) == "train"
].copy()

pool["gx"] = pd.cut(
    pool.longitude, bins=5,
    labels=False, duplicates="drop"
)

pool["gy"] = pd.cut(
    pool.latitude, bins=5,
    labels=False, duplicates="drop"
)

pool["geo_group"] = (
    pool.gx.astype(str) + "_" + pool.gy.astype(str)
)

data = usable.merge(
    pool[["site_id", "geo_group"] + COLUMNS],
    on="site_id",
    validate="one_to_one"
)

assert len(data) == len(usable)

X = data[COLUMNS].astype(float).copy()
X["area_m2"] = np.log1p(X["area_m2"])

assert np.isfinite(X.to_numpy()).all()

groups = data.geo_group.to_numpy()

models = {
    "logistic_regression": make_pipeline(
        StandardScaler(),
        LogisticRegression(
            C=0.2,
            class_weight="balanced",
            max_iter=2000,
            random_state=SEED
        )
    ),
    "random_forest": RandomForestClassifier(
        n_estimators=200,
        max_depth=3,
        min_samples_leaf=3,
        class_weight="balanced",
        random_state=SEED,
        n_jobs=-1
    ),
    "gradient_boosting": GradientBoostingClassifier(
        n_estimators=50,
        learning_rate=0.05,
        max_depth=2,
        min_samples_leaf=3,
        random_state=SEED
    )
}

def metrics(y, pred):
    tn, fp, fn, tp = confusion_matrix(
        y, pred, labels=[0, 1]
    ).ravel()

    return {
        "precision": float(
            precision_score(y, pred, zero_division=0)
        ),
        "recall": float(
            recall_score(y, pred, zero_division=0)
        ),
        "f1": float(
            f1_score(y, pred, zero_division=0)
        ),
        "balanced_accuracy": float(
            balanced_accuracy_score(y, pred)
        ),
        "tp": int(tp),
        "fp": int(fp),
        "fn": int(fn),
        "tn": int(tn)
    }

def make_folds(y):
    for n in [3, 2]:
        if len(set(groups)) < n:
            continue

        splitter = StratifiedGroupKFold(
            n_splits=n,
            shuffle=True,
            random_state=SEED
        )

        folds = list(splitter.split(X, y, groups))

        if all(
            len(np.unique(y[tr])) == 2
            and len(np.unique(y[va])) == 2
            and not (
                set(groups[tr]) & set(groups[va])
            )
            for tr, va in folds
        ):
            return folds

    return None

OUT.mkdir(parents=True, exist_ok=False)

results = []
fold_results = []
trained = {}

print("=" * 65)
print("STARKSTELLAR V3.3")
print("DUAL CLASSIFICATION ENGINE")
print("=" * 65)

print("Annotations:", len(labels))
print("Usable examples:", len(data))
print("Features:", len(COLUMNS))
print("Geographical groups:", len(set(groups)))
print("Held-out territories used: NO")

for target in ["construction", "agriculture"]:

    y = (data.label == target).astype(int).to_numpy()

    assert len(np.unique(y)) == 2

    print("\nTASK:", target.upper())
    print("Positive samples:", int(y.sum()))
    print("Negative samples:", int(len(y)-y.sum()))

    folds = make_folds(y)
    task_results = []

    for name, prototype in models.items():

        if folds is None:
            print(name, "| Grouped CV unavailable")
            continue

        predictions = np.full(len(y), -1)

        for fold, (tr, va) in enumerate(folds, 1):

            model = clone(prototype)
            model.fit(X.iloc[tr], y[tr])

            pred = model.predict(X.iloc[va])
            predictions[va] = pred

            fold_results.append({
                "task": target,
                "model": name,
                "fold": fold,
                "train_count": len(tr),
                "evaluation_count": len(va),
                **metrics(y[va], pred)
            })

        assert np.all(predictions >= 0)

        record = {
            "task": target,
            "model": name,
            "folds": len(folds),
            **metrics(y, predictions)
        }

        results.append(record)
        task_results.append(record)

        print(
            f"{name:24s} | "
            f"P={record['precision']:.3f} | "
            f"R={record['recall']:.3f} | "
            f"F1={record['f1']:.3f} | "
            f"BACC={record['balanced_accuracy']:.3f}"
        )

        pd.DataFrame({
            "site_id": data.site_id,
            "geo_group": groups,
            "reference": y,
            "prediction": predictions
        }).to_csv(
            OUT / f"{target}_{name}_oof.csv",
            index=False
        )

    best = max(
        task_results,
        key=lambda r: (
            r["f1"], r["balanced_accuracy"]
        )
    ) if task_results else None

    chosen = (
        best["model"] if best
        else "logistic_regression"
    )

    final = clone(models[chosen])
    final.fit(X, y)

    joblib.dump({
        "model": final,
        "features": COLUMNS,
        "log1p_features": ["area_m2"],
        "target": target,
        "experimental": True
    }, OUT / f"{target}_model.joblib")

    trained[target] = {
        "model": chosen,
        "positive_samples": int(y.sum()),
        "negative_samples": int(len(y)-y.sum()),
        "exploratory_cv": best
    }

    print("Selected experimental model:", chosen)

pd.DataFrame(results).to_csv(
    OUT / "model_comparison.csv", index=False
)

pd.DataFrame(fold_results).to_csv(
    OUT / "fold_metrics.csv", index=False
)

data.to_csv(
    OUT / "training_dataset.csv", index=False
)

summary = {
    "version": "V3.3",
    "annotation_count": len(labels),
    "usable_count": len(data),
    "features": COLUMNS,
    "seed": SEED,
    "models": trained,
    "class_distribution": {
        str(k): int(v)
        for k, v in labels.label.value_counts().items()
    },
    "annotation_sha256": hashlib.sha256(
        ANNOTATIONS.read_bytes()
    ).hexdigest(),
    "feature_sha256": hashlib.sha256(
        FEATURES.read_bytes()
    ).hexdigest(),
    "annotation_provenance":
        "AI-assisted visual annotations",
    "independent_test_performed": False,
    "local_accuracy_verified": False,
    "legal_status_verified": False,
    "production_ready": False
}

(OUT / "summary.json").write_text(
    json.dumps(summary, indent=2)
)

print("\n" + "=" * 65)
print("V3.3 TRAINING COMPLETE")
print("=" * 65)
print(json.dumps(summary, indent=2))
print("\nOutput:", OUT)
print("Original annotations: unchanged")
print("Independent accuracy: NOT VERIFIED")
