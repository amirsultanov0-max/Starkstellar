from pathlib import Path
import json

import numpy as np
import geopandas as gpd
import rasterio

from rasterio.features import rasterize

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.patches import Patch

ROOT = Path(__file__).resolve().parents[2]

OUT = (
    ROOT / "research_evidence/experiments/v3"
    / "classification"
    / "v35_20261206_000835_645592"
    / "inference"
)

df = gpd.read_file(
    OUT / "classified_candidates.gpkg",
    layer="candidates"
)

summary = json.loads(
    (OUT / "summary.json").read_text()
)

assert len(df) == summary["total_candidates"]

def locate(name):
    files = list(ROOT.rglob(name))
    assert len(files) == 1, files
    return files[0]

with rasterio.open(
    locate("s2_20230817_10m_6band.tif")
) as src:
    before = src.read([3,2,1]).astype(
        np.float32
    ).transpose(1,2,0)

    transform = src.transform
    crs = src.crs
    shape = src.shape

with rasterio.open(
    locate("s2_20250816_10m_6band.tif")
) as src:
    assert src.transform == transform
    assert src.crs == crs
    assert src.shape == shape

    after = src.read([3,2,1]).astype(
        np.float32
    ).transpose(1,2,0)

ids_file = (
    ROOT / "research_evidence/experiments/v3"
    / "candidate_generation/candidate_ids.tif"
)

with rasterio.open(ids_file) as src:
    assert src.transform == transform
    assert src.crs == crs
    valid = src.read(1) >= 0

df = df.to_crs(crs)

values = np.concatenate([
    before[valid][::10],
    after[valid][::10]
])

low, high = np.percentile(
    values, [2,98], axis=0
)

scale = np.maximum(high-low, 1e-6)

before = np.clip(
    (before-low)/scale, 0, 1
)

after = np.clip(
    (after-low)/scale, 0, 1
)

before[~valid] = 0
after[~valid] = 0

COLORS = {
    "construction_candidate": [1.0,0.15,0.10],
    "agricultural_change": [0.15,0.90,0.35],
    "unresolved_change": [0.85,0.75,0.35],
    "conflicting_evidence": [0.65,0.30,0.90]
}

masks = {}

for name, color in COLORS.items():

    group = df[
        df.experimental_class == name
    ]

    if len(group):

        mask = rasterize(
            [(g,1) for g in group.geometry],
            out_shape=shape,
            transform=transform,
            dtype="uint8"
        ).astype(bool)

    else:
        mask = np.zeros(shape, dtype=bool)

    mask &= valid

    assert int(mask.sum()) == int(
        group.pixel_count.sum()
    )

    masks[name] = mask

    print(
        name,
        "| candidates:", len(group),
        "| pixels:", int(mask.sum())
    )

def overlay(names):

    result = after.copy()

    for name in names:

        mask = masks[name]

        color = np.array(
            COLORS[name], dtype=np.float32
        )

        result[mask] = (
            0.30 * result[mask]
            + 0.70 * color
        )

    return result

fig, axes = plt.subplots(
    2,3,
    figsize=(20,13),
    constrained_layout=True
)

panels = [
    (before, "August 2023"),
    (after, "August 2025"),
    (overlay(list(COLORS)), "All classified changes"),
    (
        overlay(["construction_candidate"]),
        "Construction candidates"
    ),
    (
        overlay(["agricultural_change"]),
        "Agricultural changes"
    ),
    (
        overlay(["unresolved_change"]),
        "Unresolved changes"
    )
]

for ax,(image,title) in zip(
    axes.flat,panels
):
    ax.imshow(image)
    ax.set_title(title,fontsize=15)
    ax.axis("off")

fig.suptitle(
    "STARKSTELLAR | INTELLIGENT CHANGE CLASSIFICATION\n"
    "New Tashkent — 2023 / 2025 — V3.5 Experimental",
    fontsize=22,
    fontweight="bold"
)

fig.legend(
    handles=[
        Patch(
            color=COLORS["construction_candidate"],
            label="Construction candidates"
        ),
        Patch(
            color=COLORS["agricultural_change"],
            label="Agricultural changes"
        ),
        Patch(
            color=COLORS["unresolved_change"],
            label="Unresolved changes"
        )
    ],
    loc="lower center",
    ncol=3,
    fontsize=12
)

output = OUT / "classification_analysis.png"

fig.savefig(
    output,
    dpi=180,
    bbox_inches="tight"
)

plt.close(fig)

print("\nVISUALISATION COMPLETE")
print("Pixel conservation: PASS")
print("Output:",output)
