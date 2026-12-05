# Starkstellar — Construction Change Review

Uzspace Hackathon Challenge 2 prototype for the New Tashkent pilot area. The aim is an easy-to-use review tool for planning and construction oversight teams: compare imagery, find substantial construction-related physical changes, inspect evidence, and export a queue for human review. A satellite change cannot determine legal status. Every alert has `status=requires_review`.

## Current state

- [Challenge brief](Illegal%20Construction%20Monitoring.pdf) is the source of the official requirements.
- [Local data pack](uzspace_ch2_new_tashkent_pack/README.md) is present, including the pilot boundary, aligned Sentinel-2 imagery from 2023-08-17 and 2025-08-16, OSM context, 8 development examples, 26 validation points, and CSV templates.
- `new_tashkent_review.qgz` now saves both dated rasters, the pilot boundary, and the development points.
- `backend/detect.py` produces an initial set of site polygons, queue, summary metrics, image previews and exploratory diagnostic results. `app/` is an offline reviewer UI for inspecting these outputs and uploading another compatible image pair. This is an **exploratory baseline** with significant agricultural false-alarm risk, not a validated government-ready detector.

See the [full MVP plan](docs/MVP_PLAN.md) for the product, technical approach, quality gates, deliverables, and 24-hour build sequence. [PROJECT_CONTEXT.md](docs/PROJECT_CONTEXT.md) preserves decisions carried over from the earlier discussion.
The proposed interface redesign is in [DESIGN_PLAN.md](docs/DESIGN_PLAN.md); it is a decision draft and has not changed the current UI.
Six visual mockups are in `design/`; they use the actual pilot imagery and output counts and are design-only.

## Run locally on this Mac

The launcher uses the GIS packages bundled with `/Applications/QGIS.app` and Python 3.12 from `/Library/Frameworks/Python.framework/Versions/3.12`. No additional Python packages are required on the current machine.

```sh
./backend/qgis_python.sh backend/detect.py
python3 backend/serve.py --port 8765
```

Open `http://localhost:8765` in your browser. The local server only listens on `127.0.0.1`. Choose **New image pair** to upload compatible GeoTIFFs, dates and an AOI (optional SCL masks); each result is saved separately under `runs/`. The upload endpoint and background processing were exercised directly with a 500 × 500 pilot crop. This sandbox prevented opening a local listening socket, so the live browser layout and interactions still need a normal local check on your Mac. You can also first run `./backend/qgis_python.sh backend/detect.py --development-only` to inspect the eight development examples without reading the 26 diagnostic points.

On another machine with Python 3.12, install the dependencies in a virtual environment (`python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`) and substitute `.venv/bin/python` for the launcher in the detector command. Serve with any Python 3.12+ interpreter. The data pack must be unpacked at `uzspace_ch2_new_tashkent_pack/` next to the code; obtain it from the challenge's official local data pack link. Verify the run with `python3 backend/verify_outputs.py outputs --pilot`.

For another georeferenced six-band pair with B02, B03, B04, B08, B11, B12 in that order, run:

```sh
./backend/qgis_python.sh backend/detect.py --before /path/to/before.tif --after /path/to/after.tif --aoi /path/to/boundary.gpkg --period-1 YYYY-MM-DD --period-2 YYYY-MM-DD --out /path/to/new-run
```

The first image must be in a projected metre-based CRS. The script resamples the second image to its grid, expects DN / 10000 reflectance, and optionally accepts `--scl-before` and `--scl-after` masks. Without SCL masks, clouds/shadows are **not** automatically removed. A 500 × 500 crop of the provided imagery was smoke-tested through both CLI and upload processing; an independent external scene pair has not been tested.

## Current method and limits

The detector compares NDVI, NDBI and visible brightness, filters cloud/invalid SCL classes, labels 8-connected candidate pixels, removes regions under 1,000 m², and suppresses some homogeneous crop-like regions based on local texture. It retains former farmland when substantial heterogeneous change is present. The texture rule also discards some real changes. The `farm_context` field warns about remaining field-like sites; the portal at `open.ngis.uz` is **not integrated** and no farm parcel data has been copied.

The current output contains 5,188 candidates covering about 74.9 km². That is far too broad to interpret as verified construction. The 26-point report currently has 5 supported detections, 1 false positive, 5 misses, 9 correctly unchanged and 6 uncertain. We inspected an earlier baseline's diagnostic before refining the crop filter, so these later numbers are explicitly **exploratory, not independent validation**. The reference labels themselves are image-derived and not field-verified. Further visual error analysis and an independent test area are needed before making an accuracy claim or government-use claim.

## Submission and attribution notes

Team: **Starkstellar**. Exact members and roles still need to be provided by the team before public submission. Significant AI assistance: an OpenAI coding assistant drafted the initial detector, review UI and documentation. Team members must inspect, explain and own the method, code and results before presenting them. Data provenance and licences are recorded in the data pack README: modified Copernicus Sentinel-2 (Copernicus Data Policy) and OpenStreetMap contributors (ODbL). No personal or owner data is used.

## Required results

The challenge requires these files in `outputs/`:

| File | Content |
| --- | --- |
| `summary_metrics.csv` | Candidate count and total area in m² and ha, computed inside the pilot boundary. |
| `review_queue.csv` or `.geojson` | All post-MMU candidate sites, with location, area, dates, rank, evidence, and `requires_review`. |
| `candidate_sites.gpkg` | All post-MMU site polygons in EPSG:32642, with IDs matching the queue. |
| `validation_results.csv` | One row for each of the 26 held-out validation points. |

The app or map should display the dated before/after imagery and alert polygons, support a site detail view and export, and explain priority and uncertainty. The 26-point summary must cover supported detections, false positives, missed changes, correctly unchanged, and uncertain references; counts must sum to 26.

## Data and reproducibility

The imagery is already aligned to a 10 m EPSG:32642 grid. Bands 1–6 are B02, B03, B04, B08, B11, B12; reflectance is DN / 10000, with NoData 65535. Compute site area in EPSG:32642. The default minimum mapping unit is 1,000 m² (10 connected pixels). Tune only with the 8 development examples; reserve the 26 validation points for the final diagnostic check. OSM buildings and roads are context, not proof of construction age or permission.

The raw data pack is approximately 114 MB. If this folder becomes a Git repository, exclude the pack from commits and document how a teammate supplies it locally. Preserve attribution from the data pack README.
