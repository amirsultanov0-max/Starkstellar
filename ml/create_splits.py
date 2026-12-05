from pathlib import Path

import numpy as np
import rasterio
import geopandas as gpd

from shapely.geometry import box

ROOT = Path(__file__).resolve().parents[1]

RASTER = (
    ROOT / "uzspace_ch2_new_tashkent_pack"
    / "02_sentinel2"
    / "s2_20230817_10m_6band.tif"
)

OUTPUT = ROOT / "ml" / "annotations"
OUTPUT.mkdir(parents=True, exist_ok=True)

GRID_SIZE = 5
BUFFER = 32

layout = [
    ["train", "train", "val",   "val",   "test"],
    ["train", "train", "train", "val",   "test"],
    ["train", "train", "train", "train", "test"],
    ["val",   "train", "train", "train", "test"],
    ["val",   "train", "train", "train", "test"],
]

valid = np.load(ROOT / "ml/data/valid_mask.npy")

records = []

with rasterio.open(RASTER) as src:

    crs = src.crs
    transform = src.transform

    rows = np.linspace(
        0, src.height, GRID_SIZE + 1, dtype=int
    )

    cols = np.linspace(
        0, src.width, GRID_SIZE + 1, dtype=int
    )

    for r in range(GRID_SIZE):
        for c in range(GRID_SIZE):

            r0 = rows[r] + BUFFER
            r1 = rows[r + 1] - BUFFER

            c0 = cols[c] + BUFFER
            c1 = cols[c + 1] - BUFFER

            x0, y0 = transform * (c0, r0)
            x1, y1 = transform * (c1, r1)

            geometry = box(
                min(x0, x1),
                min(y0, y1),
                max(x0, x1),
                max(y0, y1),
            )

            block_id = f"B{r * GRID_SIZE + c + 1:02d}"

            records.append({
                "block_id": block_id,
                "split": layout[r][c],
                "row_start": r0,
                "row_end": r1,
                "col_start": c0,
                "col_end": c1,
                "valid_pixels": int(
                    valid[r0:r1, c0:c1].sum()
                ),
                "area_km2": geometry.area / 1e6,
                "geometry": geometry,
            })

gdf = gpd.GeoDataFrame(records, crs=crs)

destination = OUTPUT / "spatial_splits.gpkg"

gdf.to_file(
    destination,
    layer="spatial_splits",
    driver="GPKG",
)

print("\nGEOGRAPHICAL SPLIT SUMMARY\n")

print(
    gdf.groupby("split").agg(
        blocks=("block_id", "count"),
        area_km2=("area_km2", "sum"),
        valid_pixels=("valid_pixels", "sum"),
    )
)

print("\nBuffer per block edge:", BUFFER * 10, "m")
print("Gap between adjacent blocks:", BUFFER * 20, "m")
print("Saved:", destination)
print("\nSUCCESS")
