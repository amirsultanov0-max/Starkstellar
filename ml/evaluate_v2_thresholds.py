from pathlib import Path

import csv
import json
import numpy as np
import torch

from data.oscd_dataset import OSCDDataset
from models.siamese_unet import SiameseUNet
from models.metrics import calculate_metrics

from train_v2 import positions


ROOT = Path(__file__).resolve().parents[1]

RUN_ID = "v2_training_20261205_202054_377246"

CHECKPOINT = (
    ROOT / "ml/checkpoints" / RUN_ID / "best.pt"
)

OUTPUT = (
    ROOT / "research_evidence/experiments"
    / RUN_ID / "threshold_analysis"
)

OUTPUT.mkdir(parents=True, exist_ok=True)

device = torch.device("mps")

checkpoint = torch.load(
    CHECKPOINT,
    map_location="cpu",
    weights_only=True
)

assert checkpoint["mode"] == "training"

model = SiameseUNet()
model.load_state_dict(
    checkpoint["model_state_dict"]
)

model.to(device)
model.eval()

dataset = OSCDDataset(
    root=ROOT / "ml/data/processed/oscd",
    split="validation",
    patch_size=64,
    stride=64
)

scenes = {}

print("=" * 70)
print("STARKSTELLAR V2 | THRESHOLD ANALYSIS")
print("=" * 70)

print("Checkpoint epoch:", checkpoint["epoch"])
print("Official test dataset: UNTOUCHED")

with torch.no_grad():

    for city, scene in dataset.scenes.items():

        before, after, labels = scene
        h, w = labels.shape

        probability_sum = np.zeros(
            (h, w), dtype=np.float32
        )

        coverage = np.zeros(
            (h, w), dtype=np.uint16
        )

        coords = [
            (y, x)
            for y in positions(h, 64, 64)
            for x in positions(w, 64, 64)
        ]

        for start in range(0, len(coords), 16):

            batch = coords[start:start+16]

            a = torch.from_numpy(np.stack([
                before[:, y:y+64, x:x+64]
                for y, x in batch
            ])).float().to(device)

            b = torch.from_numpy(np.stack([
                after[:, y:y+64, x:x+64]
                for y, x in batch
            ])).float().to(device)

            logits = model(a, b)

            probabilities = (
                torch.sigmoid(logits)
                .cpu().numpy()[:, 0]
            )

            for (y, x), prediction in zip(
                batch, probabilities
            ):

                probability_sum[
                    y:y+64, x:x+64
                ] += prediction

                coverage[
                    y:y+64, x:x+64
                ] += 1

        assert np.all(coverage > 0)

        scores = probability_sum / coverage

        scenes[city] = (
            scores,
            np.asarray(labels) == 1
        )

        np.save(
            OUTPUT / f"{city}_probabilities.npy",
            scores.astype(np.float32)
        )

        print(f"\n{city.upper()}")
        print("Pixels:", labels.size)
        print("Mean score:", scores.mean())
        print(
            "Score percentiles:",
            np.percentile(
                scores, [1, 25, 50, 75, 95, 99]
            ).round(4)
        )


results = []

print("\nTHRESHOLD PERFORMANCE")
print("-" * 70)

print(
    f"{'Threshold':>10} "
    f"{'Precision':>12} "
    f"{'Recall':>12} "
    f"{'F1':>12} "
    f"{'IoU':>12}"
)

for threshold in np.arange(0.05, 1.0, 0.025):

    threshold = round(float(threshold), 3)

    counts = dict(tp=0, fp=0, fn=0, tn=0)

    per_city = {}

    for city, (scores, truth) in scenes.items():

        prediction = scores >= threshold

        city_counts = {
            "tp": int((prediction & truth).sum()),
            "fp": int((prediction & ~truth).sum()),
            "fn": int((~prediction & truth).sum()),
            "tn": int((~prediction & ~truth).sum())
        }

        for key in counts:
            counts[key] += city_counts[key]

        per_city[city] = calculate_metrics(
            city_counts
        )

    metrics = calculate_metrics(counts)

    row = {
        "threshold": threshold,
        **metrics,
        **counts
    }

    results.append(row)

    print(
        f"{threshold:10.3f} "
        f"{metrics['precision']:12.2%} "
        f"{metrics['recall']:12.2%} "
        f"{metrics['f1']:12.2%} "
        f"{metrics['iou']:12.2%}"
    )

best = max(results, key=lambda r: r["f1"])

baseline = next(
    r for r in results
    if r["threshold"] == 0.5
)

with (OUTPUT / "threshold_metrics.csv").open(
    "w", newline=""
) as f:

    writer = csv.DictWriter(
        f, fieldnames=list(results[0])
    )

    writer.writeheader()
    writer.writerows(results)

summary = {
    "run_id": RUN_ID,
    "checkpoint_epoch": checkpoint["epoch"],
    "split": "validation",
    "baseline": baseline,
    "best_validation_threshold": best,
    "official_test_used": False
}

(OUTPUT / "summary.json").write_text(
    json.dumps(summary, indent=2)
)

for city, (scores, truth) in scenes.items():

    np.save(
        OUTPUT / f"{city}_prediction.npy",
        (scores >= best["threshold"]).astype(
            np.uint8
        )
    )

print("\n" + "=" * 70)
print("ANALYSIS COMPLETE")
print("Original F1:", f"{baseline['f1']:.2%}")
print("Best threshold:", best["threshold"])
print("Optimised validation F1:", f"{best['f1']:.2%}")
print("Precision:", f"{best['precision']:.2%}")
print("Recall:", f"{best['recall']:.2%}")
print("IoU:", f"{best['iou']:.2%}")
print("Evidence:", OUTPUT)
print("=" * 70)
