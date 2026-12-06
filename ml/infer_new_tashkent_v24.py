"""
STARKSTELLAR V2.4
Experimental transfer to New Tashkent.

Uses our locally trained OSCD checkpoint.
No retraining. No fabricated accuracy metrics.
"""

from pathlib import Path
from datetime import datetime
import json
import time

import numpy as np
import rasterio
import torch

from rasterio.warp import reproject, Resampling

from models.siamese_unet import SiameseUNet
from train_v2 import positions


ROOT = Path(__file__).resolve().parents[1]

RUN_ID = "v24_training_20261205_203658_826631"

CHECKPOINT = (
    ROOT / "ml/checkpoints" / RUN_ID / "best.pt"
)

OUTPUT = (
    ROOT / "research_evidence/experiments"
    / RUN_ID / "new_tashkent_transfer"
    / datetime.now().strftime("%Y%m%d_%H%M%S")
)

OUTPUT.mkdir(parents=True, exist_ok=False)


def locate(name):

    files = list(ROOT.rglob(name))

    if len(files) != 1:
        raise RuntimeError(
            f"Expected exactly one {name}: {files}"
        )

    return files[0]


BEFORE = locate("s2_20230817_10m_6band.tif")
AFTER = locate("s2_20250816_10m_6band.tif")

SCL_BEFORE = locate("s2_20230817_scl.tif")
SCL_AFTER = locate("s2_20250816_scl.tif")

device = torch.device("mps")

checkpoint = torch.load(
    CHECKPOINT,
    map_location="cpu",
    weights_only=True
)

assert checkpoint["mode"] == "training"
assert checkpoint["epoch"] == 14

config = checkpoint["configuration"]

P = config["patch_size"]
STRIDE = config["validation_stride"]
BATCH = config["batch_size"]

THRESHOLD = 0.5

model = SiameseUNet()
model.load_state_dict(
    checkpoint["model_state_dict"]
)

model.to(device)
model.eval()

started = time.perf_counter()

print("=" * 70)
print("STARKSTELLAR V2.4 | NEW TASHKENT")
print("=" * 70)

print("Checkpoint epoch:", checkpoint["epoch"])
print("Patch size:", P)
print("Stride:", STRIDE)
print("Device:", device)
print("Threshold:", THRESHOLD)
print("Mode: Experimental geographical transfer")


def read_image(file):

    with rasterio.open(file) as src:

        raw = src.read(masked=True)

        assert src.count == 6
        assert src.crs is not None

        values = raw.data.astype(np.float32)

        valid = (
            ~np.ma.getmaskarray(raw).any(axis=0)
            & np.isfinite(values).all(axis=0)
            & (values != 65535).all(axis=0)
            & np.any(values != 0, axis=0)
        )

        image = values / 10000.0
        image[:, ~valid] = 0

        return image, valid, src.profile.copy()


before, valid_a, profile = read_image(BEFORE)
after, valid_b, profile_b = read_image(AFTER)

assert before.shape == after.shape

for key in ["crs", "transform", "width", "height"]:

    assert profile[key] == profile_b[key], (
        f"Raster alignment mismatch: {key}"
    )

h, w = before.shape[1:]


def read_scl(file):

    aligned = np.zeros(
        (h, w), dtype=np.uint8
    )

    with rasterio.open(file) as src:

        reproject(
            source=rasterio.band(src, 1),
            destination=aligned,
            src_transform=src.transform,
            src_crs=src.crs,
            src_nodata=src.nodata,
            dst_transform=profile["transform"],
            dst_crs=profile["crs"],
            dst_nodata=0,
            resampling=Resampling.nearest
        )

    return np.isin(aligned, [4, 5, 6, 7])


valid = (
    valid_a
    & valid_b
    & read_scl(SCL_BEFORE)
    & read_scl(SCL_AFTER)
)

assert valid.any()

before[:, ~valid] = 0
after[:, ~valid] = 0

print("\nInput shape:", before.shape)
print("CRS:", profile["crs"])
print("Valid pixels:", f"{valid.sum():,}")
print("Valid coverage:", f"{valid.mean():.2%}")
print("Raster alignment: PASS")

coords = [
    (y, x)
    for y in positions(h, P, STRIDE)
    for x in positions(w, P, STRIDE)
]

scores_sum = np.zeros(
    (h, w), dtype=np.float32
)

coverage = np.zeros(
    (h, w), dtype=np.uint16
)

print("Inference patches:", len(coords))


with torch.no_grad():

    for start in range(0, len(coords), BATCH):

        batch = coords[start:start+BATCH]

        a = torch.from_numpy(np.stack([
            before[:, y:y+P, x:x+P]
            for y, x in batch
        ])).to(device)

        b = torch.from_numpy(np.stack([
            after[:, y:y+P, x:x+P]
            for y, x in batch
        ])).to(device)

        probabilities = (
            torch.sigmoid(model(a, b))
            .cpu().numpy()[:, 0]
        )

        for (y, x), result in zip(
            batch, probabilities
        ):

            scores_sum[y:y+P, x:x+P] += result
            coverage[y:y+P, x:x+P] += 1

        if start % (BATCH * 50) == 0:

            print(
                f"Processed {start + len(batch)}"
                f" / {len(coords)} patches",
                flush=True
            )


assert np.all(coverage > 0)

scores = scores_sum / coverage

assert np.isfinite(scores).all()

prediction = (scores >= THRESHOLD) & valid

np.save(
    OUTPUT / "change_scores.npy",
    scores
)

np.save(
    OUTPUT / "valid_mask.npy",
    valid
)

np.save(
    OUTPUT / "change_mask.npy",
    prediction.astype(np.uint8)
)


def write_tif(filename, array, dtype, nodata):

    destination = OUTPUT / filename

    out_profile = profile.copy()

    out_profile.update(
        count=1,
        dtype=dtype,
        nodata=nodata,
        compress="deflate"
    )

    with rasterio.open(
        destination, "w", **out_profile
    ) as dst:

        dst.write(
            array.astype(dtype), 1
        )

    print("Exported:", destination)


write_tif(
    "ai_change_scores.tif",
    np.where(valid, scores, -9999),
    "float32",
    -9999
)

write_tif(
    "ai_change_mask.tif",
    np.where(valid, prediction, 255),
    "uint8",
    255
)

transform = profile["transform"]

pixel_area = abs(
    transform.a * transform.e
    - transform.b * transform.d
)

assert profile["crs"].is_projected

assert profile["crs"].linear_units.lower() in (
    "metre", "meter", "metres", "meters", "m"
)

changed_pixels = int(prediction.sum())

summary = {
    "model": "Starkstellar V2.4",
    "checkpoint_run": RUN_ID,
    "checkpoint_epoch": checkpoint["epoch"],
    "before_date": "2023-08-17",
    "after_date": "2025-08-16",
    "threshold": THRESHOLD,
    "patch_size": P,
    "stride": STRIDE,
    "valid_pixels": int(valid.sum()),
    "invalid_pixels": int((~valid).sum()),
    "predicted_changed_pixels": changed_pixels,
    "predicted_change_percentage": (
        100 * changed_pixels / int(valid.sum())
    ),
    "predicted_change_area_ha": (
        changed_pixels * pixel_area / 10000
    ),
    "valid_area_km2": (
        int(valid.sum()) * pixel_area / 1000000
    ),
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
print("NEW TASHKENT INFERENCE COMPLETE")
print("=" * 70)

print(json.dumps(summary, indent=2))

print("\nOutput:", OUTPUT)
print("Local accuracy: NOT YET VERIFIED")
print("Detected changes require human review.")
