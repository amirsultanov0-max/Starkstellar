"""Inventory, migrate and restore Starkstellar files and existing records."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from getpass import getpass
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
from time import sleep

from supabase_cloud import CloudError, FILES, RESEARCH, REVIEWS, ROOT, RUNS, fingerprint, load_cloud

PILOT = "uzspace_ch2_new_tashkent_pack"
STUDIO = "research_evidence/experiments/v3/research_studio_v1"
DEMO_ROOTS = (
    "outputs", "app/intelligence-data", "app/reports-enhancement", "runs", PILOT,
    "new_tashkent_review.qgz", "research_evidence", "ml/annotations",
    "ml/checkpoints", "app/assets",
)
FULL_ROOTS = DEMO_ROOTS + ("ml/data", "ml/experiments", "docs")
RUN_ID = r"[a-f0-9]{12}"
TEMP_SUFFIXES = (".bak", ".pyc", ".tmp", "-wal", "-shm", "-journal")


def project_files(scope):
    roots = FULL_ROOTS if scope == "all" else DEMO_ROOTS
    for entry in roots:
        base = ROOT / entry
        paths = sorted(base.rglob("*")) if base.is_dir() else [base]
        for path in paths:
            if not path.is_file() or path.resolve() != path.absolute():
                continue
            name = path.relative_to(ROOT).as_posix()
            if any(part.startswith(".") or part == "__pycache__" for part in Path(name).parts):
                continue
            if name.endswith(TEMP_SUFFIXES):
                continue
            if scope == "demo" and path.stat().st_size > 50_000_000:
                continue
            yield path


def load_existing_records(cloud):
    annotations = ROOT / "annotations"
    for path in sorted(annotations.glob("*.json")):
        run_id = path.stem
        if run_id != "pilot" and not re.fullmatch(RUN_ID, run_id):
            continue
        for site, item in json.loads(path.read_text()).items():
            cloud.save(REVIEWS, {"run_id": run_id, "site_id": site, **item}, keep_existing=True)

    studio = ROOT / STUDIO
    if (studio / "manifest.json").is_file() and (studio / "annotations.sqlite3").is_file():
        dataset = json.loads((studio / "manifest.json").read_text())["source_sha256"]
        with sqlite3.connect((studio / "annotations.sqlite3").as_uri() + "?mode=ro", uri=True) as db:
            for site, label, note, updated in db.execute(
                "SELECT site_id, label, note, updated_utc FROM annotations"
            ):
                cloud.save(RESEARCH, {"dataset": dataset, "site_id": site, "label": label,
                                      "note": note, "updated_utc": updated}, keep_existing=True)

    for path in sorted((ROOT / "runs").glob("*/outputs/run_config.json")):
        run_id = path.parents[1].name
        if not re.fullmatch(RUN_ID, run_id) or not path.with_name("review_queue.json").is_file():
            continue
        config = json.loads(path.read_text())
        cloud.save(RUNS, {"id": run_id, "state": "ready", "period_1": config["period_1"],
                          "period_2": config["period_2"],
                          "updated_at": datetime.now(timezone.utc).isoformat()}, keep_existing=True)


def inventory(paths):
    sizes = [(path, path.stat().st_size) for path in paths]
    total = sum(size for _, size in sizes)
    print(f"{len(sizes):,} files, {total / 1_000_000:,.1f} MB")
    for path, size in sizes:
        if size > 50_000_000:
            print(f"  {size / 1_000_000:,.1f} MB  {path.relative_to(ROOT)}")
    return sizes, total


def push(cloud, args):
    sizes, total = inventory(project_files(args.scope))
    if total > args.total_mb * 1_000_000 or any(
        size > args.file_mb * 1_000_000 for _, size in sizes
    ):
        raise CloudError("This scope exceeds the supplied Storage limits. Check its inventory and your plan.")
    existing = {row["path"]: row for row in cloud.rows(FILES, order="path")}
    cloud.check_private_bucket()
    def upload(path):
        name = path.relative_to(ROOT).as_posix()
        for attempt in range(3):
            try:
                changed = cloud.upload(path, existing=existing.get(name))
                if changed:
                    print(f"Uploaded {name}", flush=True)
                return changed
            except CloudError as error:
                if attempt == 2 or error.status not in (None, 429, 500, 502, 503, 504):
                    print(f"Upload failed for {name}: {error}", file=sys.stderr, flush=True)
                    return None
                sleep(2 ** attempt)

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        results = list(pool.map(upload, (path for path, _ in sizes)))
    if None in results:
        raise CloudError(f"{results.count(None)} uploads failed. Rerun push to retry those files.")
    uploaded = sum(results)
    load_existing_records(cloud)
    print(f"Synced {uploaded:,} new or changed objects and imported existing annotation and run records.")


def restore(cloud):
    restored = 0
    conflicts = []
    for row in cloud.rows(FILES, order="path"):
        name = row["path"]
        path = ROOT / name
        if (not name or any(part.startswith(".") for part in name.split("/"))
                or path.resolve() != path.absolute() or not path.is_relative_to(ROOT)
                or not any(path == ROOT / root or path.is_relative_to(ROOT / root)
                           for root in FULL_ROOTS)):
            raise CloudError("Storage contains an invalid project path")
        if path.exists():
            if not path.is_file() or fingerprint(path) != row["sha256"]:
                conflicts.append(name)
            continue
        try:
            cloud.download(path, row)
            restored += 1
        except FileExistsError:
            conflicts.append(name)
    print(f"Restored {restored:,} files.")
    if conflicts:
        for name in conflicts:
            print(f"Local file differs: {name}")
        raise CloudError(f"{len(conflicts)} existing local paths require review")


def check(cloud):
    for table, order in ((FILES, "path"), (RUNS, "id"), (REVIEWS, "site_id"),
                         (RESEARCH, "site_id")):
        next(cloud.rows(table, order=order), None)
    cloud.check_private_bucket()
    print("Verified server access to Starkstellar Postgres tables and private Storage.")


def connect():
    existing = load_cloud()
    if existing:
        check(existing)
        return
    dotenv = ROOT / ".env"
    if dotenv.exists():
        raise CloudError("Add SUPABASE_SECRET_KEY to the existing .env, then rerun connect")
    project_url = "https://qtbfbziolljsgkvptmds.supabase.co"
    if not sys.stdin.isatty():
        raise CloudError("Run connect in your Mac terminal for the masked key prompt")
    key = getpass("Paste the Starkstellar sb_secret_ key (hidden): ").strip()
    if not re.fullmatch(r"sb_secret_[A-Za-z0-9_-]+", key):
        raise CloudError("Copy the sb_secret_ key from Starkstellar Settings → API Keys")
    from supabase_cloud import Supabase
    check(Supabase(project_url, key))
    fd = os.open(dotenv, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as handle:
        handle.write(f"SUPABASE_URL={project_url}\nSUPABASE_SECRET_KEY={key}\n")
    print("Saved the connection locally.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["inventory", "connect", "check", "push", "restore"])
    parser.add_argument("--scope", choices=["demo", "all"], default="demo")
    parser.add_argument("--total-mb", type=int, default=1000, help="Available Storage quota in MB")
    parser.add_argument("--file-mb", type=int, default=50, help="Configured maximum object size in MB")
    parser.add_argument("--jobs", type=int, choices=range(1, 17), default=8,
                        help="Number of concurrent uploads")
    args = parser.parse_args()
    if args.action == "inventory":
        inventory(project_files(args.scope))
        return

    try:
        if args.action == "connect":
            connect()
            return
        cloud = load_cloud()
        if cloud is None:
            raise CloudError("Set SUPABASE_URL and the server-side SUPABASE_SECRET_KEY")
        if args.action == "check":
            check(cloud)
        elif args.action == "push":
            push(cloud, args)
        else:
            restore(cloud)
    except (CloudError, ValueError, OSError, sqlite3.Error) as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
