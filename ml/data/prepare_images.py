"""
Starkstellar V2 — OSCD spectral preprocessing.

Converts registered Sentinel-2 observations into
six-channel float32 arrays for supervised training.

No synthetic data.
No pretrained model.
No test-set fitting.
"""

from pathlib import Path
from datetime import datetime, timezone

import hashlib
import json
import warnings

import numpy as np
import rasterio

from rasterio.errors import NotGeoreferencedWarning


ROOT = Path(__file__).resolve().parents[2]

SOURCE = ROOT / "ml/data/external/oscd/images"
PROCESSED = ROOT / "ml/data/processed/oscd"
LABELS = PROCESSED / "labels"
OUTPUT = PROCESSED / "images"

EVIDENCE = ROOT / "research_evidence/experiments"

BANDS = ["B02", "B03", "B04", "B08", "B11", "B12"]
SCALE = 10000.0

warnings.filterwarnings(
    "ignore",
    category=NotGeoreferencedWarning
)

OUTPUT.mkdir(parents=True, exist_ok=True)
EVIDENCE.mkdir(parents=True, exist_ok=True)


def checksum(file):

    sha = hashlib.sha256()

    with file.open("rb") as f:
        for block in iter(lambda: f.read(1048576), b""):
            sha.update(block)

    return sha.hexdigest()


def read_observation(city, period, expected_shape):

    channels = []
    metadata = []

    valid_mask = np.ones(
        expected_shape, dtype=bool
    )

    for band in BANDS:

        file = SOURCE / city / period / f"{band}.tif"

        if not file.exists():
            raise FileNotFoundError(file)

        with rasterio.open(file) as src:

            raw = src.read(1, masked=True)

            if raw.shape != expected_shape:
                raise ValueError(
                    f"{city}/{period}/{band}: "
                    f"{raw.shape} != {expected_shape}"
                )

            if src.dtypes[0] != "uint16":
                raise ValueError(
                    f"Unexpected dtype: {src.dtypes[0]}"
                )

            arr = raw.data.astype(np.float32)

            band_valid = (
                ~np.ma.getmaskarray(raw)
                & np.isfinite(arr)
                & (arr != 65535)
            )

            valid_mask &= band_valid

            reflectance = arr / SCALE
            reflectance[~band_valid] = 0.0

            values = reflectance[band_valid]

            if values.size == 0:
                raise ValueError(
                    f"No valid pixels: {file}"
                )

            channels.append(reflectance)

            metadata.append({
                "band": band,
                "sha256": checksum(file),
                "minimum": float(values.min()),
                "maximum": float(values.max()),
                "mean": float(values.mean()),
                "std": float(values.std()),
                "zero_pixels": int(
                    np.sum((arr == 0) & band_valid)
                ),
                "invalid_pixels": int(
                    (~band_valid).sum()
                )
            })

    image = np.stack(channels, axis=0)

    # Treat completely black six-band pixels as
    # potentially invalid. Preserve isolated zeros.
    valid_mask &= np.any(image != 0, axis=0)

    return image, valid_mask, metadata


def prepare_city(city):

    print(f"\nPROCESSING: {city.upper()}", flush=True)

    label_file = LABELS / f"{city}.npy"
    label = np.load(label_file)

    if label.ndim != 2:
        raise ValueError("Expected a 2D label mask")

    if not np.isin(label, [0, 1]).all():
        raise ValueError("Non-binary labels detected")

    before, before_valid, before_meta = (
        read_observation(
            city, "imgs_1_rect", label.shape
        )
    )

    after, after_valid, after_meta = (
        read_observation(
            city, "imgs_2_rect", label.shape
        )
    )

    valid = before_valid & after_valid

    if not np.isfinite(before).all():
        raise ValueError("Non-finite before image")

    if not np.isfinite(after).all():
        raise ValueError("Non-finite after image")

    destination = OUTPUT / city
    destination.mkdir(parents=True, exist_ok=True)

    np.save(destination / "before.npy", before)
    np.save(destination / "after.npy", after)
    np.save(destination / "valid.npy", valid)

    changed = int(np.sum((label == 1) & valid))
    unchanged = int(np.sum((label == 0) & valid))
    invalid = int((~valid).sum())

    report = {
        "city": city,
        "shape": list(before.shape),
        "dtype": str(before.dtype),
        "total_pixels": int(label.size),
        "valid_pixels": int(valid.sum()),
        "invalid_pixels": invalid,
        "valid_changed_pixels": changed,
        "valid_unchanged_pixels": unchanged,
        "label_sha256": checksum(label_file),
        "before_bands": before_meta,
        "after_bands": after_meta
    }

    print("  Before:", before.shape, before.dtype)
    print("  After: ", after.shape, after.dtype)
    print("  Labels:", label.shape)
    print("  Valid changed pixels:", changed)
    print("  Valid unchanged pixels:", unchanged)
    print("  Invalid pixels:", invalid)

    return report


def main():

    print("=" * 64)
    print("STARKSTELLAR V2")
    print("REAL SATELLITE DATA PREPROCESSING")
    print("=" * 64)

    # Explicit development split.
    # Official test cities remain untouched.

    train = [
        "abudhabi", "aguasclaras", "beihai",
        "bercy", "bordeaux", "cupertino",
        "hongkong", "mumbai", "paris",
        "rennes", "saclay_e"
    ]

    validation = [
        "beirut", "nantes", "pisa"
    ]

    assert not set(train) & set(validation)

    reports = []

    for split, cities in [
        ("train", train),
        ("validation", validation)
    ]:

        for city in cities:

            result = prepare_city(city)
            result["split"] = split

            reports.append(result)

    summary = {
        "timestamp": datetime.now(
            timezone.utc
        ).isoformat(),
        "dataset": "OSCD",
        "bands": BANDS,
        "reflectance_divisor": SCALE,
        "training_cities": train,
        "validation_cities": validation,
        "official_test_processed": False,
        "total_pixels": sum(
            r["total_pixels"] for r in reports
        ),
        "valid_pixels": sum(
            r["valid_pixels"] for r in reports
        ),
        "invalid_pixels": sum(
            r["invalid_pixels"] for r in reports
        ),
        "changed_pixels": sum(
            r["valid_changed_pixels"]
            for r in reports
        ),
        "unchanged_pixels": sum(
            r["valid_unchanged_pixels"]
            for r in reports
        ),
        "cities": reports
    }

    report_file = (
        EVIDENCE / "v2_preprocessing_report.json"
    )

    report_file.write_text(
        json.dumps(summary, indent=2)
    )

    print("\n" + "=" * 64)
    print("PREPROCESSING COMPLETE")
    print("=" * 64)

    for key in [
        "total_pixels",
        "valid_pixels",
        "invalid_pixels",
        "changed_pixels",
        "unchanged_pixels"
    ]:
        print(
            key.replace("_", " ").title(),
            f"{summary[key]:,}"
        )

    print("Development cities:", len(reports))
    print("Official test cities: UNTOUCHED")
    print("Report:", report_file)


if __name__ == "__main__":
    main()
