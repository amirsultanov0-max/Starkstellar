from pathlib import Path
from urllib.parse import urlencode
import argparse
import json
import re
import geopandas as gpd

ROOT = Path(__file__).resolve().parents[1]


def get_evidence(run="pilot", site_id=None):

    if run != "pilot" and not re.fullmatch(
        r"[a-f0-9]{12}", run
    ):
        raise ValueError("Invalid run ID")

    if site_id and not re.fullmatch(
        r"CHG-\d{5}", site_id
    ):
        raise ValueError("Invalid site ID")

    folder = (
        ROOT / "outputs"
        if run == "pilot"
        else ROOT / "runs" / run / "outputs"
    )

    source = folder / "candidate_sites.gpkg"

    if not source.is_file():
        raise FileNotFoundError(
            "Candidate results not available"
        )

    sites = gpd.read_file(
        source,
        layer="candidate_sites"
    )

    if sites.crs is None:
        raise ValueError(
            "Candidate coordinate system missing"
        )

    if site_id:
        sites = sites[sites["site_id"] == site_id]

        if sites.empty:
            raise LookupError("Candidate not found")

    # Select a point inside each candidate polygon.
    points = gpd.GeoSeries(
        sites.geometry.representative_point(),
        crs=sites.crs
    ).to_crs("EPSG:4326")

    results = []

    for (_, row), point in zip(
        sites.iterrows(), points
    ):
        if point.is_empty:
            continue

        lat = round(float(point.y), 6)
        lon = round(float(point.x), 6)

        query = urlencode({
            "api": 1,
            "query": f"{lat},{lon}"
        })

        results.append({
            "site_id": str(row["site_id"]),
            "latitude": lat,
            "longitude": lon,
            "area_m2": float(row["area_m2"]),
            "google_maps_url":
                "https://www.google.com/maps/search/?"
                + query,
            "detection_status": "requires_review",
            "legal_status": "unverified",
            "evidence_source": "satellite_change_detection"
        })

    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", default="pilot")
    parser.add_argument("--site")
    args = parser.parse_args()

    results = get_evidence(args.run, args.site)

    print(json.dumps({
        "total_sites": len(results),
        "examples": results[:3]
    }, indent=2))
