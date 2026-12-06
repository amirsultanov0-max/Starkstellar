"""
STARKSTELLAR V3.0
Unified Geospatial Candidate Generator.

Combines mathematical and neural detections.
Preserves detection provenance.
Does not establish construction or legal status.
"""

from pathlib import Path
from datetime import datetime, timezone

import json
import time

import numpy as np
import geopandas as gpd
import rasterio

from scipy import ndimage
from rasterio.features import shapes
from shapely.geometry import shape
from shapely.ops import unary_union


ROOT = Path(__file__).resolve().parents[2]

SOURCE = (
    ROOT / "research_evidence/experiments"
    / "v24_training_20261205_203658_826631"
    / "new_tashkent_transfer"
    / "20261205_221824"
)

OUTPUT = (
    ROOT / "research_evidence/experiments/v3"
    / "candidate_generation"
)

OUTPUT.mkdir(parents=True, exist_ok=True)

AGREEMENT = (
    SOURCE / "engine_comparison"
    / "detector_agreement.tif"
)

SCORES = SOURCE / "ai_change_scores.tif"

MIN_AREA_M2 = 1000.0

started = time.perf_counter()

print("=" * 70)
print("STARKSTELLAR V3.0")
print("UNIFIED GEOSPATIAL CANDIDATE GENERATOR")
print("=" * 70)


with rasterio.open(AGREEMENT) as src:

    agreement = src.read(1)

    transform = src.transform
    crs = src.crs
    profile = src.profile.copy()


with rasterio.open(SCORES) as src:

    assert src.transform == transform
    assert src.crs == crs
    assert src.shape == agreement.shape

    scores = src.read(1)


assert np.isin(
    agreement, [0, 1, 2, 3, 255]
).all()

assert crs.is_projected

assert crs.linear_units.lower() in (
    "metre", "meter", "metres", "meters", "m"
)

valid = agreement != 255

assert np.isfinite(scores[valid]).all()

assert (
    (scores[valid] >= 0)
    & (scores[valid] <= 1)
).all()

math_mask = (
    np.isin(agreement, [1, 3]) & valid
)

ai_mask = (
    np.isin(agreement, [2, 3]) & valid
)

both_mask = agreement == 3

union = math_mask | ai_mask

pixel_area = abs(
    transform.a * transform.e
    - transform.b * transform.d
)

print("Raster dimensions:", agreement.shape)
print("CRS:", crs)
print("Valid pixels:", f"{valid.sum():,}")
print("Mathematical pixels:", f"{math_mask.sum():,}")
print("Neural pixels:", f"{ai_mask.sum():,}")
print("Agreement pixels:", f"{both_mask.sum():,}")
print("Union pixels:", f"{union.sum():,}")


# Four-neighbour connectivity avoids merging
# regions touching only at diagonal corners.

structure = ndimage.generate_binary_structure(
    2, 1
)

labels, count = ndimage.label(
    union,
    structure=structure
)

labels = labels.astype(np.int32)

assert np.array_equal(labels > 0, union)

print("\nConnected regions:", f"{count:,}")


# Vectorised pixel statistics.

ids = np.arange(count + 1)

sizes = np.bincount(
    labels.ravel(),
    minlength=count + 1
)

math_counts = np.bincount(
    labels[math_mask],
    minlength=count + 1
)

ai_counts = np.bincount(
    labels[ai_mask],
    minlength=count + 1
)

both_counts = np.bincount(
    labels[both_mask],
    minlength=count + 1
)

score_sums = np.bincount(
    labels[union],
    weights=scores[union],
    minlength=count + 1
)

score_max = ndimage.maximum(
    scores,
    labels=labels,
    index=ids[1:]
)


# Generate geographical polygons.

geometries = {}

for geometry, value in shapes(
    labels,
    mask=union,
    transform=transform,
    connectivity=4
):

    cid = int(value)

    geometries.setdefault(
        cid, []
    ).append(shape(geometry))


records = []

for cid in range(1, count + 1):

    if cid not in geometries:
        raise RuntimeError(
            f"Missing geometry: {cid}"
        )

    parts = geometries[cid]

    geom = (
        parts[0]
        if len(parts) == 1
        else unary_union(parts)
    )

    if not geom.is_valid:
        from shapely import make_valid
        geom = make_valid(geom)

    if geom.is_empty:
        raise RuntimeError(
            f"Empty geometry: {cid}"
        )

    pixels = int(sizes[cid])

    area = float(pixels * pixel_area)

    assert np.isclose(
        geom.area, area,
        rtol=1e-6,
        atol=1e-4
    )

    perimeter = float(geom.length)

    compactness = (
        4 * np.pi * area / perimeter**2
        if perimeter > 0 else 0
    )

    rectangle = geom.minimum_rotated_rectangle

    rectangularity = (
        area / rectangle.area
        if rectangle.area > 0 else 0
    )

    mp = int(math_counts[cid])
    ap = int(ai_counts[cid])
    bp = int(both_counts[cid])

    assert mp + ap - bp == pixels

    if mp and ap:
        source = "mixed"
    elif mp:
        source = "mathematical_only"
    else:
        source = "neural_only"

    records.append({
        "site_id": f"STK-{cid:06d}",
        "component_id": cid,
        "source": source,
        "pixel_count": pixels,
        "area_m2": area,
        "area_ha": area / 10000,
        "perimeter_m": perimeter,
        "compactness": float(compactness),
        "rectangularity": float(rectangularity),
        "math_pixels": mp,
        "ai_pixels": ap,
        "agreement_pixels": bp,
        "math_fraction": mp / pixels,
        "ai_fraction": ap / pixels,
        "agreement_fraction": bp / pixels,
        "ai_mean_score": (
            float(score_sums[cid] / pixels)
        ),
        "ai_max_score": float(score_max[cid-1]),
        "small_candidate": area < MIN_AREA_M2,
        "classification": "unclassified",
        "review_status": "pending",
        "legal_status": "unverified",
        "geometry": geom
    })

    if cid % 1000 == 0:

        print(
            f"Processed {cid:,}/{count:,} candidates",
            flush=True
        )


candidates = gpd.GeoDataFrame(
    records,
    geometry="geometry",
    crs=crs
)

assert len(candidates) == count

assert candidates["site_id"].is_unique

assert int(
    candidates["pixel_count"].sum()
) == int(union.sum())


# Representative geographic coordinates.

points = candidates.geometry.representative_point()

points = gpd.GeoSeries(
    points, crs=crs
).to_crs("EPSG:4326")

candidates["longitude"] = points.x
candidates["latitude"] = points.y


# Export geospatial and machine-learning tables.

gpkg = OUTPUT / "unified_candidates.gpkg"

if gpkg.exists():
    gpkg.unlink()

candidates.to_file(
    gpkg,
    layer="candidates",
    driver="GPKG"
)

candidates.drop(
    columns="geometry"
).to_csv(
    OUTPUT / "candidate_features.csv",
    index=False
)

profile.update(
    dtype="int32",
    count=1,
    nodata=-1,
    compress="deflate"
)

with rasterio.open(
    OUTPUT / "candidate_ids.tif",
    "w",
    **profile
) as dst:

    dst.write(
        np.where(valid, labels, -1)
        .astype(np.int32),
        1
    )


review_candidates = candidates[
    ~candidates["small_candidate"]
]

summary = {
    "version": "V3.0",
    "created_utc": datetime.now(
        timezone.utc
    ).isoformat(),
    "candidate_count": len(candidates),
    "review_size_candidates": len(
        review_candidates
    ),
    "small_candidates_retained": int(
        candidates["small_candidate"].sum()
    ),
    "size_flag_threshold_m2": MIN_AREA_M2,
    "valid_pixels": int(valid.sum()),
    "union_pixels": int(union.sum()),
    "union_area_ha": float(
        union.sum() * pixel_area / 10000
    ),
    "math_area_ha": float(
        math_mask.sum() * pixel_area / 10000
    ),
    "ai_area_ha": float(
        ai_mask.sum() * pixel_area / 10000
    ),
    "agreement_area_ha": float(
        both_mask.sum() * pixel_area / 10000
    ),
    "detector_iou": float(
        both_mask.sum() / union.sum()
    ),
    "candidate_sources": {
        str(k): int(v)
        for k, v in candidates[
            "source"
        ].value_counts().items()
    },
    "construction_classification_trained": False,
    "local_accuracy_verified": False,
    "legal_status_verified": False,
    "duration_seconds": (
        time.perf_counter() - started
    )
}

(OUTPUT / "summary.json").write_text(
    json.dumps(summary, indent=2)
)

print("\n" + "=" * 70)
print("V3 CANDIDATE GENERATION COMPLETE")
print("=" * 70)
print(json.dumps(summary, indent=2))
print("\nPixel conservation: PASS")
print("Unique candidate identifiers: PASS")
print("Output:", OUTPUT)
