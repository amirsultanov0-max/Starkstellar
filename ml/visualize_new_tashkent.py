from pathlib import Path
import json

import numpy as np
import rasterio
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]

RUN = (
    ROOT / "research_evidence/experiments"
    / "v24_training_20261205_203658_826631"
    / "new_tashkent_transfer"
    / "20261205_221824"
)

summary = json.loads(
    (RUN / "summary.json").read_text()
)


def locate(name):

    files = list(ROOT.rglob(name))

    if len(files) != 1:
        raise RuntimeError(
            f"Expected one source: {name}"
        )

    return files[0]


with rasterio.open(
    locate("s2_20230817_10m_6band.tif")
) as src:

    before = src.read([3, 2, 1]).astype(
        np.float32
    ).transpose(1, 2, 0)


with rasterio.open(
    locate("s2_20250816_10m_6band.tif")
) as src:

    after = src.read([3, 2, 1]).astype(
        np.float32
    ).transpose(1, 2, 0)


scores = np.load(RUN / "change_scores.npy")

prediction = np.load(
    RUN / "change_mask.npy"
).astype(bool)

valid = np.load(
    RUN / "valid_mask.npy"
).astype(bool)

assert scores.shape == valid.shape
assert prediction.shape == valid.shape
assert before.shape[:2] == valid.shape
assert after.shape[:2] == valid.shape

assert prediction.sum() == summary[
    "predicted_changed_pixels"
]

# Shared RGB display stretch.
# Does not modify the model inputs.

combined = np.concatenate([
    before[valid][::10],
    after[valid][::10]
])

low = np.percentile(combined, 2, axis=0)
high = np.percentile(combined, 98, axis=0)

scale = np.maximum(high - low, 1e-6)

before = np.clip(
    (before - low) / scale, 0, 1
)

after = np.clip(
    (after - low) / scale, 0, 1
)

before[~valid] = 0
after[~valid] = 0

overlay = after.copy()

green = np.array(
    [0.1, 1.0, 0.45],
    dtype=np.float32
)

overlay[prediction] = (
    0.45 * after[prediction]
    + 0.55 * green
)

masked_scores = np.ma.masked_where(
    ~valid, scores
)

masked_prediction = np.ma.masked_where(
    ~valid, prediction
)

fig, axes = plt.subplots(
    2, 3,
    figsize=(20, 13),
    constrained_layout=True
)

panels = [
    (before, "August 2023", None),
    (after, "August 2025", None),
    (masked_scores, "AI change scores", "magma"),
    (masked_prediction, "AI detection mask", "gray"),
    (overlay, "Predicted changes on 2025 imagery", None),
    (valid, "Valid observation coverage", "gray")
]

for ax, (image, title, palette) in zip(
    axes.flat, panels
):

    if palette:

        im = ax.imshow(
            image,
            cmap=palette,
            vmin=0,
            vmax=1,
            interpolation="nearest"
        )

        if title == "AI change scores":

            fig.colorbar(
                im,
                ax=ax,
                fraction=0.046
            )

    else:

        ax.imshow(image)

    ax.set_title(title, fontsize=15)
    ax.axis("off")

fig.suptitle(
    "STARKSTELLAR | NEW TASHKENT\n"
    "V2.4 — Experimental AI change detection\n"
    "17 August 2023 — 16 August 2025",
    fontsize=22,
    fontweight="bold"
)

fig.text(
    0.5, 0.005,
    "526.86 km² analysed | "
    "641,468 predicted changed pixels | "
    "Local accuracy not yet verified",
    ha="center",
    fontsize=12
)

output = RUN / "new_tashkent_analysis.png"

fig.savefig(
    output,
    dpi=180,
    bbox_inches="tight"
)

plt.close(fig)

print("=" * 60)
print("NEW TASHKENT VISUALISATION COMPLETE")
print("Predicted changed pixels:", int(prediction.sum()))
print("Saved:", output)
print("=" * 60)
