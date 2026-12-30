"""HTTP API + Arabic RTL operations console (stdlib http.server)."""
import json, math, os, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from .worker import process_one
from .domain import DIALECTS
from .models import ADAPTERS
from .strictjson import loads_json_strict, StrictJSONError

MAX_BODY_BYTES = 1_000_000


class RequestContractError(ValueError):
    """The request body violates the API contract; message names the field."""


def _validate_post(store, path, body):
    """Validate an API request body before anything is enqueued (0.8.0).

    On 0.7.0 the parsed body was enqueued unchecked: unknown adapters and
    missing datasets returned 202 with a failed job, a typo key returned
    200 {"error": "'budget'"}, and budget 10.9/"10"/true were truncated
    or coerced. Refusals name the field and write nothing.
    """
    if not isinstance(body, dict):
        raise RequestContractError(
            f"request body must be a JSON object, got {type(body).__name__}")
    allowed = ({"/api/evaluate": {"dataset", "adapter"},
                "/api/allocate": {"dataset", "budget", "method",
                                  "pilot_accuracy"}}[path])
    unknown = sorted(set(body) - allowed)
    if unknown:
        raise RequestContractError(
            f"unknown field(s) {unknown} for {path}; allowed: {sorted(allowed)}")
    dataset = body.get("dataset")
    if not isinstance(dataset, str) or not dataset.strip():
        raise RequestContractError(
            f"dataset must be a non-empty string, got {dataset!r}")
    if dataset not in {d["name"] for d in store.list_datasets()}:
        raise RequestContractError(f"dataset {dataset!r} not found")
    if path == "/api/evaluate":
        adapter = body.get("adapter", "longest")
        if adapter not in ADAPTERS:
            raise RequestContractError(
                f"adapter {adapter!r} is unknown; choose one of {sorted(ADAPTERS)}")
    else:
        budget = body.get("budget")
        if isinstance(budget, bool) or not isinstance(budget, int) or budget < 0:
            raise RequestContractError(
                f"budget must be a non-negative integer, got {budget!r}")
        method = body.get("method", "dhabt")
        if method not in ("dhabt", "uniform", "neyman"):
            raise RequestContractError(
                f"method {method!r} is unknown; choose dhabt, uniform or neyman")
        pilot = body.get("pilot_accuracy") or {}
        if not isinstance(pilot, dict):
            raise RequestContractError(
                f"pilot_accuracy must be an object mapping dialect to "
                f"accuracy, got {type(pilot).__name__}")
        for dialect, value in pilot.items():
            if dialect not in DIALECTS:
                raise RequestContractError(
                    f"pilot_accuracy key {dialect!r} is not a known dialect "
                    f"{sorted(DIALECTS)}")
            if isinstance(value, bool) or not isinstance(value, (int, float)) \
                    or not math.isfinite(value) or not 0 <= value <= 1:
                raise RequestContractError(
                    f"pilot_accuracy[{dialect!r}] must be a finite number "
                    f"in [0, 1], got {value!r}")

CONSOLE = """<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<title>LahjaFair — منصة تقييم عادلة للهجات</title>
<style>body{font-family:system-ui,sans-serif;margin:2rem;background:#faf7f2;color:#1c1917}
.card{background:#fff;border:1px solid #e7e0d4;border-radius:12px;padding:1rem 1.25rem;margin:1rem 0}
table{border-collapse:collapse}td,th{border:1px solid #e7e0d4;padding:.35rem .7rem}
.badge{background:#0f766e;color:#fff;border-radius:999px;padding:.1rem .6rem}</style></head>
<body><h1>LahjaFair <span class="badge">DHABT</span></h1>
<p>منصة تقييم نماذج الذكاء الاصطناعي بعدالة بين اللهجات العربية: القرار على أضعف لهجة، لا على المتوسط.</p>
<div class="card"><h2>مجموعات البيانات</h2><div id="ds">…</div></div>
<div class="card"><h2>آخر التشغيلات</h2><div id="runs">…</div></div>
<script>
async function load(){const ds=await(await fetch('/api/datasets')).json();
document.getElementById('ds').innerHTML='<table><tr><th>الاسم</th><th>البنود</th></tr>'+
ds.datasets.map(d=>`<tr><td>${d.name}</td><td>${d.n_items}</td></tr>`).join('')+'</table>';
const runs=await(await fetch('/api/runs')).json();
document.getElementById('runs').innerHTML=runs.runs.slice(0,5).map(r=>
`<p>${r.model}: دقة كلية ${(100*r.report.overall_accuracy).toFixed(1)}٪`+
(r.report.worst_dialect?` | أضعف لهجة ${r.report.worst_dialect}`+(r.report.msa_gap_points!=null?` | فجوة الفصحى ${r.report.msa_gap_points} نقطة`:''):'')+'</p>').join('')||'لا تشغيلات بعد';}
load();</script></body></html>"""

def make_handler(store, token=None):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def _send(self, code, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else (
                json.dumps(body, ensure_ascii=False, allow_nan=False).encode() if ctype == "application/json" else body.encode())
            self.send_response(code); self.send_header("Content-Type", ctype+"; charset=utf-8")
            self.send_header("Content-Length", str(len(data))); self.end_headers()
            self.wfile.write(data)
        def _auth_ok(self):
            return token is None or self.headers.get("Authorization") == f"Bearer {token}"
        def do_GET(self):
            if self.path == "/": return self._send(200, CONSOLE, "text/html")
            if self.path == "/health":
                return self._send(200, {"status":"ok","service":"lahjafair","time":time.time()})
            if self.path == "/metrics":
                runs = store.list_runs(1000)
                return self._send(200, f"# lahjafair runs\nlahjafair_runs_total {len(runs)}\n", "text/plain")
            if not self._auth_ok(): return self._send(401, {"error":"unauthorized"})
            if self.path == "/api/datasets": return self._send(200, {"datasets": store.list_datasets()})
            if self.path == "/api/runs": return self._send(200, {"runs": store.list_runs(20)})
            if self.path.startswith("/api/jobs/"):
                raw_id = self.path.rsplit("/",1)[1]
                if not raw_id.isdigit():
                    return self._send(400, {"error": f"job id must be a "
                                            f"non-negative integer, got {raw_id!r}"})
                job = store.job(int(raw_id))
                return self._send(200 if job else 404, job or {"error":"not found"})
            return self._send(404, {"error":"not found"})
        def do_POST(self):
            if not self._auth_ok(): return self._send(401, {"error":"unauthorized"})
            if self.path not in ("/api/evaluate", "/api/allocate"):
                return self._send(404, {"error":"not found"})
            raw_length = self.headers.get("Content-Length", "0")
            if not raw_length.isdigit() or int(raw_length) > MAX_BODY_BYTES:
                return self._send(400, {"error": f"Content-Length must be an "
                                        f"integer in [0, {MAX_BODY_BYTES}], "
                                        f"got {raw_length!r}"})
            try:
                body = loads_json_strict(
                    self.rfile.read(int(raw_length)) or b"{}",
                    source=f"request body for {self.path}")
                _validate_post(store, self.path, body)
            except (StrictJSONError, RequestContractError) as e:
                return self._send(400, {"error": str(e)})
            job_id = store.enqueue(
                "evaluate" if self.path == "/api/evaluate" else "allocate", body)
            process_one(store)
            job = store.job(job_id)
            if job and job["status"] == "failed":
                error = loads_json_strict(job["result"] or "{}",
                                          source="stored job result").get(
                                              "error", "job failed")
                return self._send(400, {"job_id": job_id, "error": error})
            if self.path == "/api/evaluate":
                return self._send(202, {"job_id": job_id, "job": job})
            result = loads_json_strict(job["result"], source="stored job result") \
                if job and job["result"] else {}
            return self._send(200, {"job_id": job_id, **result})
    return Handler

def serve(store, host="127.0.0.1", port=8765, token=None):
    token = token if token is not None else os.environ.get("LAHJAFAIR_TOKEN")
    server = ThreadingHTTPServer((host, port), make_handler(store, token))
    print(f"LahjaFair console at http://{host}:{port}/")
    server.serve_forever()
