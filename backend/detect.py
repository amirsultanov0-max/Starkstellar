"""Transparent, reproducible candidate-site detector for aligned Sentinel-2 scenes.

The output is a physical-change review queue, never an assessment of legal status.
Validation points are read only after all candidate polygons and thresholds are fixed.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.features import rasterize, shapes
from rasterio.transform import rowcol
from rasterio.warp import reproject
from scipy import ndimage
from shapely.geometry import Point, shape
from shapely.ops import transform as shapely_transform
from pyproj import Transformer
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "uzspace_ch2_new_tashkent_pack"
AOI = PACK / "01_aoi/pilot_boundary.gpkg"
BEFORE = PACK / "02_sentinel2/s2_20230817_10m_6band.tif"
AFTER = PACK / "02_sentinel2/s2_20250816_10m_6band.tif"
SCL_BEFORE = PACK / "02_sentinel2/s2_20230817_scl.tif"
SCL_AFTER = PACK / "02_sentinel2/s2_20250816_scl.tif"
DEV = PACK / "04_validation/dev_examples.gpkg"
VALIDATION = PACK / "04_validation/validation_points.gpkg"


def ratio(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return (a - b) / np.maximum(a + b, 1e-5)


def indices(bands: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    blue, green, red, nir, swir1, _ = bands
    ndvi = ratio(nir, red)
    ndbi = ratio(swir1, nir)
    bright = (blue + green + red) / 3
    return ndvi, ndbi, bright


def scene(path: Path, reference=None) -> tuple[np.ndarray, object, object, np.ndarray]:
    with rasterio.open(path) as ds:
        if ds.count != 6 or not ds.crs:
            raise ValueError(f"{path.name}: expected six ordered bands B02,B03,B04,B08,B11,B12 and a CRS")
        raw = ds.read()
        nodata = ds.nodata if ds.nodata is not None else 65535
        if reference is not None:
            target_transform, target_crs, target_shape = reference
            if raw.shape[1:] != target_shape or ds.transform != target_transform or ds.crs != target_crs:
                aligned = np.full((6, *target_shape), nodata, dtype=raw.dtype)
                for band in range(6):
                    reproject(raw[band], aligned[band], src_transform=ds.transform, src_crs=ds.crs,
                              src_nodata=nodata, dst_transform=target_transform, dst_crs=target_crs,
                              dst_nodata=nodata, resampling=Resampling.bilinear)
                raw = aligned
            return raw.astype(np.float32) / 10000, target_transform, target_crs, np.all(raw != nodata, axis=0)
        return raw.astype(np.float32) / 10000, ds.transform, ds.crs, np.all(raw != nodata, axis=0)


def scl_mask(path: Path | None, transform, crs, shape, valid_classes: list[int]) -> np.ndarray:
    if path is None:
        return np.ones(shape, dtype=bool)
    with rasterio.open(path) as ds:
        source=ds.read(1)
        if source.shape == shape and ds.transform == transform and ds.crs == crs:
            return np.isin(source, valid_classes)
        aligned=np.zeros(shape,dtype=source.dtype)
        reproject(source, aligned, src_transform=ds.transform, src_crs=ds.crs,
                  src_nodata=ds.nodata, dst_transform=transform, dst_crs=crs,
                  dst_nodata=0, resampling=Resampling.nearest)
        return np.isin(aligned, valid_classes)


def preview(bands: np.ndarray, destination: Path, valid: np.ndarray) -> None:
    rgb = bands[[2, 1, 0]]
    rgb = np.clip((rgb - 0.015) / 0.28, 0, 1)
    rgb = np.power(rgb, 0.8)
    pixels = (rgb.transpose(1, 2, 0) * 255).astype(np.uint8)
    pixels[~valid] = (240, 242, 240)
    Image.fromarray(pixels).save(destination, optimize=True)


def candidate_mask(a: np.ndarray, b: np.ndarray, valid: np.ndarray, config: dict) -> tuple[np.ndarray, dict]:
    ndvi_a, ndbi_a, bright_a = indices(a)
    ndvi_b, ndbi_b, bright_b = indices(b)
    dv, db, delta_bright = ndvi_b - ndvi_a, ndbi_b - ndbi_a, bright_b - bright_a
    strong = (delta_bright >= config["bright_strong"]) & (dv <= -0.08)
    moderate = ((delta_bright >= config["bright_moderate"])
                & (dv <= config["ndvi_drop_moderate"])
                & ((db >= 0.02) | (bright_b >= 0.16)))
    built_like = ((delta_bright >= config["bright_weak"])
                  & (db >= config["ndbi_gain"])
                  & (dv <= config["ndvi_drop_weak"]))
    raw = valid & (strong | moderate | built_like)
    # Reject isolated single-pixel noise while retaining linear construction corridors.
    neighbors = ndimage.convolve(raw.astype(np.uint8), np.ones((3, 3), dtype=np.uint8), mode="constant")
    raw &= neighbors >= 3
    diagnostics = {"delta_ndvi": dv, "delta_ndbi": db, "delta_bright": delta_bright,
                   "pre_ndvi": ndvi_a, "post_ndbi": ndbi_b}
    return raw, diagnostics


def write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def build(config_path: Path, out: Path, diagnostics_only: bool = False,
          before: Path = BEFORE, after: Path = AFTER, aoi: Path = AOI,
          scl_before: Path | None = SCL_BEFORE, scl_after: Path | None = SCL_AFTER,
          period_1: str = "2023-08-17", period_2: str = "2025-08-16",
          pilot: bool = True) -> None:
    config = json.loads(config_path.read_text())
    out.mkdir(parents=True, exist_ok=True)
    a, transform, crs, valid_a = scene(before)
    if not crs.is_projected or crs.linear_units.lower() not in ("metre", "meter", "metres", "meters"):
        raise ValueError("The first image must use a projected CRS measured in metres for site areas.")
    b, _, _, valid_b = scene(after, reference=(transform, crs, a.shape[1:]))
    mask_a = scl_mask(scl_before, transform, crs, a.shape[1:], config["valid_scl_classes"])
    mask_b = scl_mask(scl_after, transform, crs, a.shape[1:], config["valid_scl_classes"])
    boundary = gpd.read_file(aoi).to_crs(crs)
    in_aoi = rasterize([(geom, 1) for geom in boundary.geometry], out_shape=a.shape[1:], transform=transform, dtype="uint8").astype(bool)
    valid = valid_a & valid_b & in_aoi & mask_a & mask_b
    if valid.sum() < 100:
        raise ValueError("Images and AOI have insufficient valid overlap; check CRS, coverage and masks.")
    raw, d = candidate_mask(a, b, valid, config)
    print(f"Valid AOI pixels: {valid.sum():,}; initial candidate pixels: {raw.sum():,}", flush=True)
    dev = gpd.read_file(DEV).to_crs(crs) if pilot else None
    dev_rows = []
    for _, row in (dev.iterrows() if dev is not None else []):
        rr, cc = rowcol(transform, row.geometry.x, row.geometry.y)
        r0, r1 = max(0, rr-1), min(raw.shape[0], rr+2)
        c0, c1 = max(0, cc-1), min(raw.shape[1], cc+2)
        dev_rows.append({"point_id": row.point_id, "label": row.label,
                         "local_candidate_pixels": int(raw[r0:r1, c0:c1].sum()),
                         "median_delta_ndvi": round(float(np.median(d["delta_ndvi"][r0:r1,c0:c1])), 3),
                         "median_delta_bright": round(float(np.median(d["delta_bright"][r0:r1,c0:c1])), 3)})
    if dev_rows:
        write_csv(out / "development_diagnostics.csv", list(dev_rows[0]), dev_rows)
    if diagnostics_only:
        print("Development diagnostic only; validation not read.", flush=True)
        return

    # The label image keeps 8-connected diagonal pixels together and permits a fast MMU sieve.
    labels, count = ndimage.label(raw, structure=np.ones((3, 3), dtype=np.uint8))
    sizes = np.bincount(labels.ravel())
    minimum_pixels = int(np.ceil(config["minimum_area_m2"] / abs(transform.a * transform.e)))
    keep = sizes >= minimum_pixels
    keep[0] = False
    # Crop cycles often change an entire homogeneous field. Local spatial texture
    # distinguishes these from the development examples more effectively than NDVI alone.
    # Keep high-texture change on former farmland; land-use is never a blanket exclusion.
    post_bright = b[:3].mean(axis=0)
    smooth = ndimage.uniform_filter(post_bright, size=5)
    texture = np.sqrt(np.maximum(ndimage.uniform_filter(post_bright * post_bright, size=5)
                                 - smooth * smooth, 0))
    candidate_ids = np.flatnonzero(keep)
    site_texture = ndimage.mean(texture, labels, candidate_ids)
    veg_fraction = ndimage.mean((d["pre_ndvi"] > 0.3).astype(np.uint8), labels, candidate_ids)
    crop_like = ((site_texture < config["crop_texture_max"])
                 & (veg_fraction > config["crop_prevegetated_min"]))
    keep[candidate_ids[crop_like]] = False
    labels[~keep[labels]] = 0
    print(f"Connected regions before MMU: {count:,}; crop-like regions excluded: {int(crop_like.sum()):,}; retained: {int(keep.sum()):,}", flush=True)
    # Gather site-level statistics in a handful of linear passes, not one full raster scan per site.
    ids = np.flatnonzero(keep)
    mean_bright = ndimage.mean(d["delta_bright"], labels, ids)
    mean_ndvi = ndimage.mean(d["delta_ndvi"], labels, ids)
    mean_ndbi = ndimage.mean(d["delta_ndbi"], labels, ids)
    pre_vegetated_share = ndimage.mean((d["pre_ndvi"] > 0.3).astype(np.uint8), labels, ids)
    post_ndbi = ndimage.mean(d["post_ndbi"], labels, ids)
    kept_texture = ndimage.mean(texture, labels, ids)
    stats = {int(label): (float(db), float(dv), float(nb), float(veg), float(post), float(tex))
             for label, db, dv, nb, veg, post, tex in zip(ids, mean_bright, mean_ndvi, mean_ndbi,
                                                          pre_vegetated_share, post_ndbi, kept_texture)}
    preview(a, out / "before.png", valid_a & in_aoi)
    preview(b, out / "after.png", valid_b & in_aoi)
    del raw, a, b

    polygons = []
    for geom, value in shapes(labels.astype(np.int32), mask=labels > 0, transform=transform, connectivity=8):
        if value == 0:
            continue
        poly = shape(geom).intersection(boundary.geometry.union_all())
        if poly.is_empty or poly.area < config["minimum_area_m2"]:
            continue
        polygons.append((int(value), poly))
    # One connected site can have multiple disjoint clipped pieces; dissolve by label.
    by_label = {}
    for label, poly in polygons:
        by_label.setdefault(label, []).append(poly)
    from shapely.ops import unary_union
    sites = []
    transformer = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    for label, parts in by_label.items():
        poly = unary_union(parts)
        if poly.area < config["minimum_area_m2"]:
            continue
        pixel_area = int(sizes[label]) * abs(transform.a * transform.e)
        db, dv, nb, pre_vegetated, post_built, tex = stats[label]
        farm_risk = pre_vegetated > 0.65 and post_built < 0.035
        score = min(np.log1p(poly.area / 1000), 4) + 35 * min(tex, 0.06) + 3 * max(db, 0) - (1 if farm_risk else 0)
        point = poly.representative_point()
        lon, lat = transformer.transform(point.x, point.y)
        sites.append({"geometry": poly, "area_m2": round(poly.area, 1), "pixel_area_m2": pixel_area,
                      "lat": round(lat, 7), "lon": round(lon, 7), "score": float(score),
                      "median_delta_bright": round(db, 3), "median_delta_ndvi": round(dv, 3),
                      "median_delta_ndbi": round(nb, 3), "texture": round(tex, 3),
                      "farm_context": bool(farm_risk)})
    sites.sort(key=lambda x: (-x["score"], x["lon"], x["lat"]))
    for index, site in enumerate(sites, start=1):
        site["site_id"] = f"CHG-{index:05d}"
        site["priority_rank"] = index
        site["priority_reason"] = (f"{site['area_m2']:,.0f} m2 site; mean visible brightness change "
                                   f"{site['median_delta_bright']:+.3f}, local texture {site['texture']:.3f}. "
                                   + ("Former vegetated field pattern: inspect for crop-cycle false positive."
                                      if site["farm_context"] else "Substantial contiguous change for review."))
        site["evidence_note"] = (f"S2 mean spectral changes: brightness {site['median_delta_bright']:+.3f}; "
                                 f"NDVI {site['median_delta_ndvi']:+.3f}; NDBI {site['median_delta_ndbi']:+.3f}. "
                                 "Optical change is not confirmation of a building or permit status.")
        site["status"] = "requires_review"
        site["period_1"] = period_1
        site["period_2"] = period_2
    if not sites:
        raise RuntimeError("No sites survived the configured MMU; inspect development diagnostics.")
    print(f"Exporting {len(sites):,} sites", flush=True)
    gdf = gpd.GeoDataFrame(sites, geometry="geometry", crs=crs)
    gdf.to_file(out / "candidate_sites.gpkg", layer="candidate_sites", driver="GPKG")
    queue_columns = ["site_id", "lat", "lon", "area_m2", "period_1", "period_2", "priority_rank", "priority_reason", "status", "evidence_note", "farm_context"]
    write_csv(out / "review_queue.csv", queue_columns, sites)
    (out / "review_queue.json").write_text(json.dumps(
        [{key: item[key] for key in queue_columns} for item in sites], separators=(",", ":")))

    # Only now read the held-out labels. No parameter change is made from these results.
    validation = gpd.read_file(VALIDATION).to_crs(crs) if pilot else None
    site_index = gdf.sindex
    categories = {"supported_detections": 0, "false_positives": 0, "missed_changes": 0,
                  "correctly_unchanged": 0, "uncertain_cases": 0}
    results = []
    for _, point in (validation.iterrows() if validation is not None else []):
        nearby = list(site_index.query(point.geometry.buffer(10), predicate="intersects"))
        matched = sorted((sites[i]["site_id"] for i in nearby), key=lambda x: int(x.split("-")[1]))
        flagged = bool(matched)
        reference = point.suggested_label
        if reference == "uncertain":
            category = "uncertain_cases"
        elif reference == "construction_change":
            category = "supported_detections" if flagged else "missed_changes"
        else:
            category = "false_positives" if flagged else "correctly_unchanged"
        categories[category] += 1
        results.append({"point_id": point.point_id, "suggested_label": reference,
                        "model_output": "requires_review" if flagged else "not_flagged",
                        "category": category, "matched_site_id": matched[0] if matched else "",
                        "notes": "Exploratory after baseline labels were viewed; image-derived reference, not field verified."})
    if pilot:
        assert len(results) == 26 and sum(categories.values()) == 26
        write_csv(out / "validation_results.csv", list(results[0]), results)
    metrics = [
        ("candidate_change_sites_count", len(sites), "count", "All post-MMU sites within pilot AOI"),
        ("candidate_change_total_area_m2", round(sum(x["area_m2"] for x in sites), 1), "m2", "Polygon geometry in EPSG:32642"),
        ("candidate_change_total_area_ha", round(sum(x["area_m2"] for x in sites) / 10000, 4), "ha", "Area in m2 / 10000"),
    ] + ([("diag_" + key, value, "count", "Exploratory 26-point image-derived reference; not independent after baseline inspection") for key, value in categories.items()] if pilot else [])
    write_csv(out / "summary_metrics.csv", ["metric", "value", "unit", "notes"],
              [dict(zip(["metric", "value", "unit", "notes"], item)) for item in metrics])

    # Frontend display layer; full geometries stay in the GeoPackage.
    display = gdf.to_crs("EPSG:4326")
    display.geometry = display.geometry.simplify(0.00003, preserve_topology=True)
    display[["site_id", "priority_rank", "area_m2", "farm_context", "geometry"]].to_file(out / "display_sites.geojson", driver="GeoJSON")
    # Compact image-pixel polygons for the standalone offline reviewer UI.
    def pixel_geometry(geom):
        from shapely.geometry import mapping
        simple = geom.simplify(15, preserve_topology=True)
        return mapping(shapely_transform(lambda x, y, z=None: ((x - transform.c) / transform.a,
                                                               (y - transform.f) / transform.e), simple))
    (out / "display_sites_pixels.json").write_text(json.dumps({
        "width": int(labels.shape[1]), "height": int(labels.shape[0]),
        "sites": [{"site_id": site["site_id"], "priority_rank": site["priority_rank"],
                   "farm_context": site["farm_context"],
                   "x": round((site["geometry"].representative_point().x - transform.c) / transform.a, 1),
                   "y": round((site["geometry"].representative_point().y - transform.f) / transform.e, 1),
                   "geometry": pixel_geometry(site["geometry"])}
                  for site in sites]
    }, separators=(",", ":")))
    (out / "run_config.json").write_text(json.dumps({**config,"before":str(before),"after":str(after),
        "aoi":str(aoi),"period_1":period_1,"period_2":period_2,"working_crs":str(crs)}, indent=2) + "\n")
    if pilot: print("Exploratory validation:", categories, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=ROOT / "backend/config/detection.json")
    parser.add_argument("--out", type=Path, default=ROOT / "outputs")
    parser.add_argument("--development-only", action="store_true")
    parser.add_argument("--before", type=Path)
    parser.add_argument("--after", type=Path)
    parser.add_argument("--aoi", type=Path)
    parser.add_argument("--scl-before", type=Path)
    parser.add_argument("--scl-after", type=Path)
    parser.add_argument("--period-1")
    parser.add_argument("--period-2")
    args = parser.parse_args()
    custom = any((args.before,args.after,args.aoi,args.scl_before,args.scl_after,args.period_1,args.period_2))
    if custom and not all((args.before,args.after,args.aoi,args.period_1,args.period_2)):
        parser.error("Custom runs require --before, --after, --aoi, --period-1 and --period-2")
    build(args.config, args.out, args.development_only,
          args.before or BEFORE, args.after or AFTER, args.aoi or AOI,
          args.scl_before if custom else SCL_BEFORE,
          args.scl_after if custom else SCL_AFTER,
          args.period_1 or "2023-08-17", args.period_2 or "2025-08-16", not custom)
