"""
Starkstellar V3 — Spatial agreement analysis.

Compare actual mathematical detection polygons
against our trained V2.4 neural network.

Agreement is not ground truth or accuracy.
"""

from pathlib import Path
import json

import numpy as np
import geopandas as gpd
import rasterio

from rasterio.features import rasterize

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

from matplotlib.colors import ListedColormap
from matplotlib.patches import Patch


ROOT = Path(__file__).resolve().parents[1]

AI = (
    ROOT / "research_evidence/experiments"
    / "v24_training_20261205_203658_826631"
    / "new_tashkent_transfer"
    / "20261205_221824"
)

V0 = ROOT / "outputs/candidate_sites.gpkg"

OUTPUT = AI / "engine_comparison"

OUTPUT.mkdir(parents=True, exist_ok=True)

if not V0.exists():
    raise FileNotFoundError(V0)

print("=" * 65)
print("STARKSTELLAR V3 | DETECTOR AGREEMENT")
print("=" * 65)

with rasterio.open(
    AI / "ai_change_mask.tif"
) as src:

    raw = src.read(1)

    valid = raw != 255
    neural = (raw == 1) & valid

    profile = src.profile.copy()
    transform = src.transform
    crs = src.crs
    shape = raw.shape

assert np.isin(raw, [0, 1, 255]).all()

assert crs.is_projected

assert crs.linear_units.lower() in (
    "metre", "meter", "metres", "meters", "m"
)

sites = gpd.read_file(V0)

assert sites.crs is not None

sites = sites.to_crs(crs)

sites = sites[
    sites.geometry.notna()
    & ~sites.geometry.is_empty
].copy()

assert sites.geometry.is_valid.all()
assert len(sites) > 0

mathematical = rasterize(
    [
        (geometry, 1)
        for geometry in sites.geometry
    ],
    out_shape=shape,
    transform=transform,
    fill=0,
    dtype="uint8",
    all_touched=False
).astype(bool)

mathematical &= valid

both = mathematical & neural
math_only = mathematical & ~neural & valid
ai_only = neural & ~mathematical & valid
neither = ~mathematical & ~neural & valid

union = mathematical | neural

comparison = np.zeros(
    shape, dtype=np.uint8
)

comparison[math_only] = 1
comparison[ai_only] = 2
comparison[both] = 3
comparison[~valid] = 255

pixel_area = abs(
    transform.a * transform.e
    - transform.b * transform.d
)

def area_ha(mask):

    return float(
        mask.sum() * pixel_area / 10000
    )

summary = {
    "mathematical_polygon_count": len(sites),
    "valid_pixels": int(valid.sum()),
    "math_pixels": int(mathematical.sum()),
    "ai_pixels": int(neural.sum()),
    "both_pixels": int(both.sum()),
    "math_only_pixels": int(math_only.sum()),
    "ai_only_pixels": int(ai_only.sum()),
    "neither_pixels": int(neither.sum()),
    "math_area_ha": area_ha(mathematical),
    "ai_area_ha": area_ha(neural),
    "agreement_area_ha": area_ha(both),
    "math_only_area_ha": area_ha(math_only),
    "ai_only_area_ha": area_ha(ai_only),
    "union_area_ha": area_ha(union),
    "detector_spatial_iou": (
        float(both.sum() / union.sum())
        if union.any() else None
    ),
    "local_accuracy_verified": False,
    "legal_status_verified": False
}

assert (
    both.sum()
    + math_only.sum()
    + ai_only.sum()
    + neither.sum()
    == valid.sum()
)

profile.update(
    dtype="uint8",
    nodata=255,
    count=1,
    compress="deflate"
)

with rasterio.open(
    OUTPUT / "detector_agreement.tif",
    "w",
    **profile
) as dst:

    dst.write(comparison, 1)

np.save(
    OUTPUT / "agreement_classes.npy",
    comparison
)

(OUTPUT / "summary.json").write_text(
    json.dumps(summary, indent=2)
)

colors = [
    "#202823",
    "#4d9be6",
    "#e6a04d",
    "#45cf87"
]

cmap = ListedColormap(colors)

fig, axes = plt.subplots(
    1, 3,
    figsize=(20, 9),
    constrained_layout=True
)

axes[0].imshow(
    np.ma.masked_where(~valid, mathematical),
    cmap="gray", vmin=0, vmax=1
)

axes[0].set_title("V0 — Mathematical")

axes[1].imshow(
    np.ma.masked_where(~valid, neural),
    cmap="gray", vmin=0, vmax=1
)

axes[1].set_title("V2.4 — Neural network")

axes[2].imshow(
    np.ma.masked_where(
        ~valid, comparison
    ),
    cmap=cmap,
    vmin=0, vmax=3,
    interpolation="nearest"
)

axes[2].set_title("Spatial agreement")

for ax in axes:
    ax.axis("off")

axes[2].legend(
    handles=[
        Patch(
            color=colors[1],
            label="Mathematical only"
        ),
        Patch(
            color=colors[2],
            label="AI only"
        ),
        Patch(
            color=colors[3],
            label="Both detectors"
        ),
        Patch(
            color=colors[0],
            label="Neither detector"
        )
    ],
    loc="upper center",
    bbox_to_anchor=(0.5, -0.02),
    ncol=2
)

fig.suptitle(
    "STARKSTELLAR | NEW TASHKENT\n"
    "Mathematical and neural detector comparison",
    fontsize=20,
    fontweight="bold"
)

fig.savefig(
    OUTPUT / "detector_comparison.png",
    dpi=180,
    bbox_inches="tight"
)

plt.close(fig)

print(json.dumps(summary, indent=2))

print("\nCOMPARISON COMPLETE")
print("Output:", OUTPUT)
print("Agreement does not establish accuracy.")
