from pathlib import Path

import numpy as np
import rasterio
import geopandas as gpd
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

from rasterio.features import rasterize

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "uzspace_ch2_new_tashkent_pack"

DATA = PACK / "02_sentinel2"
OUTPUT = ROOT / "ml" / "data"

OUTPUT.mkdir(parents=True, exist_ok=True)

BEFORE = DATA / "s2_20230817_10m_6band.tif"
AFTER = DATA / "s2_20250816_10m_6band.tif"

SCL_BEFORE = DATA / "s2_20230817_scl.tif"
SCL_AFTER = DATA / "s2_20250816_scl.tif"

BANDS = ["Blue", "Green", "Red", "NIR", "SWIR1", "SWIR2"]


def inspect_raster(path):

    with rasterio.open(path) as src:

        print(f"\n{'=' * 50}")
        print("File:", path.name)
        print("Dimensions:", src.width, "x", src.height)
        print("Bands:", src.count)
        print("CRS:", src.crs)
        print("Resolution:", src.res)
        print("Data types:", src.dtypes)
        print("NoData:", src.nodata)
        print("Bounds:", src.bounds)

        raw = src.read()
        valid = np.all(src.read_masks() > 0, axis=0)
        valid &= np.all(raw <= 10000, axis=0)

        data = raw.astype(np.float32) / 10000.0

        profile = {
            "shape": data.shape[1:],
            "crs": src.crs,
            "transform": src.transform,
        }

        print("Valid pixels:", valid.sum())
        print("Valid coverage:", round(valid.mean() * 100, 2), "%")

        for i, name in enumerate(BANDS):

            values = data[i][valid]

            print(
                f"{name:6s} | "
                f"Min: {values.min():.4f} | "
                f"Max: {values.max():.4f} | "
                f"Mean: {values.mean():.4f} | "
                f"Std: {values.std():.4f}"
            )

        return data, valid, profile


def read_scl(path, profile):

    with rasterio.open(path) as src:

        assert src.shape == profile["shape"]
        assert src.crs == profile["crs"]
        assert src.transform == profile["transform"]

        scl = src.read(1)

    classes, counts = np.unique(scl, return_counts=True)

    print("\nSCL:", path.name)

    for cls, count in zip(classes, counts):
        print(f"Class {cls}: {count:,} pixels")

    return np.isin(scl, [4, 5, 6, 7])


def make_rgb(data, valid):

    rgb = data[[2, 1, 0]].transpose(1, 2, 0)

    rgb = np.clip((rgb - 0.015) / 0.28, 0, 1)
    rgb = rgb ** 0.8

    rgb[~valid] = 0

    return rgb


before, valid_before, profile_before = inspect_raster(BEFORE)
after, valid_after, profile_after = inspect_raster(AFTER)

assert before.shape[0] == 6
assert after.shape[0] == 6
assert profile_before == profile_after, "Raster alignment mismatch"

print("\nRaster alignment: PASS")

scl_a = read_scl(SCL_BEFORE, profile_before)
scl_b = read_scl(SCL_AFTER, profile_before)

boundary = gpd.read_file(
    PACK / "01_aoi/pilot_boundary.gpkg"
).to_crs(profile_before["crs"])

aoi = rasterize(
    [(geom, 1) for geom in boundary.geometry],
    out_shape=profile_before["shape"],
    transform=profile_before["transform"],
    dtype="uint8",
).astype(bool)

valid = valid_before & valid_after & scl_a & scl_b & aoi

assert valid.any(), "No valid common pixels"

print("\nCOMMON VALID DATA")
print("Total raster pixels:", valid.size)
print("AOI pixels:", aoi.sum())
print("Usable pixels:", valid.sum())
print("Valid AOI coverage:", round(valid.sum() / aoi.sum() * 100, 2), "%")

transform = profile_before["transform"]

pixel_area = abs(transform.a * transform.e - transform.b * transform.d)

print("Usable area (km²):", round(valid.sum() * pixel_area / 1e6, 2))

fig, axes = plt.subplots(1, 2, figsize=(16, 8))

axes[0].imshow(make_rgb(before, valid))
axes[0].set_title("17 August 2023")

axes[1].imshow(make_rgb(after, valid))
axes[1].set_title("16 August 2025")

for ax in axes:
    ax.axis("off")

plt.tight_layout()
plt.savefig(OUTPUT / "rgb_comparison.png", dpi=180)
plt.close()

np.save(OUTPUT / "valid_mask.npy", valid)

print("\nSaved:")
print(OUTPUT / "rgb_comparison.png")
print(OUTPUT / "valid_mask.npy")

print("\nDATA INSPECTION COMPLETE")
