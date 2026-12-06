# CSatelite | Starkstellar — Earth Observation & Intelligence

**Illegal Construction Monitoring | Uzspace Hackathon**

## Team & Roles

- **Zayd Pulatov** — Team Leader, Data Collector
- **Amirbek Sultonov** — Main Developer
- **Mehridin Bohodirov** — AI Trainer

---

## Project Description

**Starkstellar** is a satellite imagery analysis platform developed for the **Uzspace Hackathon** to detect and monitor potential unauthorized construction.

The platform combines mathematical change detection, artificial intelligence, geospatial analysis and human expertise to help government agencies identify and prioritize locations requiring further inspection.

---

## Solution

We developed a multi-stage change detection pipeline:

1. **Mathematical Change Detection:** Computes multi-temporal spectral differences across satellite imagery to identify significant surface changes.
2. **AI Classification & Triage:** Refines detected changes using machine learning and categorizes candidate sites into four groups:
   - Construction changes
   - Agricultural changes
   - Unresolved changes
   - Conflicting classifications
3. **Human Verification:** Enables researchers to review satellite evidence and provide feedback through Research Studio, supporting future improvements in model reliability.

---

## Methodology

### Mathematical Colour & Spectral Filtering

We developed a mathematical change-tracking method based on spectral and colour patterns:

- **Blue:** Visible surface characteristics.
- **Green:** Vegetation and surface reflectance.
- **Red:** Soil characteristics and vegetation absorption.
- **Brown to Black:** Visual indicators of potential surface transformation.

Combined with spectral indices, surface brightness and texture analysis, these methods help distinguish substantial land transformations from routine environmental variations.

### Machine Learning Refinement

Starkstellar V3.5 combines mathematical and neural candidate generation with supervised machine learning classification.

The classification pipeline includes:

- Multispectral image comparison.
- Change candidate generation.
- Feature extraction.
- Gradient Boosting construction classifier.
- Logistic Regression agriculture classifier.
- Candidate classification and human review.

### Model Performance

| Classification | F1 Score |
|---|---:|
| Construction | 86.67% |
| Agriculture | 85.71% |

These results were obtained through exploratory grouped cross-validation. Independent validation remains pending.

---

## Experimental Results — V3.5

| Metric | Result |
|---|---:|
| Pilot area | New Tashkent, Uzbekistan |
| Observation period | August 2023 – August 2025 |
| Usable pilot coverage | 526.86 km² |
| Spatial resolution | 10 m |
| Total candidate sites | 9,197 |
| Construction candidates | 501 |
| Agricultural candidates | 954 |
| Unresolved candidates | 7,728 |
| Conflicting candidates | 14 |
| Total candidate area | 11,764.02 ha |

Detected candidates represent potential physical changes requiring further verification, rather than confirmed illegal construction.

---

## Platform Features

### Home

An immersive overview of the Starkstellar mission, observation area and key findings.

### Monitor

Interactive satellite imagery comparison, geographical change detection, candidate inspection and visual evidence exploration.

### Analysis

Spatial analysis and machine learning classification of detected land changes, supported by interactive maps and classification layers.

### Reports

A scientific reporting environment presenting experimental findings, model methodology, validation metrics, satellite evidence and downloadable analytical outputs.

### Research Studio

A human-in-the-loop research environment designed to combine artificial intelligence with human expertise.

Research Studio supports the verification of detected changes, identification of false positives and collection of feedback for future model improvements.

---

## Data & Resources

- **Uzspace Hackathon Dataset:** [hackathon.uzspace.uz](https://hackathon.uzspace.uz/) — New Tashkent Sentinel-2 L2A imagery acquired on August 17, 2023, and August 16, 2025.
- **Copernicus Data Space:** [Sentinel-2 Collections](https://dataspace.copernicus.eu/data-collections/copernicus-sentinel-missions/sentinel-2) — Supplementary satellite imagery resource.
- **OSCD Dataset:** [Onera Satellite Change Detection](https://rcdaudt.github.io/oscd/) — External satellite change detection benchmark.
- **NGIS Uzbekistan:** [open.ngis.uz](https://open.ngis.uz/) — Reference resource for identifying agricultural parcels in New Tashkent.
- **PyTorch:** [pytorch.org](https://pytorch.org/) — Neural network training and model development.
- **Scikit-learn:** [scikit-learn.org](https://scikit-learn.org/) — Supervised machine learning and classification.
- **OpenStreetMap:** [openstreetmap.org](https://www.openstreetmap.org/) — Supplementary geographical context.
- **Data Formats:** GeoTIFF, CSV, JSON, GeoJSON and [GeoPackage](https://www.geopackage.org/).

---

## Technology Stack

| Layer | Technologies |
|---|---|
| Frontend | HTML5, CSS3, JavaScript, Canvas API |
| Backend | Python, REST API |
| Machine Learning | PyTorch, Scikit-learn |
| Data Processing | NumPy, Pandas, SciPy |
| Geospatial Processing | QGIS, GDAL, Rasterio, GeoPandas, Shapely |
| Cloud Hosting | Cloudflare Workers |
| Database & Storage | Supabase |
| Version Control | Git, GitHub |

---

## Local Installation

Clone the repository:

```bash
git clone https://github.com/amirsultanov0-max/Starkstellar.git
cd Starkstellar
```

Install the required Python dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

With the required pilot data and analytical outputs available, launch the local server:

```bash
python3 backend/serve.py --port 8765
```

Open the local application:

[http://localhost:8765](http://localhost:8765)

Full geospatial processing requires the corresponding datasets and GIS dependencies.

---

## Cloud Architecture & Access

Starkstellar is deployed as a browser-accessible platform without mandatory sign-in or local installation for exploring the hosted pilot.

- **Cloudflare Workers:** Web hosting and application delivery.
- **Supabase:** Database infrastructure, research records and project storage.
- **Python Backend:** Geospatial processing, mathematical change detection and machine learning inference in the local research environment.

The hosted pilot provides access to published analytical results, satellite imagery and interactive visualizations. Full processing and model training are performed in the local research environment.

---

## Limitations & Future Development

Agricultural classification remains challenging because cropland patterns, vegetation and soil characteristics continuously change across seasons and years.

Our future development priorities include:

- Expanding the verified training dataset.
- Improving construction and agricultural classification.
- Integrating authoritative agricultural parcel data.
- Strengthening human-in-the-loop verification.
- Conducting independent model validation.
- Extending geographical coverage beyond the New Tashkent pilot area.
- Improving automated satellite imagery processing and monitoring.

Satellite imagery alone cannot determine the legal status of construction. Starkstellar is designed as a decision-support platform for further investigation, not an automated enforcement system.

---

## Live Demo

**[Launch Starkstellar](https://starkstellar.amirsultanov0.workers.dev/app/#overview)**

Explore the New Tashkent pilot, satellite imagery, detected changes, analytical findings and scientific reports directly from your browser.

**GitHub Repository:** [github.com/amirsultanov0-max/Starkstellar](https://github.com/amirsultanov0-max/Starkstellar)

---

**Starkstellar — Earth Observation & Intelligence**

*Turning satellite observations into actionable intelligence.*

Developed for the Uzspace Hackathon 2026.
