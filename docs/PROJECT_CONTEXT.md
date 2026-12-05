# Project context and build direction

This note captures the hackathon decisions from the previous conversation so work can continue in this project folder. It is a working brief, not a record of every message or screenshot.

## Goal

Build a real, professional MVP that an oversight officer could use without learning QGIS: the map should make meaningful change easier to see than isolated dots, explain why a site was flagged, and accept other compatible before/after image pairs. Keep the first demo grounded in the supplied New Tashkent scenes and the official output requirements.

Team name: **Starkstellar**.

## Product workflow

1. Choose the New Tashkent pilot (or import a compatible area and dated image pair).
2. View 2023 and 2025 imagery with a simple before/after comparison, boundaries, and change polygons. Show dates and resolution.
3. Open a ranked review queue. Selecting a row zooms to the polygon and shows side-by-side evidence, site area, change type, priority reason, confidence/caveats, and `requires_review`.
4. Let a reviewer record a human decision separately from the detector output and export the required queue and site polygons. Do not imply the reviewer has verified legal permission unless actual approval records were checked.
5. Show the project summary and 26-point diagnostic table, including false positives and missed changes. The sample is image-based and is not a field-verified, area-wide accuracy estimate.

For a new image pair, first check CRS, band mapping, pixel size, overlap, dates, NoData, reflectance scale, and scene quality. Reproject and align to a common grid before running detection; display a clear error when incompatible inputs cannot be processed. Reuse the same output schema and label every flag `requires_review`.

## Detection and validation contract

- Identify substantial construction-related physical change at 10 m scale: new large structures, foundations, paved areas/roads, and related earthworks. Crop cycles, bare soil, shadows, minor resurfacing, and demolition alone are common confounders.
- Use a transparent spectral/change method and explicit filtering for vegetation/agriculture and scene classification. The precise thresholds and priority formula still need implementation and development-set tuning; no performance claim has been established.
- Group 8-connected changed pixels into sites, polygonize, clip to the pilot boundary, and apply the default 1,000 m² MMU. Document any different MMU or grouping rule.
- Give all remaining sites stable `site_id` values. Coordinates in the CSV queue are representative points within polygons, transformed to EPSG:4326. Polygon geometry and area calculations stay in EPSG:32642.
- For the validation check, a point is flagged when it falls within a candidate polygon or within 10 m of one. The five mutually exclusive category counts must sum to 26; the 6 reference points labeled `uncertain` stay in the uncertain category regardless of model output.
- Choose parameters with the 8 labeled development points only. Do not tune after examining the 26 validation outcomes.

## Guardrails

- Product title: **Construction Change Review** (or **Construction Change Review Queue**). Do not label an alert illegal or unpermitted.
- The current pack has no approval records. Missing OSM features or missing approvals cannot establish illegality. Any demonstration approval records must be conspicuously labeled `SYNTHETIC` in files, UI, and video.
- Keep sites as locations; do not attach personal or owner identities.

## Build sequence

1. Verify the QGIS scene display and inspect the 8 development points. Implement and document a reproducible detector on the supplied imagery.
2. Generate the four required `outputs/` artifacts and inspect the top sites against the imagery. Freeze parameters, then run the 26-point diagnostic check.
3. Build the usable map, before/after viewer, ranked queue, site detail, and export controls around those outputs.
4. Add the compatible image-pair import and validation workflow. Test with a second image pair when one is available; do not claim arbitrary imagery works until tested.
5. Record a three-minute Stage 1 video showing the dates, detection, false-positive handling, top alert, and `requires_review`; prepare a direct live demo under 60 seconds for Stage 2.

## Existing local assets

- `Illegal Construction Monitoring.pdf` — 10-page official challenge brief.
- `uzspace_ch2_new_tashkent_pack/` — imagery, pilot boundary, OSM context, development and validation samples, templates, provenance.
- `new_tashkent_review.qgz` — QGIS project saved with both dated scenes, boundary, and development points.
- `backend/detect.py`, `app/`, `outputs/` — an exploratory detector and offline reviewer app now exist. The first farm-suppression refinement misses some image-derived reference changes; the 26-point report is exploratory because an earlier diagnostic was already viewed. See README for current numbers and run steps.

No previous chat images, generated design mockups, or full chat transcript have been copied into this folder. If a specific visual from that conversation is needed as a file, it must be provided or exported separately.
