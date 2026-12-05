# Starkstellar — Construction Change Review MVP plan

**Working plan · 5 December 2026**  
**Pilot:** New Tashkent, 17 August 2023 → 16 August 2025  
**Primary user:** municipal planning or construction oversight reviewer  
**Source of requirements:** `Illegal Construction Monitoring.pdf` and the local data pack README

## Short execution plan

1. **Preserve the QGIS work:** saved with both dates and development examples.
2. **Build the detector:** compare the aligned 2023/2025 Sentinel-2 scenes, suppress clouds and ordinary farm/crop changes, then generate construction-related candidate polygons of at least 1,000 m². Keep genuine development on former farmland.
3. **Check the results:** tune only on eight development examples; freeze settings; report all 26 validation points, false positives, missed changes and limitations.
4. **Create the officer app:** before/after swipe map, clear polygons, ranked queue, evidence and reasons for each site, and required CSV/GeoPackage exports.
5. **Support other imagery:** validate and process a compatible georeferenced six-band image pair through the same pipeline; test this separately.
6. **Ship the evidence:** public reproducible GitHub repo, honest README and AI disclosure, working three-minute video, and a short live demo. Every alert remains `requires_review`.

**Current build status:** the first detector, four required exports and offline review UI are implemented. A cropped pair passes both CLI and uploaded background-run processing checks; the browser has a new-image-pair form and run switch, but its visual interaction still needs checking in a normal local browser. The present 5,188-site queue is too broad, crop filtering misses real changes, and validation after the first viewed baseline is exploratory. Next: audit farm-like sites and missed changes using development or independent examples, integrate a permitted agricultural context layer if available, and test the UI with an independent scene pair.

## 1. Outcome and definition of done

Build a working local web app that turns two georeferenced satellite observations into an understandable **construction change review queue**. A reviewer opens the map, compares the same location at both dates, selects a candidate polygon, sees why it was flagged, and exports the required results. The app must also accept another compatible dated image pair and run the same workflow after validating the inputs.

**Done means:** a real detector has produced all four required `outputs/` files for the pilot; every post-MMU site is represented; the map and queue use those actual outputs; all 26 validation points have a diagnostic category; a second compatible image pair or a controlled subset run has exercised the import flow; and the demo can be completed without opening QGIS. Do not present detection as proof that a site lacks permission. Every alert's immutable detector status is `requires_review`.

### The product in one screen

| Area | What the reviewer sees and does |
| --- | --- |
| Header | Project name, area and comparison dates, `New image pair` action, export menu. |
| Left panel | Searchable ranked site queue with area, priority, review state, and filters. A row selects and zooms to its polygon. |
| Main map | True-colour imagery with **Before / After** toggle and a swipe comparison; clear polygon outlines, not a cloud of undifferentiated dots. Side-by-side is available for detailed inspection. |
| Site detail panel | Site ID, area, two dated image crops, observed change, site-specific priority reason, uncertainty/caveat, `requires_review`, and a separate human review note/state. |
| Summary view | Candidate count and area, method/limitations, and the five-category 26-point diagnostic table with examples. |

Use a light, readable layout with restrained colour: neutral base, amber polygons for review, and a distinct selected outline. Keep map controls visible but sparse. On a narrow screen, make the queue and detail panel drawers so the map remains useful. Show a short legend and imagery dates at all times. A marker can help navigation, but the **polygon and before/after evidence** are the main visual proof of a physical change.

## 2. Current starting point

The folder contains the ten-page challenge brief, the ~114 MB local data pack, and `new_tashkent_review.qgz` now saved with both scenes and development points. The screenshots show the side-by-side QGIS comparison. The detector, outputs and app have since been started; see the README for the current runnable status and caveats.

The screenshots demonstrate that imagery can be compared; they do not establish detector quality. The current implementation uses the GIS packages inside QGIS.app through `backend/qgis_python.sh`, plus a standalone Python HTTP server for the pilot app. The outputs are exploratory and must be inspected before submission.

## 3. System design

```mermaid
flowchart TD
    A["Dated GeoTIFF pair + AOI"] --> B["Validate and align inputs"]
    B --> C["Mask, score, and group changes"]
    C --> D["Candidate polygons + ranked queue"]
    D --> E["Map, evidence, review, export"]
    D --> F["Frozen 26-point diagnostic"]
```

**Recommended implementation:** Python for reproducible geospatial processing (`rasterio`, `numpy`, `scipy`, `shapely`, `pyproj`, `geopandas` or Fiona/OGR), a small FastAPI service for jobs, tiles/crops and site queries, and a React map interface using MapLibre GL JS. Generate or serve RGB raster tiles from each GeoTIFF and serve polygons as GeoJSON by map extent or from a simplified display layer; preserve full-resolution polygons for exports. Long image processing runs as a background job with progress and errors, not inside a browser request. Keep the initial deployment local and offline except for installation; the pilot's local imagery should work without a third-party basemap.

Store run configuration and artifacts per comparison, for example `runs/<run_id>/config.json`, preview tiles, site geometry, and outputs. The published `outputs/` directory contains the canonical New Tashkent submission files. A run records input checksums, dates, CRS, band order, thresholds, MMU, method version and generation time. These make a result reproducible and prevent two different image pairs from sharing ambiguous site IDs.

### Input contract for a new comparison

Required: two georeferenced GeoTIFFs, acquisition dates, an AOI polygon, and band assignments for blue, green, red, NIR, SWIR1, SWIR2. Accept a companion scene-classification/cloud mask when supplied. Check readable rasters, matching coverage, valid CRS, resolution and transform, supported data types, reflectance scaling, NoData, and an overlapping AOI. Reproject/resample the second raster to a declared working grid, with nearest-neighbour resampling for masks. Warn when seasons differ substantially, cloud/shadow coverage is high, or resolution is too coarse for the chosen MMU. Reject pairs without enough spectral bands for this detector; RGB-only images may be displayed for visual comparison but cannot use the six-band change method. The pilot pair is already aligned at 10 m EPSG:32642 and uses DN / 10000 with NoData 65535.

**Import acceptance:** a second compatible pair can be processed with the same validation, progress, map, queue, and export pathway. A controlled crop of the provided aligned scenes is suitable as a pipeline smoke check; to claim compatibility with independent imagery, test a genuinely separate compatible pair and document its source and limitations.

## 4. Detection method and site generation

Build a transparent baseline before adding ML. Use the eight `dev_examples.gpkg` points for method exploration and threshold selection. Record the chosen parameters **before** reading validation outcomes. The following is a starting method to test, not an asserted final rule:

1. Read the six reflectance bands in spatial windows and mask NoData, clouds, cloud shadows, invalid SCL classes, and pixels outside the pilot AOI.
2. Compute per-date NDVI, NDBI, BSI, brightness and relevant band changes. Look for substantial newly bright/built-like surfaces and vegetation-to-development transitions. Bare soil can also have strong NDBI/BSI responses, so do not equate an index increase with construction.
3. Suppress common noise with a conservative valid-pixel mask, a local neighbourhood/texture check where useful, existing-road context only when it genuinely helps, and explicit crop/soil caveats. Inspect the development examples and several surrounding patches at both dates. Keep any filter's effect auditable.
4. Threshold the candidate mask using parameters selected on the development examples and physical reasoning. Apply 8-connected components, polygonize, clip to the AOI, and discard sites smaller than **1,000 m²** by default. Do not quietly merge adjacent sites across a buffer; if merging is later necessary, specify the rule and recompute the outputs.
5. Calculate each polygon's area in **EPSG:32642**. Create a representative interior point and transform only its queue coordinates to EPSG:4326. Assign deterministic site IDs after stable sorting (for example, centroid coordinate then area), with stable output for identical inputs and parameters.
6. Compute a review score from documented factors such as candidate area, strength/consistency of change and contextual proximity; rank descending with deterministic ties. Write a concrete, site-specific `priority_reason` for at least the top 20 sites (all sites if fewer). Put spectral observations and caveats in `evidence_note`. Do not call a spectral score a calibrated probability.

The site queue and polygon GeoPackage must contain **all** sites surviving the MMU, even if the UI initially shows only the top 20. Small buildings below 10 m resolution, short-lived changes between observations, and bare earthworks without clear structures remain limitations. Inspect the largest connected regions and a selection of low-ranked regions to catch agricultural fields masquerading as whole development sites.

### Agricultural fields and the National Geoinformation Portal

The organisers also pointed to [Uzbekistan's National Geoinformation Portal](https://open.ngis.uz/). The government description says it can show cadastral parcels and a parcel's intended land use. This is valuable **context** for recognising fields; we have not yet verified that a dated, downloadable agricultural polygon layer covering the pilot is available or that its terms permit bulk reuse. Inspect the portal's available layers and use conditions first. Record layer name, publisher, acquisition/update date, spatial coverage, licence/access method and geometry quality. If permitted, obtain a documented agricultural layer and transform it to EPSG:32642; otherwise keep a manual portal cross-check for selected examples and use the spectral/context rules below. Never scrape or silently derive a bulk mask from the site.

**Filter rule:** do not exclude every pixel inside a farm parcel. A field in 2023 may genuinely become a large construction site by 2025. Mark *likely crop-cycle change* when the imagery shows field-shaped, homogeneous vegetation/soil turnover without persistent built-like structure, paved access, or coherent development earthworks. Use an available farm layer to lower review priority or trigger extra evidence checks for these ambiguous candidates; retain strong construction evidence even when it intersects agricultural land. Save the `farm_context` flag and the specific evidence/caveat in the site record. Review false positives and missed construction examples among farm-associated sites before freezing parameters, and report the effect of this filter on candidate counts and the held-out diagnostic without tuning to the 26 points.

## 5. Validation and quality gates

The 26 validation points were intended as a **held-out self-diagnostic**, not tuning data or field-verified truth. An initial baseline report was viewed before the crop filter was refined; all later runs must therefore be described as exploratory. Overlay each point on the complete site polygons. A point is flagged if inside a polygon or within 10 m of one. Assign exactly one category:

| Reference label | Flagged? | Category |
| --- | --- | --- |
| `construction_change` | Yes | Supported detection |
| `unchanged` | Yes | False positive |
| `construction_change` | No | Missed change |
| `unchanged` | No | Correctly unchanged |
| `uncertain` | Either | Uncertain case |

Export one row per point with `point_id`, `suggested_label`, `model_output`, `category` and useful site/evidence notes. The five totals must sum to **26**, and the six uncertain reference labels must stay in the uncertain group. Show at least one concrete example and caveat for each nonempty category. If results disappoint, report them honestly; do not retune on the validation points. Any later changed method is a new version whose diagnostic remains explicitly exploratory.

Automated checks should verify raster alignment, area units, no geometry outside the AOI, 8-connected/MMU handling on small fixtures, consistent IDs and counts across exports, queue `status` values, no missing top-20 reasons, 26 unique points, and mutually exclusive validation categories. Visually inspect a short list of candidate and control sites at both dates. Numbers from this 26-point set must not be described as area-wide accuracy or a measured count of unpermitted construction.

## 6. Exports and submission contract

| Required path | Acceptance check |
| --- | --- |
| `outputs/summary_metrics.csv` | Follow the provided `metric,value,unit,notes` template. Report `candidate_change_sites_count`, `candidate_change_total_area_m2`, and `candidate_change_total_area_ha` from post-MMU polygons inside AOI. |
| `outputs/review_queue.csv` | Follow the template's `site_id,lat,lon,area_m2,period_1,period_2,priority_rank,priority_reason,status,evidence_note`; one row per site, all `requires_review`, ranks start at 1. Optional `change_type`, `confidence`, `sensors_used` may be added. |
| `outputs/candidate_sites.gpkg` | Every post-MMU polygon, EPSG:32642, matching queue IDs and areas. |
| `outputs/validation_results.csv` | All 26 points, with the five category counts reproducible from its rows. |

Also provide a concise root README with installation/run steps, pack download and local path, exact scene IDs/dates/bands, parameter decisions, method diagram, example screenshots, attribution, and candid limitations. Exclude the 114 MB raw data pack and run caches from a public Git repository; the required final outputs remain included. A reviewer should be able to recreate outputs from the pack without the original machine's absolute paths.

## 7. Execution plan for a 24-hour build window

### Jury scoring and stage gates (pitch-training slides)

| Criterion | Weight | Evidence we must show |
| --- | ---: | --- |
| Working solution and live demo | 30% | Runs live on real imagery; every claimed function works. **Critical gate:** average score at least 5/10 on this criterion to advance to Stage 2 (top 10). |
| Data and methods | 20% | Appropriate Copernicus scenes, justified GIS/change method, documented provenance. |
| Validation and result quality | 20% | Quantitative diagnostic, failures and limits stated honestly. |
| Reproducibility and documentation | 15% | Public repo, complete README, runnable by a new expert. |
| Independent technical contribution | 15% | Explain our own implementation and disclose significant AI assistance. |

Four experts score independently in whole numbers. The training slides describe 9–10 work as running live on new expert input, with quantitative results and honest failure cases, reproducible from README alone, and explainable code. Treat this as an aspiration to demonstrate, not a promised score. Prioritize the working app and real results before pitch polish.

**README seven-point check:** team and challenge; each real team member's exact contribution; project description; method and data dates/resolution/licenses; dependencies and installation/access; exact prototype and reproduction commands; explicit disclosure of significant AI-assisted components. Do not copy the example slide's fictional “OrbitCheck” team or assign its named roles to Starkstellar. Before submission, verify the GitHub repository is public in a private/incognito browser and includes exportable results. The slide says submit the URL on `hackathon.uzspace.uz` **before 12:00**, but does not give a date or timezone in the photo; verify those with organisers before relying on the deadline.

| Time budget | Work and tangible checkpoint | Gate to proceed |
| --- | --- | --- |
| 0–2 h | Save QGIS project; set up Python environment; inspect band metadata, masks, AOI, eight dev examples and output templates. | Both scenes read at the expected grid; exploratory notes and baseline config recorded. |
| 2–7 h | Implement valid-pixel handling, indices/change score, filtering, 8-connected polygon sites, MMU and local preview overlays. | A subset and full AOI run complete; clear changes appear as polygons, not just dots. |
| 7–10 h | Tune on the eight development points; inspect agricultural false positives; freeze method and ranking. | Parameters and trade-offs recorded before validation. |
| 10–13 h | Produce four canonical outputs and run the 26-point diagnostic; correct code/schema bugs without tuning to labels. | Counts/IDs/areas agree, 26 categories sum, all statuses valid. |
| 13–19 h | Build local map app, imagery comparison, queue, site detail and exports from real outputs. | End-to-end officer path works, including mobile layout. |
| 19–21 h | Add new compatible pair input checks and background processing; smoke test a cropped pair. | Invalid input explains the problem; valid input creates a new run. |
| 21–24 h | End-to-end QA, documentation, screenshots, Stage 1 video and Stage 2 demo practice. | Fresh local start opens the pilot; outputs and video tell the same story. |

If time is tight, finish and verify the **detector + four outputs + readable before/after review app** before polishing import or optional features. A partially implemented import must be labeled experimental. Leave approval matching, SAR, Galileo, owner data, and advanced AI for later; none is needed to meet the challenge's core deliverables.

### Demo script

**Stage 1, five minutes strict:** 0:00–3:00 prerecorded MVP video (60%); 3:00–5:00 jury Q&A (40%). Team leader plays the video saved locally; experts simultaneously inspect GitHub, README, and code. The top 10 advance. Video outline: 20 s problem and legal distinction; 40 s dates/AOI and before/after; 50 s polygon and top site's evidence/reason; 35 s false positive filtering and honest limitations; 25 s metrics, all-site queue and 26-point diagnostic; 10 s export and closing. Show the actual app and generated outputs, not static mock data.

**Stage 2, seven minutes strict (top 10):** 0:00–1:15 hook and method; 1:15–3:45 mandatory MVP video (the same ≤3-minute video); 3:45–5:00 results and team; 5:00–7:00 live Q&A with a mandatory live demonstration. Prepare a ≤60-second live path inside that final two-minute segment: open preloaded pilot → select top-ranked site → swipe imagery and inspect polygon/reason/status → open summary → export queue. Precompute results so live processing is not part of the timed demo.

**Post-hackathon pilot story, clearly future work:** month 1 explore Sentinel-1 SAR as a co-sensor for bare-ground versus structure confusion; month 2 co-review a limited top-site set with city inspectors; month 3 test quarterly runs and real permit cross-checks if authorised data becomes available. These are example milestones from the training slide, not current capabilities or committed partnerships.

## 8. Immediate next task

Run the local review app and inspect the top 20 polygons at both dates, recording which are field turnover, earthworks, paving or structures. Audit the missed development example and farm-associated examples without treating the viewed validation labels as a fresh test set. Improve the farm filter on independent examples, then test an independent image pair and run the output verifier. The existing app and exports are a working baseline; they are not yet a credible government-ready result.
