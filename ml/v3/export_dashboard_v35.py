"""
STARKSTELLAR V4.0
Versioned dashboard data export.
No model training or annotation changes.
"""

from pathlib import Path
from datetime import datetime

import json
import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio

from PIL import Image
from shapely.ops import transform
from shapely.geometry import mapping

ROOT = Path(__file__).resolve().parents[2]

RUN = (
    ROOT / "research_evidence/experiments/v3"
    / "classification/v35_20261206_000835_645592"
)

INFERENCE = RUN / "inference"

PACK = (
    ROOT / "uzspace_ch2_new_tashkent_pack"
    / "02_sentinel2"
)

OUT = ROOT / "app/intelligence-data/v35"

print("=" * 65)
print("STARKSTELLAR V4.0 | DASHBOARD EXPORT")
print("=" * 65)

df = gpd.read_file(
    INFERENCE / "classified_candidates.gpkg",
    layer="candidates"
)

summary = json.loads(
    (INFERENCE / "summary.json").read_text()
)

training = json.loads(
    (RUN / "summary.json").read_text()
)

assert len(df) == summary["total_candidates"]
assert df.site_id.is_unique
assert df.crs is not None
assert df.geometry.notna().all()

CLASS_NAMES = {
    "construction_candidate": "Construction candidate",
    "agricultural_change": "Agricultural change",
    "unresolved_change": "Unresolved change",
    "conflicting_evidence": "Conflicting evidence"
}

CLASS_ORDER = {
    "construction_candidate": 0,
    "conflicting_evidence": 1,
    "unresolved_change": 2,
    "agricultural_change": 3
}

assert set(df.experimental_class).issubset(CLASS_NAMES)

with rasterio.open(
    PACK / "s2_20230817_10m_6band.tif"
) as src:

    affine = src.transform
    crs = src.crs
    width = src.width
    height = src.height

    before = src.read([3, 2, 1]).astype(np.float32)
    valid_before = np.all(src.read_masks([3, 2, 1]) > 0, axis=0)

with rasterio.open(
    PACK / "s2_20250816_10m_6band.tif"
) as src:

    assert src.transform == affine
    assert src.crs == crs
    assert src.width == width
    assert src.height == height

    after = src.read([3, 2, 1]).astype(np.float32)
    valid_after = np.all(src.read_masks([3, 2, 1]) > 0, axis=0)

valid = valid_before & valid_after

valid &= np.isfinite(before).all(axis=0)
valid &= np.isfinite(after).all(axis=0)

assert valid.any()

before = before.transpose(1, 2, 0)
after = after.transpose(1, 2, 0)

sample = np.concatenate([
    before[valid][::10],
    after[valid][::10]
])

low, high = np.percentile(
    sample, [2, 98], axis=0
)

def render_rgb(image):

    scaled = np.clip(
        (image - low) / np.maximum(high - low, 1e-6),
        0, 1
    )

    scaled[~valid] = 0

    return Image.fromarray(
        (scaled * 255).astype(np.uint8)
    )

df = df.to_crs(crs)

df["class_order"] = df.experimental_class.map(
    CLASS_ORDER
)

df = df.sort_values(
    ["class_order", "construction_score", "site_id"],
    ascending=[True, False, True]
).reset_index(drop=True)

inverse = ~affine

def to_pixels(x, y, z=None):

    x = np.asarray(x)
    y = np.asarray(y)

    px = inverse.a*x + inverse.b*y + inverse.c
    py = inverse.d*x + inverse.e*y + inverse.f

    return px, py

centres = gpd.GeoSeries(
    df.geometry.representative_point(),
    crs=crs
).to_crs("EPSG:4326")

queue = []
outlines = []

for i, row in df.iterrows():

    pixel_geometry = transform(
        to_pixels, row.geometry
    )

    assert pixel_geometry.geom_type in (
        "Polygon", "MultiPolygon"
    )

    x0, y0, x1, y1 = pixel_geometry.bounds

    assert x0 >= -0.01 and y0 >= -0.01
    assert x1 <= width + 0.01
    assert y1 <= height + 0.01

    point = pixel_geometry.representative_point()

    label = CLASS_NAMES[row.experimental_class]

    record = {
        "site_id": str(row.site_id),
        "priority_rank": int(i+1),
        "area_m2": float(row.area_m2),
        "lat": float(centres.iloc[i].y),
        "lon": float(centres.iloc[i].x),
        "period_1": "2023-08-17",
        "period_2": "2025-08-16",
        "experimental_class": row.experimental_class,
        "class_label": label,
        "construction_score": float(row.construction_score),
        "agriculture_score": float(row.agriculture_score),
        "farm_context":
            row.experimental_class == "agricultural_change",
        "priority_reason":
            f"Experimental V3.5 ranking: {label}.",
        "evidence_note":
            "Model-based classification of spectral and spatial changes. "
            "Requires visual inspection.",
        "legal_status": "unverified",
        "model_version": "V3.5"
    }

    queue.append(record)

    outlines.append({
        "site_id": record["site_id"],
        "farm_context": record["farm_context"],
        "experimental_class": record["experimental_class"],
        "x": float(point.x),
        "y": float(point.y),
        "geometry": mapping(pixel_geometry)
    })

assert len(queue) == len(outlines) == 9197

counts = df.experimental_class.value_counts().to_dict()

for item in summary["classifications"]:

    assert counts[item["class"]] == item["candidates"]

OUT.mkdir(parents=True, exist_ok=True)

render_rgb(before).save(OUT / "before.png")
render_rgb(after).save(OUT / "after.png")

def save_json(name, data):

    (OUT / name).write_text(
        json.dumps(
            data,
            separators=(",", ":"),
            allow_nan=False
        )
    )

save_json("review_queue.json", queue)

save_json("display_sites_pixels.json", {
    "width": width,
    "height": height,
    "sites": outlines
})

save_json("summary.json", summary)
save_json("training_summary.json", training)

pd.DataFrame(queue).to_csv(
    OUT / "review_queue.csv",
    index=False
)

pd.DataFrame(summary["classifications"]).to_csv(
    OUT / "classification_summary.csv",
    index=False
)

pd.DataFrame([
    {
        "metric": "candidate_change_total_area_ha",
        "value": float(df.area_m2.sum())
    },
    {
        "metric": "candidate_count",
        "value": len(queue)
    }
]).to_csv(
    OUT / "summary_metrics.csv",
    index=False
)

save_json("metadata.json", {
    "model_version": "V3.5",
    "platform_version": "V4.0",
    "source_run": RUN.name,
    "exported_at": datetime.now().isoformat(),
    "experimental": True,
    "scores_calibrated": False,
    "independent_accuracy_verified": False,
    "legal_status_verified": False
})

print("\nEXPORTED CLASS DISTRIBUTION")

for name, count in counts.items():
    print(name, ":", count)

print("\nImage dimensions:", width, "x", height)
print("Raster CRS:", crs)
print("Coordinate conversion: PASS")
print("Candidate ID uniqueness: PASS")
print("Class conservation: PASS")
print("Original research files: unchanged")
print("Training annotations: unchanged")
print("\nDASHBOARD EXPORT COMPLETE")
print("Output:", OUT)
