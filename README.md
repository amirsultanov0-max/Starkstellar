# CSatelite | Illegal Construction Monitoring

**Team & Roles**
* **Zayd Pulatov** — Team Leader, Data Collector
* **Amirbek Sultonov** — Main Developer
* **Mehridin Bohodirov** — AI Trainer

---

## Project Description

**Starkstellar** is a satellite imagery analysis platform built for the **Uzspace Hackathon** to detect and monitor potential unauthorized construction. It helps government agencies prioritize sites that require field inspection and enforcement.

---

## Solution

We built a two-stage change-detection pipeline:

1. **Mathematical Change Detection:** Computes multi-temporal differences across imagery acquired at different dates to flag surface changes.
2. **AI Classification & Triage:** Refines detected change zones using a trained model and sorts them into three categories:
   * **Construction changes**
   * **Agriculture changes**
   * **Unresolved changes**

*Limitation:* Our model struggled with agricultural classification because cropland patterns shift continuously across seasons and years.

---

## Methodology

### Mathematical Colour & Spectral Filtering
We developed a mathematical change-tracking method based on spectral/colour pattern ranges:
* **Blue:** Visible surfaces
* **Green:** Vegetation and surface reflectance
* **Red:** Soil and vegetation absorption
* **Brown to Black:** Potential construction surfaces

Applying these functions filtered out noisy background shifts—such as routine field and soil variations—and produced cleaner change maps than earlier iterations.

### Machine Learning Refinement
We combined spectral analysis with supervised classification across external datasets to improve overall map accuracy, reaching:
* **Construction classification:** **86.67%** accuracy
* **Agricultural classification:** **85.71%** accuracy

---

## Data & Resources

* **Uzspace Hackathon Dataset:** [hackathon.uzspace.uz](https://hackathon.uzspace.uz/) — New Tashkent Sentinel-2 L2A imagery (August 17, 2023 – August 16, 2025)
* **Copernicus Data Space:** [Sentinel-2 Collections](https://dataspace.copernicus.eu/data-collections/copernicus-sentinel-missions/sentinel-2) — Supplementary imagery source
* **OSCD Dataset:** [Onera Satellite Change Detection](https://rcdaudt.github.io/oscd/) — Change detection benchmark data
* **NGIS Uzbekistan:** [open.ngis.uz](https://open.ngis.uz/) — Map dataset used to identify agricultural parcels in New Tashkent
* **PyTorch:** [pytorch.org](https://pytorch.org/) — Deep learning framework and data/model workflows
* **Scikit-learn:** [scikit-learn.org](https://scikit-learn.org/) — Python machine learning models for change classification
* **Formats:** GeoTIFF for satellite imagery; CSV and JSON for analytical outputs ([GeoPackage reference](https://www.geopackage.org/))

---

## Tech Stack & Setup

* **Frontend:** HTML5, CSS3, JavaScript, Canvas API
* **Backend:** Python, REST API
* **Machine Learning:** PyTorch, Scikit-learn, NumPy, Pandas, SciPy
* **Geospatial Processing:** QGIS, GDAL, Rasterio, GeoPandas, Shapely

### Local Installation

```bash
git clone https://github.com/amirsultanov0-max/Starkstellar.git
cd Starkstellar
```

### Cloud Architecture & Access
Users can access the web application directly in a browser without local installation:
* **Frontend hosting:** Cloudflare
* **Database & authentication:** Supabase (planned authenticated workspaces)
* **Compute backend:** Dedicated Python server for geospatial processing and ML inference

---

## Live Demo

Open the deployed app directly in your browser:
[https://starkstellar.amirsultanov0.workers.dev/app/#overview](https://starkstellar.amirsultanov0.workers.dev/app/#overview)
