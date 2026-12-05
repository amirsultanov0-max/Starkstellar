"""Check the submission output contract without any GIS Python dependencies."""
import csv
import sqlite3
from collections import Counter
from pathlib import Path
import argparse

parser = argparse.ArgumentParser()
parser.add_argument("directory", type=Path, nargs="?", default=Path("outputs"))
parser.add_argument("--pilot", action="store_true", help="Require 26 diagnostic rows")
args = parser.parse_args()
folder = args.directory

def read(name):
    with (folder / name).open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))

queue = read("review_queue.csv")
metrics = {r["metric"]: r["value"] for r in read("summary_metrics.csv")}
with sqlite3.connect(folder / "candidate_sites.gpkg") as conn:
    gpkg_rows = conn.execute("SELECT site_id, area_m2, status FROM candidate_sites").fetchall()
assert queue and len(queue) == len(gpkg_rows) == int(metrics["candidate_change_sites_count"])
queue_ids = {r["site_id"] for r in queue}
assert len(queue_ids) == len(queue) and queue_ids == {r[0] for r in gpkg_rows}
assert [int(r["priority_rank"]) for r in queue] == list(range(1, len(queue) + 1))
assert all(r["status"] == "requires_review" for r in queue)
assert all(status == "requires_review" for _, _, status in gpkg_rows)
assert all(r["priority_reason"].strip() for r in queue[:20])
assert abs(sum(float(r["area_m2"]) for r in queue) - float(metrics["candidate_change_total_area_m2"])) < 0.01
assert abs(float(metrics["candidate_change_total_area_m2"]) / 10000 -
           float(metrics["candidate_change_total_area_ha"])) < 0.001
if args.pilot:
    points = read("validation_results.csv")
    assert len(points) == len({r["point_id"] for r in points}) == 26
    counts = Counter(r["category"] for r in points)
    for name in ("supported_detections", "false_positives", "missed_changes",
                 "correctly_unchanged", "uncertain_cases"):
        assert counts[name] == int(metrics["diag_" + name])
    assert counts["uncertain_cases"] == 6
print(f"PASS: {len(queue)} site IDs, areas, ranks, statuses and output files agree"
      + ("; 26 exploratory diagnostic rows agree" if args.pilot else ""))
