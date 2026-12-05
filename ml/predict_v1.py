from pathlib import Path

import numpy as np
import rasterio
import torch
import torch.nn as nn
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "uzspace_ch2_new_tashkent_pack/02_sentinel2"
OUTPUT = ROOT / "ml/experiments/v1_inference"
OUTPUT.mkdir(parents=True, exist_ok=True)

PATCH = 64
STRIDE = 16
BATCH = 32

device = torch.device(
    "mps" if torch.backends.mps.is_available()
    else "cpu"
)


class StarkstellarV1(nn.Module):

    def __init__(self):
        super().__init__()

        self.encoder = nn.Sequential(
            nn.Conv2d(6, 16, 3, padding=1),
            nn.BatchNorm2d(16),
            nn.ReLU(),
            nn.MaxPool2d(2),

            nn.Conv2d(16, 32, 3, padding=1),
            nn.BatchNorm2d(32),
            nn.ReLU(),
            nn.MaxPool2d(2),

            nn.Conv2d(32, 64, 3, padding=1),
            nn.BatchNorm2d(64),
            nn.ReLU(),
            nn.MaxPool2d(2),
        )

        self.classifier = nn.Sequential(
            nn.AdaptiveMaxPool2d(1),
            nn.Flatten(),
            nn.Linear(64, 32),
            nn.ReLU(),
            nn.Dropout(0.1),
            nn.Linear(32, 1),
        )

    def forward(self, a, b):
        fa = self.encoder(a)
        fb = self.encoder(b)
        difference = torch.abs(fa - fb)
        return self.classifier(difference).squeeze(1)


print("Device:", device)

model = StarkstellarV1().to(device)

checkpoint = torch.load(
    ROOT / "ml/checkpoints/starkstellar_v1_best.pt",
    map_location="cpu",
    weights_only=True,
)

model.load_state_dict(checkpoint["model_state_dict"])
model.eval()

print("Checkpoint loaded")
print("Checkpoint epoch:", checkpoint["epoch"])
print("Parameters:", checkpoint["parameters"])

with rasterio.open(
    DATA / "s2_20230817_10m_6band.tif"
) as src:

    before = np.clip(
        src.read().astype(np.float32) / 10000,
        0, 1
    )

    profile = src.profile.copy()

with rasterio.open(
    DATA / "s2_20250816_10m_6band.tif"
) as src:

    after = np.clip(
        src.read().astype(np.float32) / 10000,
        0, 1
    )

    assert src.crs == profile["crs"]
    assert src.transform == profile["transform"]

valid = np.load(ROOT / "ml/data/valid_mask.npy")

assert before.shape == after.shape
assert valid.shape == before.shape[1:]

_, height, width = before.shape

score_sum = np.zeros((height, width), dtype=np.float32)
score_count = np.zeros((height, width), dtype=np.uint16)


def starts(length):
    positions = list(range(0, length - PATCH + 1, STRIDE))
    if positions[-1] != length - PATCH:
        positions.append(length - PATCH)
    return positions


positions = []

for r in starts(height):
    for c in starts(width):

        mask = valid[r:r+PATCH, c:c+PATCH]

        if mask.all():
            positions.append((r, c))

print("Valid inference patches:", len(positions))
print("Starting real-image inference", flush=True)

with torch.inference_mode():

    for start in range(0, len(positions), BATCH):

        batch = positions[start:start+BATCH]

        a = np.stack([
            before[:, r:r+PATCH, c:c+PATCH]
            for r, c in batch
        ])

        b = np.stack([
            after[:, r:r+PATCH, c:c+PATCH]
            for r, c in batch
        ])

        logits = model(
            torch.from_numpy(a).to(device),
            torch.from_numpy(b).to(device),
        )

        scores = torch.sigmoid(logits).cpu().numpy()

        for (r, c), score in zip(batch, scores):

            score_sum[r:r+PATCH, c:c+PATCH] += score
            score_count[r:r+PATCH, c:c+PATCH] += 1

        if start % (BATCH * 50) == 0:
            print(
                f"Processed {min(start+BATCH, len(positions))}"
                f"/{len(positions)} patches",
                flush=True
            )

covered = valid & (score_count > 0)

heatmap = np.full(
    (height, width), np.nan, dtype=np.float32
)

heatmap[covered] = (
    score_sum[covered] / score_count[covered]
)

assert covered.any(), "No valid predictions"

values = heatmap[covered]

print("\nREAL IMAGE INFERENCE SUMMARY")
print("Minimum score:", values.min())
print("Maximum score:", values.max())
print("Mean score:", values.mean())
print("Median score:", np.median(values))
print("Coverage:", covered.sum() / valid.sum())

for threshold in [0.5, 0.7, 0.9, 0.95]:
    print(
        f"Score >= {threshold}:",
        round(float((values >= threshold).mean()) * 100, 2),
        "%"
    )

profile.update(
    count=1,
    dtype="float32",
    nodata=-9999,
    compress="deflate",
)

with rasterio.open(
    OUTPUT / "change_scores.tif", "w", **profile
) as dst:

    dst.write(
        np.where(covered, heatmap, -9999).astype(np.float32),
        1
    )

np.save(OUTPUT / "change_scores.npy", heatmap)


def rgb(image):
    result = image[[2, 1, 0]].transpose(1, 2, 0)
    return np.clip(
        (result - 0.015) / 0.28, 0, 1
    ) ** 0.8


fig, axes = plt.subplots(1, 3, figsize=(21, 8))

axes[0].imshow(rgb(before))
axes[0].set_title("2023 - Before")

axes[1].imshow(rgb(after))
axes[1].set_title("2025 - After")

axes[2].imshow(rgb(after))

im = axes[2].imshow(
    heatmap,
    cmap="turbo",
    alpha=0.65,
    vmin=0,
    vmax=1,
)

axes[2].set_title("Starkstellar V1 - Change scores")

for ax in axes:
    ax.axis("off")

fig.colorbar(
    im,
    ax=axes[2],
    fraction=0.046,
    label="Synthetic-trained model score"
)

plt.savefig(
    OUTPUT / "inference_comparison.png",
    dpi=160,
    bbox_inches="tight"
)

plt.close()

print("\nINFERENCE COMPLETE")
print("Results:", OUTPUT)
