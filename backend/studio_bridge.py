"""Mount the existing annotation engine on the dashboard's HTTP server.
All SQLite and annotation operations run in one dedicated worker thread.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit
import importlib.util
import html

PREFIX = '/research-studio/'
POOL = ThreadPoolExecutor(max_workers=1, thread_name_prefix='research-studio')
MODULE = None
STUDIO_FILES = (
    'uzspace_ch2_new_tashkent_pack/02_sentinel2/s2_20230817_10m_6band.tif',
    'uzspace_ch2_new_tashkent_pack/02_sentinel2/s2_20250816_10m_6band.tif',
    'research_evidence/experiments/v3/candidate_generation/candidate_ids.tif',
    'research_evidence/experiments/v3/spectral_intelligence/enriched_candidates.gpkg',
    'research_evidence/experiments/v3/research_studio_v1/manifest.json',
)

def load(handler):
    global MODULE
    if MODULE is None:
        if handler.hosted:
            for relative in STUDIO_FILES:
                if not handler.ensure_file(relative).is_file():
                    raise FileNotFoundError(f'Missing Studio asset: {relative}')
        path = Path(__file__).resolve().parents[1] / 'ml/v3/research_studio.py'
        spec = importlib.util.spec_from_file_location('starkstellar_studio', path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        mod.configure_cloud(handler.cloud)
        MODULE = mod
    return MODULE

class Adapter:
    def __init__(self, handler):
        self.handler = handler
        self.path = '/' + handler.path[len(PREFIX):]
    def __getattr__(self, name):
        return getattr(self.handler, name)
    def send(self, body, kind='application/json', code=200):
        if not isinstance(body, bytes): body = body.encode()
        # Explicit endpoint URLs for the embedded Studio.
        if kind.startswith('text/html'):
            page = body.decode('utf-8')
            page = page.replace(
                ".src='image'",
                ".src='/research-studio/image'"
            )
            page = page.replace(
                "fetch('item?",
                "fetch('/research-studio/item?"
            )
            page = page.replace(
                "fetch('label'",
                "fetch('/research-studio/label'"
            )
            body = page.encode('utf-8')
        h=self.handler
        h.send_response(code)
        h.send_header('Content-Type',kind)
        h.send_header('Content-Length',str(len(body)))
        h.send_header('Cache-Control','no-store')
        h.send_header('X-Content-Type-Options','nosniff')
        h.send_header('X-Frame-Options','SAMEORIGIN')
        h.end_headers()
        h.wfile.write(body)

def serve(handler, method):
    p=urlsplit(handler.path).path
    if p == PREFIX[:-1] and method == 'GET':
        handler.send_response(302); handler.send_header('Location',PREFIX); handler.end_headers(); return
    allowed = {PREFIX, PREFIX+'item', PREFIX+'image'} if method=='GET' else {PREFIX+'label'}
    proxy=Adapter(handler)
    if p not in allowed: return proxy.send('Not found','text/plain',404)
    def work():
        try: mod=load(handler)
        except Exception as exc:
            if p == PREFIX:
                return proxy.send('<!doctype html><meta charset="utf-8"><h2>Research Studio unavailable</h2><p>'+html.escape(str(exc))+'</p><p>Check the local data and restart the dashboard.</p>','text/html; charset=utf-8',503)
            return proxy.send('Research Studio unavailable: '+str(exc),'text/plain',503)
        if method=='GET': mod.Handler.do_GET(proxy)
        else: mod.Handler.do_POST(proxy)
    POOL.submit(work).result()
