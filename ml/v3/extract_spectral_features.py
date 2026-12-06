"""
STARKSTELLAR V3.1
Multispectral candidate intelligence.

Extracts measured spectral and texture features
from the original New Tashkent satellite imagery.

No artificial scores or construction labels.
"""

from pathlib import Path
from datetime import datetime, timezone
import json
import time

import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio

from scipy import ndimage


ROOT = Path(__file__).resolve().parents[2]

SOURCE = (
    ROOT / "research_evidence/experiments/v3"
    / "candidate_generation"
)

OUTPUT = SOURCE.parent / "spectral_intelligence"
OUTPUT.mkdir(parents=True, exist_ok=True)

started = time.perf_counter()

print("=" * 70)
print("STARKSTELLAR V3.1")
print("MULTISPECTRAL INTELLIGENCE ENGINE")
print("=" * 70)


def locate(name):

    files = list(ROOT.rglob(name))

    if len(files) != 1:
        raise RuntimeError(
            f"Expected one file: {name}"
        )

    return files[0]


with rasterio.open(
    SOURCE / "candidate_ids.tif"
) as src:

    ids = src.read(1)
    transform = src.transform
    crs = src.crs

valid = ids >= 0
candidate_mask = ids > 0

count = int(ids.max())

candidates = gpd.read_file(
    SOURCE / "unified_candidates.gpkg",
    layer="candidates"
)

candidates = candidates.sort_values(
    "component_id"
).reset_index(drop=True)

assert np.array_equal(
    candidates["component_id"].to_numpy(),
    np.arange(1, count + 1)
)

assert candidates.crs == crs

labels = ids[candidate_mask]

sizes = np.bincount(
    labels,
    minlength=count + 1
)[1:]

assert np.all(sizes > 0)

assert np.array_equal(
    sizes,
    candidates["pixel_count"].to_numpy()
)


def load_image(filename):

    with rasterio.open(locate(filename)) as src:

        assert src.count == 6
        assert src.crs == crs
        assert src.transform == transform
        assert src.shape == ids.shape

        raw = src.read(masked=True)

        image = raw.data.astype(
            np.float32
        ) / 10000.0

        raster_valid = (
            ~np.ma.getmaskarray(raw).any(axis=0)
            & (raw.data != 65535).all(axis=0)
            & np.isfinite(image).all(axis=0)
        )

        assert raster_valid[valid].all()

        image[:, ~valid] = 0

        return image


before = load_image(
    "s2_20230817_10m_6band.tif"
)

after = load_image(
    "s2_20250816_10m_6band.tif"
)

print("Input dimensions:", before.shape)
print("Candidates:", count)
print("Raster alignment: PASS")


def ratio(numerator, denominator):

    result = np.zeros_like(
        numerator, dtype=np.float32
    )

    np.divide(
        numerator,
        denominator,
        out=result,
        where=np.abs(denominator) > 1e-6
    )

    return result


def spectral_indices(image):

    blue, green, red, nir, swir1, swir2 = image

    return {
        "ndvi": ratio(
            nir - red,
            nir + red
        ),

        "ndbi": ratio(
            swir1 - nir,
            swir1 + nir
        ),

        "savi": ratio(
            1.5 * (nir - red),
            nir + red + 0.5
        ),

        "mndwi": ratio(
            green - swir1,
            green + swir1
        ),

        "bsi": ratio(
            (swir1 + red) - (nir + blue),
            (swir1 + red) + (nir + blue)
        ),

        "brightness": (
            blue + green + red
        ) / 3,

        "blue": blue,
        "green": green,
        "red": red,
        "nir": nir,
        "swir1": swir1,
        "swir2": swir2
    }


def local_texture(image, window=5):

    # Validity-aware local standard deviation.
    # Invalid observations do not contribute
    # to neighbourhood statistics.

    weights = valid.astype(np.float32)

    coverage = ndimage.uniform_filter(
        weights,
        size=window,
        mode="constant"
    )

    local_mean = ratio(
        ndimage.uniform_filter(
            image * weights,
            size=window,
            mode="constant"
        ),
        coverage
    )

    local_square_mean = ratio(
        ndimage.uniform_filter(
            image**2 * weights,
            size=window,
            mode="constant"
        ),
        coverage
    )

    variance = np.maximum(
        local_square_mean - local_mean**2,
        0
    )

    return np.sqrt(variance)


a = spectral_indices(before)
b = spectral_indices(after)

a["visible_texture"] = local_texture(
    a["brightness"]
)

b["visible_texture"] = local_texture(
    b["brightness"]
)

a["nir_texture"] = local_texture(
    a["nir"]
)

b["nir_texture"] = local_texture(
    b["nir"]
)


features = {
    "component_id": np.arange(
        1, count + 1
    )
}


def aggregate(image):

    values = image[candidate_mask].astype(
        np.float64
    )

    assert np.isfinite(values).all()

    sums = np.bincount(
        labels,
        weights=values,
        minlength=count + 1
    )[1:]

    squares = np.bincount(
        labels,
        weights=values**2,
        minlength=count + 1
    )[1:]

    mean = sums / sizes

    std = np.sqrt(
        np.maximum(
            squares / sizes - mean**2,
            0
        )
    )

    return mean, std


for name in a:

    print("Extracting:", name, flush=True)

    before_mean, before_std = aggregate(a[name])
    after_mean, after_std = aggregate(b[name])

    delta_mean, delta_std = aggregate(
        b[name] - a[name]
    )

    absolute_mean, _ = aggregate(
        np.abs(b[name] - a[name])
    )

    features[f"{name}_before_mean"] = before_mean
    features[f"{name}_before_std"] = before_std

    features[f"{name}_after_mean"] = after_mean
    features[f"{name}_after_std"] = after_std

    features[f"{name}_delta_mean"] = delta_mean
    features[f"{name}_delta_std"] = delta_std

    features[f"{name}_absolute_delta_mean"] = (
        absolute_mean
    )


# Record observed spectral patterns.
# Thresholds are exploratory descriptors,
# NOT validated classification rules.

patterns = {

    "vegetation_before_fraction":
        a["ndvi"] > 0.3,

    "vegetation_after_fraction":
        b["ndvi"] > 0.3,

    "vegetation_loss_fraction":
        (b["ndvi"] - a["ndvi"]) < -0.15,

    "vegetation_gain_fraction":
        (b["ndvi"] - a["ndvi"]) > 0.15,

    "ndbi_increase_fraction":
        (b["ndbi"] - a["ndbi"]) > 0.1,

    "ndbi_decrease_fraction":
        (b["ndbi"] - a["ndbi"]) < -0.1,

    "bare_soil_increase_fraction":
        (b["bsi"] - a["bsi"]) > 0.1,

    "texture_increase_fraction":
        b["visible_texture"]
        > a["visible_texture"]
}


for name, mask in patterns.items():

    values, _ = aggregate(
        mask.astype(np.float32)
    )

    features[name] = values

    print("Extracting:", name)


table = pd.DataFrame(features)

assert table["component_id"].is_unique

assert np.isfinite(
    table.select_dtypes(
        include=[np.number]
    ).to_numpy()
).all()

result = candidates.merge(
    table,
    on="component_id",
    how="left",
    validate="one_to_one"
)

assert len(result) == count

gpkg = OUTPUT / "enriched_candidates.gpkg"

if gpkg.exists():
    gpkg.unlink()

result.to_file(
    gpkg,
    layer="candidates",
    driver="GPKG"
)

result.drop(
    columns="geometry"
).to_csv(
    OUTPUT / "enriched_candidate_features.csv",
    index=False
)

summary = {
    "version": "V3.1",
    "created_utc": datetime.now(
        timezone.utc
    ).isoformat(),
    "candidate_count": count,
    "spectral_variables": list(a.keys()),
    "new_numeric_features": (
        len(table.columns) - 1
    ),
    "candidate_ids_preserved": True,
    "texture_window_pixels": 5,
    "construction_classifier_trained": False,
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
print("SPECTRAL INTELLIGENCE COMPLETE")
print("=" * 70)

print(json.dumps(summary, indent=2))

print("Finite feature verification: PASS")
print("Candidate identity verification: PASS")

print("\nOutput:", OUTPUT)
