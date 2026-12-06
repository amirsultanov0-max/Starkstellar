"""Serve the offline reviewer UI and generated outputs from the project root."""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import argparse
import json
import os
import secrets
import subprocess
import sys
import threading
import time
import re
from datetime import datetime, timezone
from email.parser import BytesParser
from email.policy import default
from urllib.parse import parse_qs, unquote, urlsplit
from supabase_cloud import CloudError, FILES, REVIEWS, RUNS as CLOUD_RUNS, load_cloud

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "runs"
RUN_STATUS = {}
RUN_LOCK = threading.Lock()
UPLOAD_LOCK = threading.Lock()
LAST_UPLOAD = 0
UPLOAD_COOLDOWN = 60
ANNOTATIONS = ROOT / "annotations"
ANNOTATION_LOCK = threading.Lock()
MAX_UPLOAD = 350 * 1024 * 1024
CLOUD = None
CONTAINER_ORIGIN = None
RUN_ID = r"[a-f0-9]{12}"
CLASSIFIED_EXPORT = (
    "research_evidence/experiments/v3/classification/"
    "v35_20261206_000835_645592/inference/classified_candidates.gpkg"
)


def ensure_file(relative):
    path = ROOT / relative
    if CLOUD and not path.is_file():
        record = next(CLOUD.rows(FILES, order="path", path=f"eq.{relative}"), None)
        if record:
            try:
                CLOUD.download(path, record)
            except FileExistsError:
                pass
    return path


def save_run(run_id, fields, status):
    CLOUD.save(CLOUD_RUNS, {
        "id": run_id, "period_1": fields["period_1"], "period_2": fields["period_2"],
        "updated_at": datetime.now(timezone.utc).isoformat(), **status,
    })

def process_run(run_id, fields):
    base = RUNS / run_id
    interpreter = (
        str(ROOT / "backend/qgis_python.sh") if sys.platform == "darwin" else sys.executable
    )
    command = [interpreter, str(ROOT / "backend/detect.py"),
               "--before", str(base / "input/before.tif"), "--after", str(base / "input/after.tif"),
               "--aoi", str(base / "input" / fields["boundary_file"]), "--period-1", fields["period_1"],
               "--period-2", fields["period_2"], "--out", str(base / "outputs")]
    for name, option in (("scl_before", "--scl-before"), ("scl_after", "--scl-after")):
        if fields.get(name):
            command.extend((option, str(base / "input" / (name + ".tif"))))
    try:
        if CLOUD:
            save_run(run_id, fields, {"state": "processing", "message": "Uploading input imagery"})
            for path in sorted((base / "input").iterdir()):
                CLOUD.upload(path)
        worker_env = {key: value for key, value in os.environ.items()
                      if key != "SUPABASE_SECRET_KEY"}
        completed = subprocess.run(command, cwd=ROOT, text=True, capture_output=True,
                                   timeout=900, env=worker_env)
        if completed.returncode:
            status={"state":"error", "message":(completed.stderr or completed.stdout)[-1200:]}
        else:
            if CLOUD:
                for path in sorted((base / "outputs").rglob("*")):
                    if path.is_file():
                        CLOUD.upload(path)
            status={"state":"ready", "message":completed.stdout[-500:]}
    except Exception as exc:
        status={"state":"error", "message":str(exc)}
    if CLOUD:
        try:
            save_run(run_id, fields, status)
        except CloudError as exc:
            status = {"state": "error", "message": str(exc)}
    with RUN_LOCK:
        RUN_STATUS[run_id]=status

class Handler(SimpleHTTPRequestHandler):
    @property
    def cloud(self):
        return CLOUD

    @property
    def hosted(self):
        return CONTAINER_ORIGIN is not None

    ensure_file = staticmethod(ensure_file)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def parse_request(self):
        if not super().parse_request():
            return False
        if CLOUD:
            port = self.server.server_address[1]
            host = self.headers.get("Host", "").lower()
            allowed = ("container", f"container:{port}") if self.hosted else (
                f"localhost:{port}", f"127.0.0.1:{port}"
            )
            if host not in allowed:
                self.send_error(403)
                return False
        return True

    def send_head(self):
        relative = unquote(urlsplit(self.path).path).lstrip("/")
        path = ROOT / relative
        allowed = (
            relative.startswith("app/") or relative.startswith("outputs/")
            or re.fullmatch(rf"runs/{RUN_ID}/outputs/.+", relative)
            or relative == CLASSIFIED_EXPORT
        )
        if (not allowed or any(part.startswith(".") for part in relative.split("/"))
                or not path.resolve().is_relative_to(ROOT)
                or path.resolve() != path.absolute() or path.is_dir()):
            self.send_error(404)
            return None
        try:
            ensure_file(relative)
        except (CloudError, OSError):
            self.send_error(503, "Could not load project file")
            return None
        self._remaining = None

        if path.is_file() and path.suffix.lower() == ".mp4":
            size = path.stat().st_size
            requested = self.headers.get("Range")

            if requested:
                match = re.fullmatch(r"bytes=(\d*)-(\d*)", requested)
                if not match or not any(match.groups()):
                    self.send_error(416)
                    return None

                first, last = match.groups()

                if first:
                    start = int(first)
                    end = min(int(last), size - 1) if last else size - 1
                else:
                    start = max(0, size - int(last))
                    end = size - 1

                if start >= size or start > end:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return None

                f = path.open("rb")
                f.seek(start)
                self._remaining = end - start + 1

                self.send_response(206)
                self.send_header("Content-Type", "video/mp4")
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                self.send_header("Content-Length", str(self._remaining))
                self.end_headers()
                return f

        return super().send_head()

    def copyfile(self, source, outputfile):
        remaining = getattr(self, "_remaining", None)
        if remaining is None:
            return super().copyfile(source, outputfile)

        while remaining > 0:
            chunk = source.read(min(65536, remaining))
            if not chunk:
                break
            outputfile.write(chunk)
            remaining -= len(chunk)


    def do_GET(self):
        try:
            self.get_request()
        except CloudError as exc:
            self.json_response(503, {"error": str(exc)})

    def get_request(self):
        if self.path.split("?",1)[0] == "/research-studio" or self.path.startswith("/research-studio/"):
            from studio_bridge import serve
            return serve(self, "GET")
        parsed=urlsplit(self.path)
        if self.hosted and parsed.path == "/health":
            return self.json_response(200, {"status": "ready"})
        if parsed.path == "/app/":
            self.path = "/app/index.html"
        if parsed.path == "/api/evidence":
            from evidence import get_evidence

            params = parse_qs(parsed.query)
            run = params.get("run", ["pilot"])[0]
            site = params.get("site", [None])[0]

            try:
                if run == "pilot" or re.fullmatch(RUN_ID, run):
                    folder = "outputs" if run == "pilot" else f"runs/{run}/outputs"
                    ensure_file(f"{folder}/candidate_sites.gpkg")
                results = get_evidence(run, site)
                return self.json_response(200, {
                    "count": len(results),
                    "sites": results
                })
            except (FileNotFoundError, LookupError) as exc:
                return self.json_response(404, {
                    "error": str(exc)
                })
            except ValueError as exc:
                return self.json_response(400, {
                    "error": str(exc)
                })
            except CloudError:
                raise
            except Exception as exc:
                return self.json_response(500, {
                    "error": str(exc)
                })

        if parsed.path == "/api/runs":
            if CLOUD:
                runs = list(CLOUD.rows(CLOUD_RUNS, order="id.desc", state="eq.ready",
                                       select="id,period_1,period_2"))
                return self.json_response(200, {"runs": runs})
            result=[]
            for folder in sorted(RUNS.glob("*"),reverse=True) if RUNS.exists() else []:
                config=folder/"outputs/run_config.json"
                if not re.fullmatch(r"[a-f0-9]{12}",folder.name) or not config.exists():
                    continue
                try:
                    data=json.loads(config.read_text())
                    result.append({"id":folder.name,"period_1":data["period_1"],"period_2":data["period_2"]})
                except (OSError,KeyError,ValueError):
                    continue
            return self.json_response(200,{"runs":result})
        if parsed.path == "/api/annotations":
            params=parse_qs(parsed.query)
            run=params.get("run",[""])[0]
            if run!="pilot" and not re.fullmatch(r"[a-f0-9]{12}",run):
                return self.json_response(400,{"error":"Invalid run"})
            path=ANNOTATIONS/(run+".json")
            site=params.get("site",[""])[0]
            if CLOUD:
                if site and not re.fullmatch(r"CHG-[0-9]{5}", site):
                    return self.json_response(400, {"error": "Invalid site"})
                filters = {"site_id": f"eq.{site}"} if site else {}
                data = {
                    row.pop("site_id"): row
                    for row in CLOUD.rows(REVIEWS, order="site_id", run_id=f"eq.{run}",
                                          select="site_id,label,note,saved_at", **filters)
                }
            else:
                with ANNOTATION_LOCK:
                    data=json.loads(path.read_text()) if path.exists() else {}
            if site:
                return self.json_response(200,data.get(site,{}))
            return self.json_response(200,data)
        if parsed.path == "/api/status":
            run_id=parse_qs(parsed.query).get("id",[""])[0]
            with RUN_LOCK:
                status=RUN_STATUS.get(run_id)
            if CLOUD and not status and re.fullmatch(RUN_ID, run_id):
                status = next(CLOUD.rows(CLOUD_RUNS, order="id", id=f"eq.{run_id}",
                                         select="state,message"), None)
            return self.json_response(200 if status else 404, status or {"error":"Unknown run"})
        if self.path == "/":
            self.send_response(302)
            self.send_header("Location", "/app/index.html")
            self.end_headers()
            return
        super().do_GET()

    def json_response(self, code, obj):
        body=json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if CLOUD:
            port = self.server.server_address[1]
            origin = self.headers.get("Origin")
            if self.hosted:
                valid_origin = origin == CONTAINER_ORIGIN
            else:
                valid_origin = not origin or origin in (f"http://localhost:{port}", f"http://127.0.0.1:{port}")
            if not valid_origin:
                return self.json_response(403, {"error": "Submit changes from the Starkstellar dashboard"})
        if self.path.split("?",1)[0] == "/research-studio" or self.path.startswith("/research-studio/"):
            from studio_bridge import serve
            return serve(self, "POST")
        if self.path == "/api/annotations":
            try:
                length=int(self.headers.get("Content-Length","0"))
                if not 0<length<=8192:return self.json_response(413,{"error":"Note is too large"})
                item=json.loads(self.rfile.read(length))
                run=item.get("run","");site=item.get("site_id","")
                label=item.get("label","");note=item.get("note","")
                if run!="pilot" and not re.fullmatch(r"[a-f0-9]{12}",run):
                    return self.json_response(400,{"error":"Invalid run"})
                if not re.fullmatch(r"CHG-\d{5}",site) or label not in ("possible_construction","agricultural_change","uncertain"):
                    return self.json_response(400,{"error":"Invalid site or visual label"})
                if not isinstance(note,str) or len(note)>2000:
                    return self.json_response(400,{"error":"Note must be at most 2000 characters"})
                folder = "outputs" if run == "pilot" else f"runs/{run}/outputs"
                queue = ensure_file(f"{folder}/review_queue.json")
                if not queue.exists() or site not in {s["site_id"] for s in json.loads(queue.read_text())}:
                    return self.json_response(404,{"error":"Site does not exist in this run"})
                saved={"label":label,"note":note.strip(),"saved_at":datetime.now(timezone.utc).isoformat()}
                if CLOUD:
                    CLOUD.save(REVIEWS, {"run_id": run, "site_id": site, **saved})
                    return self.json_response(200, {"site_id": site, **saved})
                ANNOTATIONS.mkdir(exist_ok=True)
                path=ANNOTATIONS/(run+".json")
                with ANNOTATION_LOCK:
                    data=json.loads(path.read_text()) if path.exists() else {}
                    data[site]=saved
                    temporary=path.with_suffix(".tmp")
                    temporary.write_text(json.dumps(data,indent=2)+"\n")
                    temporary.replace(path)
                return self.json_response(200,{"site_id":site,**saved})
            except CloudError as exc:
                return self.json_response(503, {"error": str(exc)})
            except (ValueError,OSError,KeyError,TypeError) as exc:
                return self.json_response(400,{"error":str(exc)})
        if self.path != "/api/import":
            return self.json_response(404,{"error":"Unknown endpoint"})

        global LAST_UPLOAD

        if not UPLOAD_LOCK.acquire(blocking=False):
            return self.json_response(429, {"error": "Another upload is in progress."})

        try:
            with RUN_LOCK:
                if any(v.get("state") == "processing" for v in RUN_STATUS.values()):
                    return self.json_response(429, {"error": "An analysis is already running."})

            if time.monotonic() - LAST_UPLOAD < UPLOAD_COOLDOWN:
                return self.json_response(429, {"error": "Please retry in one minute."})

            LAST_UPLOAD = time.monotonic()
            return self.handle_import()
        finally:
            UPLOAD_LOCK.release()

    def handle_import(self):
        try:
            length=int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_UPLOAD:
                return self.json_response(413,{"error":"Upload must be under 350 MB"})
            ctype=self.headers.get("Content-Type", "")
            if not ctype.startswith("multipart/form-data;"):
                return self.json_response(400,{"error":"Expected multipart form"})
            message=BytesParser(policy=default).parsebytes(
                b"Content-Type: " + ctype.encode() + b"\r\nMIME-Version: 1.0\r\n\r\n" + self.rfile.read(length))
            if not message.is_multipart():
                return self.json_response(400,{"error":"Invalid multipart body"})
            fields={};files={}; filenames={}
            for part in message.iter_parts():
                name=part.get_param("name",header="content-disposition")
                if name in ("before","after","boundary","scl_before","scl_after"):
                    filename=part.get_filename() or ""
                    allowed=(".gpkg", ".geojson") if name=="boundary" else (".tif", ".tiff")
                    if not filename.lower().endswith(allowed):
                        return self.json_response(400,{"error":f"{name} needs a {allowed} file"})
                    files[name]=part.get_payload(decode=True)
                    filenames[name]=filename.lower()
                elif name in ("period_1","period_2"):
                    fields[name]=part.get_content().strip()
            if not all(name in files for name in ("before","after","boundary")) or not all(name in fields for name in ("period_1","period_2")):
                return self.json_response(400,{"error":"Two images, boundary and both dates are required"})
            import datetime
            for name in ("period_1","period_2"):
                datetime.date.fromisoformat(fields[name])
            if fields["period_1"] >= fields["period_2"]:
                return self.json_response(400,{"error":"The before date must precede the after date"})
            run_id=secrets.token_hex(6)
            folder=RUNS / run_id / "input"
            folder.mkdir(parents=True)
            fields["boundary_file"]="boundary.geojson" if filenames["boundary"].endswith(".geojson") else "boundary.gpkg"
            for name,data in files.items():
                local_name=fields["boundary_file"] if name=="boundary" else name+".tif"
                (folder / local_name).write_bytes(data)
            with RUN_LOCK:
                RUN_STATUS[run_id]={"state":"processing", "message":"Checking and processing imagery"}
            threading.Thread(target=process_run,args=(run_id,{**fields,**{name:True for name in files}}),daemon=True).start()
            return self.json_response(202,{"run_id":run_id,"state":"processing"})
        except Exception as exc:
            return self.json_response(400,{"error":str(exc)})

if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--port",type=int,default=8765)
    parser.add_argument("--container", action="store_true")
    args=parser.parse_args()
    CLOUD = load_cloud()
    host = "127.0.0.1"
    if args.container:
        CONTAINER_ORIGIN = os.environ.get("STARKSTELLAR_ORIGIN", "")
        parsed = urlsplit(CONTAINER_ORIGIN)
        if not CLOUD or parsed.scheme != "https" or not parsed.hostname or CONTAINER_ORIGIN != f"https://{parsed.hostname}":
            raise SystemExit("Container mode requires Supabase and an HTTPS STARKSTELLAR_ORIGIN.")
        CLOUD.check_private_bucket()
        host = "0.0.0.0"
    print(f"Review app: http://localhost:{args.port}",flush=True)
    ThreadingHTTPServer((host,args.port),Handler).serve_forever()
