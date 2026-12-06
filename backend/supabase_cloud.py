"""Server-side Starkstellar access to Supabase Postgres and a private bucket."""
import hashlib
import json
import mimetypes
import os
from pathlib import Path
import tempfile
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
BUCKET = "starkstellar-project"
FILES = "starkstellar_files"
RUNS = "starkstellar_runs"
REVIEWS = "starkstellar_review_annotations"
RESEARCH = "starkstellar_research_labels"


class CloudError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def load_cloud():
    settings = {}
    dotenv = ROOT / ".env"
    if dotenv.is_file():
        for line in dotenv.read_text().splitlines():
            name, _, value = line.partition("=")
            if name in ("SUPABASE_URL", "SUPABASE_SECRET_KEY"):
                settings[name] = value.strip()
    url = os.environ.get("SUPABASE_URL", settings.get("SUPABASE_URL", "")).rstrip("/")
    key = os.environ.get("SUPABASE_SECRET_KEY", settings.get("SUPABASE_SECRET_KEY", ""))
    if not key:
        return None
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or not parsed.hostname
            or not parsed.hostname.endswith(".supabase.co")
            or parsed.netloc != parsed.hostname or parsed.path
            or parsed.query or parsed.fragment):
        raise ValueError("SUPABASE_URL must be the HTTPS Supabase project endpoint")
    if not key.startswith("sb_secret_"):
        raise ValueError("SUPABASE_SECRET_KEY must be a server-side sb_secret_ key")
    return Supabase(url, key)


def fingerprint(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


class Supabase:
    def __init__(self, url, key):
        self.url = url
        self.key = key

    def request(self, endpoint, *, method="GET", data=None, headers=None):
        request = Request(
            self.url + endpoint, data=data, method=method,
            headers={"apikey": self.key, **(headers or {})},
        )
        try:
            return urlopen(request, timeout=120)
        except HTTPError as error:
            status = error.code
            error.close()
            raise CloudError(f"Supabase returned HTTP {status}", status) from None
        except (URLError, TimeoutError, OSError):
            raise CloudError("Could not reach Supabase") from None

    def rows(self, table, *, order, **filters):
        page_size = 500
        for offset in range(0, 2**63, page_size):
            query = urlencode({"order": order, "limit": page_size,
                               "offset": offset, **filters})
            with self.request(f"/rest/v1/{table}?{query}") as response:
                page = json.load(response)
            yield from page
            if len(page) < page_size:
                break

    def save(self, table, record, *, keep_existing=False):
        resolution = "ignore-duplicates" if keep_existing else "merge-duplicates"
        with self.request(
            f"/rest/v1/{table}", method="POST", data=json.dumps(record).encode(),
            headers={"Content-Type": "application/json",
                     "Prefer": f"resolution={resolution},return=minimal"},
        ):
            pass

    def check_private_bucket(self):
        with self.request(f"/storage/v1/bucket/{BUCKET}") as response:
            bucket = json.load(response)
        if bucket.get("public") is not False:
            raise CloudError("The project bucket must be private")

    def upload(self, path, *, existing=None):
        name = path.relative_to(ROOT).as_posix()
        size = path.stat().st_size
        digest = fingerprint(path)
        record = {"path": name, "sha256": digest, "size_bytes": size}
        if existing == record:
            return False
        object_path = self.object_path(name)
        with path.open("rb") as source, self.request(
            f"/storage/v1/object/{object_path}", method="POST", data=source,
            headers={"Content-Type": mimetypes.guess_type(name)[0] or "application/octet-stream",
                     "Content-Length": str(size), "x-upsert": "true"},
        ):
            pass
        self.save(FILES, record)
        return True

    def download(self, path, record):
        path.parent.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256()
        size = 0
        temporary = None
        try:
            with self.request(
                f"/storage/v1/object/authenticated/{self.object_path(record['path'])}"
            ) as response, tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
                temporary = Path(handle.name)
                while chunk := response.read(1024 * 1024):
                    handle.write(chunk)
                    digest.update(chunk)
                    size += len(chunk)
            if digest.hexdigest() != record["sha256"] or size != record["size_bytes"]:
                raise CloudError("Storage download did not match its recorded checksum and size")
            # Publish atomically without replacing a file created by another process.
            os.link(temporary, path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    @staticmethod
    def object_path(name):
        return f"{BUCKET}/{quote(name, safe='/')}"
