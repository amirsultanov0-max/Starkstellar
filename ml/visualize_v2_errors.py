"""
Starkstellar — supervised model error analysis.

Uses actual saved V2.1 validation predictions.
No retraining or synthetic results.
"""

from pathlib import Path
import json

import numpy as np
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

from matplotlib.colors import ListedColormap
from matplotlib.patches import Patch


ROOT = Path(__file__).resolve().parents[1]

DATA = ROOT / "ml/data/processed/oscd"

RUN = (
    ROOT / "research_evidence/experiments"
    / "v2_training_20261205_202054_377246"
)

SOURCE = RUN / "threshold_analysis"
OUTPUT = RUN / "visual_error_analysis"

OUTPUT.mkdir(parents=True, exist_ok=True)

summary = json.loads(
    (SOURCE / "summary.json").read_text()
)

threshold = summary[
    "best_validation_threshold"
]["threshold"]

splits = json.loads(
    (DATA / "splits.json").read_text()
)


def rgb_pair(before, after):

    # Input bands: B02, B03, B04, B08, B11, B12.
    # RGB display: B04, B03, B02.

    a = before[[2, 1, 0]].transpose(1, 2, 0)
    b = after[[2, 1, 0]].transpose(1, 2, 0)

    # Shared display stretch for both dates.
    # Does not alter model inputs.

    combined = np.concatenate([
        a.reshape(-1, 3),
        b.reshape(-1, 3)
    ], axis=0)

    low = np.percentile(combined, 2, axis=0)
    high = np.percentile(combined, 98, axis=0)

    scale = np.maximum(high - low, 1e-6)

    return (
        np.clip((a - low) / scale, 0, 1),
        np.clip((b - low) / scale, 0, 1)
    )


def analyse(city):

    before = np.load(
        DATA / "images" / city / "before.npy"
    )

    after = np.load(
        DATA / "images" / city / "after.npy"
    )

    truth = np.load(
        DATA / "labels" / f"{city}.npy"
    ) == 1

    scores = np.load(
        SOURCE / f"{city}_probabilities.npy"
    )

    assert scores.shape == truth.shape

    prediction = scores >= threshold

    tp = prediction & truth
    fp = prediction & ~truth
    fn = ~prediction & truth
    tn = ~prediction & ~truth

    errors = np.zeros(
        truth.shape, dtype=np.uint8
    )

    errors[tp] = 1
    errors[fp] = 2
    errors[fn] = 3

    colors = [
        "#202a24",
        "#45c48a",
        "#ef6057",
        "#4d9bf5"
    ]

    cmap = ListedColormap(colors)

    rgb_before, rgb_after = rgb_pair(
        before, after
    )

    counts = {
        "tp": int(tp.sum()),
        "fp": int(fp.sum()),
        "fn": int(fn.sum()),
        "tn": int(tn.sum())
    }

    fig, axes = plt.subplots(
        2, 3, figsize=(16, 11),
        constrained_layout=True
    )

    panels = [
        (rgb_before, "Before observation", None),
        (rgb_after, "After observation", None),
        (truth, "Reference change mask", "gray"),
        (prediction, "Model prediction", "gray"),
        (scores, "Model change scores", "magma"),
        (errors, "Spatial error analysis", cmap)
    ]

    for ax, (image, title, palette) in zip(
        axes.flat, panels
    ):

        if title == "Spatial error analysis":

            ax.imshow(
                image, cmap=palette,
                vmin=0, vmax=3,
                interpolation="nearest"
            )

        elif palette is not None:

            im = ax.imshow(
                image,
                cmap=palette,
                vmin=0, vmax=1,
                interpolation="nearest"
            )

            if title == "Model change scores":
                fig.colorbar(
                    im, ax=ax, fraction=0.046
                )

        else:
            ax.imshow(image)

        ax.set_title(title, fontsize=13)
        ax.axis("off")

    fig.suptitle(
        f"STARKSTELLAR | {city.upper()}\n"
        f"V2.1 validation | Threshold {threshold}",
        fontsize=18,
        fontweight="bold"
    )

    axes[1, 2].legend(
        handles=[
            Patch(color=colors[1], label="True positive"),
            Patch(color=colors[2], label="False positive"),
            Patch(color=colors[3], label="False negative"),
            Patch(color=colors[0], label="True negative")
        ],
        loc="upper center",
        bbox_to_anchor=(0.5, -0.02),
        ncol=2,
        fontsize=9
    )

    fig.savefig(
        OUTPUT / f"{city}_analysis.png",
        dpi=180,
        bbox_inches="tight"
    )

    plt.close(fig)

    print(f"\nCITY: {city.upper()}")

    for key, value in counts.items():
        print(f"  {key.upper()}: {value:,}")

    print(
        "  Saved:",
        OUTPUT / f"{city}_analysis.png"
    )

    return counts


report = {}

for city in splits["validation"]:

    report[city] = analyse(city)

(OUTPUT / "error_counts.json").write_text(
    json.dumps({
        "model": "V2.1",
        "threshold": threshold,
        "split": "validation",
        "cities": report
    }, indent=2)
)

print("\nVISUAL ERROR ANALYSIS COMPLETE")
print("Output:", OUTPUT)
