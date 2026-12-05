# Starkstellar interface redesign — decision draft

**Status:** design proposal only. No interface changes are authorised by this document.  
**Reference:** current desktop screenshot shared on 5 December 2026.

## Visual walkthrough

These are **design mockups** rendered with the project's real 2023/2025 preview imagery and current output counts. They do not change or replace the working app. Re-render them with `./backend/qgis_python.sh design/render_mockups.py` after changing the design script.

| Screen | File | Main point |
| --- | --- | --- |
| Desktop Overview | `design/01_overview_desktop.png` | Calm entry, one main action, limited priority list. |
| Desktop Review | `design/02_review_desktop.png` | Full-bleed image comparison, collapsible queue, on-demand evidence drawer. |
| Mobile Review | `design/03_review_mobile.png` | Map-first layout with queue bottom sheet. |
| Mobile Site Detail | `design/04_site_detail_mobile.png` | Focused evidence, technical details collapsed. |
| Desktop Comparisons | `design/05_comparisons_desktop.png` | Four-step import and recent runs. |
| Desktop Results | `design/06_results_desktop.png` | Diagnostics and exports in one reporting view. |

`design/07_mobile_flow.png` places the two phone screens side by side for a quick review of the mobile flow.

## What the current screen gets right

- The visual language is already clean and credible: light background, restrained green, readable type, clear `requires_review` status.
- Before/after imagery, site polygons, export, and evidence all exist in one working flow.

## What needs to change

The three permanent columns compete for space. The left queue shows many nearly identical rows, the image is a small island inside a large pale map canvas, and the right evidence panel contains dense technical text before a reviewer has chosen what to inspect. The header mixes project context, importing, results, and exporting. In the screenshot, site `CHG-00043` is open while the visible queue starts around `#21`, so selection context is easy to lose. The “Info” button duplicates “Method & results.” The first impression is a busy analysis tool instead of a guided review product.

## Proposed navigation

| Page | Primary question | Content | Main action |
| --- | --- | --- | --- |
| **Overview** | What needs attention? | Current run, two or three carefully labelled summary cards, compact pilot map/preview, a few priority sites, data/quality notice. | **Start reviewing** |
| **Review** | What changed at this location? | Large before/after map, collapsible queue, site detail on demand. | Select site, inspect imagery, record a review note. |
| **Comparisons** | Which imagery is being analysed? | Runs list, new image-pair wizard, input checks, processing progress. | Create comparison / open a run. |
| **Results** | What can we report and export? | Metrics, 26-point exploratory diagnostic for the pilot, limitations, method summary, download controls. | Export queue, polygons, metrics. |

Top navigation should show these four destinations and the active run. Keep **New comparison** as a clear action in Comparisons and perhaps a secondary shortcut on Overview. Put export in Results and the Review toolbar, not as the visual centre of every page. One “About this result” link can lead to Results; remove the duplicate Info control.

## Page layouts

### 1. Overview: calm entry point

- Header: `New Tashkent · 2023 → 2025`, plus a small **Exploratory analysis** label.
- Primary card: a strong satellite preview with a restrained outline and one sentence explaining the workflow. Button: **Open review workspace**.
- Three compact cards below: candidate sites, candidate area, and sites needing closer inspection. Label numbers as candidate physical changes, never verified construction.
- A short list of 3–5 priority sites with useful descriptions and a link to each in Review. Put detailed metrics, methodological caveats, and all exports on Results.

### 2. Review: imagery gets the space

- Default desktop layout: **collapsible queue (~280–320 px) + map filling the rest**. Do not keep the evidence panel permanently open.
- Selecting a site animates the map to its polygon and opens a **right drawer (~360–400 px)**. The queue highlights and scrolls the selected row into view. Closing the drawer returns full width to the map without losing selection.
- In the map, imagery fills the usable viewport at an appropriate crop. `Fit area` and `Focus site` are distinct actions. A selected site's outline is visually dominant; nonselected candidates are subtle, with a toggle for all outlines.
- Compare modes: default **swipe**; optional **side by side** for close examination. Dates stay next to the imagery. Keep zoom, fit and compare controls together in one small floating toolbar. Avoid placing controls across three distant corners.
- Queue rows: site ID, area, rank, one concise reason or crop-risk cue. Search and filters stay at the top. Show an explicit result count. A selected row remains visible after list updates.
- Detail drawer order: status → paired dated crops → area/location → one plain-language reason → expandable **Technical evidence** (indices, texture, caveats) → reviewer note/state. The human review state is separate from immutable detector `requires_review` status. Do not make unsupported claims about legality.
- Exports remain accessible from the Review toolbar, but open a small menu listing queue CSV and polygon GPKG rather than one ambiguous button.

### 3. Comparisons: guided import

Replace the dense upload modal with a short page flow:

1. **Images:** choose before/after GeoTIFFs and dates. Display the expected band order and reflectance scale before upload.
2. **Area and masks:** choose boundary and optional SCL files. Explain what missing cloud masks mean.
3. **Check inputs:** show CRS, pixel size, overlap, valid-pixel coverage, dates, and any incompatibility in plain language. Stop on fatal errors; warn on seasonal mismatch or no mask.
4. **Process:** progress with named stages (align → score → polygonize → export), then a clear **Open review** action.

Show previous runs as simple cards with dates, AOI, processing state, and `Open`. Avoid implying the site automatically fetches arbitrary satellite imagery; this workflow analyses files the reviewer supplies.

### 4. Results: transparent and exportable

- Summary figures and methodology in a readable two-column layout.
- Diagnostic table with all five categories and links to example sites; identify the current pilot evaluation as exploratory rather than independent.
- Short limitations section, especially agricultural changes, 10 m resolution, and no permit records.
- Separate download cards for `summary_metrics.csv`, `review_queue.csv`, `candidate_sites.gpkg`, and `validation_results.csv` when available. Custom runs without labels should say **No reference set provided**.

## Visual system and motion

Use warm white surfaces, pale cool-green map chrome, deep green for primary actions, and amber only for review attention. Keep one main heading and one primary action per page. Use consistent 8 px spacing steps, generous 20–28 px content padding, and a restrained type scale (roughly 12–14 px body, 22–28 px headings). Custom simple icons can replace repeated text labels where their meaning is clear; retain tooltips and accessible names.

Motion should show cause and location: drawer slide/fade about 200 ms, page content fade about 180 ms, map focus about 300 ms, and subtle row highlight after selection. Use a compact loading state for image and run transitions. No looping decorative animation. Respect `prefers-reduced-motion` and keep keyboard focus visible.

## Responsive behaviour

| Screen | Navigation | Review behaviour |
| --- | --- | --- |
| Wide desktop | Top navigation | Queue + expansive map; detail as on-demand drawer. |
| Laptop/tablet | Compact top navigation | Queue can collapse; detail overlays map and can close. |
| Phone | Bottom navigation or compact page tabs | Full map, queue as bottom sheet, detail as a separate full-height sheet. Never cram three columns into a narrow viewport. |

## Design acceptance checks

1. A first-time user can reach a high-priority site from Overview in two actions and tell which dates are being compared.
2. Selecting a queue item puts its polygon near the centre of the map, highlights the matching row, and shows the correct two image crops.
3. The map occupies most of the Review page; there is no large unexplained empty frame around the imagery.
4. Main actions and states remain understandable at 1440 px desktop, a 13-inch laptop, and a phone width. No horizontal page scrolling.
5. Keyboard navigation, visible focus, labels, contrast, and reduced-motion preference work.
6. The redesign keeps all existing processing and export functionality. Accuracy work remains a separate next pass.

## Suggested build order after choosing the direction

1. Establish navigation and separate Overview, Review, Comparisons and Results without changing detector outputs.
2. Rebuild Review around the large map and on-demand detail drawer; fix map fit and selected-row synchronization.
3. Move import into the guided Comparisons flow and exports/diagnostics into Results.
4. Add responsive sheets and purposeful motion; review in a real browser at desktop and phone widths.

**Decision to make before coding:** approve this four-page structure, or choose a lighter three-page version by combining Overview and Results. The four-page structure is recommended because it gives the review map room while keeping the method and exports easy to find.
