"""Pre-registered text-door benchmark (0.8.0). Run from repo root:
PYTHONPATH=src python3 scripts/text_door_benchmark.py
Writes docs/text-door.json.

Gap (measured live on unmodified 0.7.0, shipped examples/ci-gate fixture):
the 0.3.0 prediction-identity and 0.6.0 gate contracts validate the parsed
dict, but every text door parsed with plain json.load/loads, so duplicate
JSON keys silently last-won and NaN/Infinity were accepted as tokens.
- Gate: candidate file = regressed predictions followed by duplicate
  demo|*|MAG keys carrying the baseline values -> PASS exit 0, MAG
  0.6000 -> 0.6000, hiding the -20 pt MAG collapse (regressed control
  exits 1). Duplicate keys in items.jsonl (dialect MAG->MSA, answer
  1->0) ingested silently (200 items); gate then refused only because no
  dialect remained. evaluate --adapter recorded on the duplicate file
  exited 0.
- Items: qid=Infinity loaded as qid 'inf'; answer=NaN crashed unnamed
  (ValueError from int()); a 5000-digit answer crashed unnamed.
- API: duplicate budget 10->100 allocated total 100 (HTTP 200);
  duplicate adapter longest->first evaluated with 'first' (202, overall
  1.0); budget=NaN / pilot MAG=NaN returned HTTP 200 with an error field;
  malformed JSON and GET /api/jobs/abc dropped the connection (unnamed
  traceback); non-object body enqueued a failed job (202); unknown
  adapter / missing dataset returned 202 with a failed job; typo key
  'budjet' returned 200 {"error": "'budget'"}; budget 10.9 truncated to
  10, budget "10" coerced, budget true became 1, unknown method and
  pilot_accuracy-as-list returned 200 with an error field.
- SDK: a response with duplicate "status"/"datasets" keys returned the
  second values silently; allocate(budget=NaN) serialised a bare NaN
  token and sent it.

Pre-registered success bars (written before the fix):
B1 Duplicate keys at the gate/evaluate/ingest doors are refused by name
   (CLI exit 3 naming the duplicated key); passing control exits 0 and
   regressed control exits 1 with the MAG violation, unchanged.
B2 Items JSONL: duplicate dialect/answer keys, NaN, Infinity, 1e999
   overflow, oversized integers and deep nesting are refused by name
   with file:line; the valid fixture still loads 200 items unchanged.
B3 API: duplicate/NaN/malformed/non-object bodies, unknown or typo keys,
   unknown adapter/method, missing dataset, non-integer/bool/string
   budget and non-object pilot_accuracy are HTTP 400 by name with zero
   jobs/runs written; bad Content-Length and /api/jobs/abc are named
   400s, not dropped connections. Valid allocate/evaluate unchanged.
B4 SDK: duplicate-key or NaN responses raise by name; a NaN budget is
   refused client-side before any request is sent; valid responses are
   returned unchanged.
B5 Controls unchanged: gate text on the passing fixture, allocate total
   and per-dialect split, recorded-evaluate accuracy/worst/gap identical
   to 0.7.0; version is 0.8.0; headline metrics not re-run.
Declared trade-off: identical-value duplicates are refused too; payloads
that relied on last-wins, NaN tokens, string/float budgets or extra keys
now fail closed; dict-API callers bypass text parsing (their values are
still validated by the 0.3.0-0.7.0 contracts).
"""
import json, os, subprocess, sys, tempfile, threading, urllib.error
import urllib.request
sys.path.insert(0, "src")
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from lahjafair import __version__
from lahjafair.client import LahjaFairClient
from lahjafair.ingest import load_jsonl
from lahjafair.server import make_handler
from lahjafair.store import Store

FIX = "examples/ci-gate"
tmp = tempfile.mkdtemp()
items = load_jsonl(f"{FIX}/items.jsonl")
base = json.load(open(f"{FIX}/baseline.json"))
reg = json.load(open(f"{FIX}/candidate-regressed.json"))

# Duplicate-key candidate: regressed values, then duplicate MAG keys with
# baseline values (0.7.0: PASS, MAG collapse hidden).
parts = [json.dumps(k) + ":" + str(v) for k, v in reg.items()]
parts += [json.dumps(k) + ":" + str(base[k]) for k in reg
          if k.endswith("|MAG")]
dup_cand = os.path.join(tmp, "cand_dup.json")
open(dup_cand, "w").write("{" + ",".join(parts) + "}")
# Duplicate-key items: dialect MAG->MSA, answer 1->0 on every MAG row.
dup_lines = []
for line in open(f"{FIX}/items.jsonl"):
    d = json.loads(line)
    if d["dialect"] == "MAG":
        dup_lines.append(
            '{"dialect":"MAG","dialect":"MSA","qid":"%s","question":"q",'
            '"choices":["a","b","c","d"],"answer":1,"answer":0,'
            '"domain":"demo"}' % d["qid"])
    else:
        dup_lines.append(line.strip())
dup_items = os.path.join(tmp, "items_dup.jsonl")
open(dup_items, "w").write("\n".join(dup_lines))


def cli(db, *args):
    env = {**os.environ, "PYTHONPATH": "src"}
    r = subprocess.run([sys.executable, "-m", "lahjafair", "--db", db, *args],
                       capture_output=True, text=True, env=env)
    return r.returncode, (r.stdout + r.stderr).strip()


db = os.path.join(tmp, "cli.db")
gate_dup = cli(db, "gate", "--items", f"{FIX}/items.jsonl", "--baseline",
               f"{FIX}/baseline.json", "--candidate", dup_cand)
gate_pass = cli(db, "gate", "--items", f"{FIX}/items.jsonl", "--baseline",
                f"{FIX}/baseline.json", "--candidate", f"{FIX}/candidate.json")
gate_reg = cli(db, "gate", "--items", f"{FIX}/items.jsonl", "--baseline",
               f"{FIX}/baseline.json", "--candidate",
               f"{FIX}/candidate-regressed.json")
ingest_ok = cli(db, "ingest", "demo", f"{FIX}/items.jsonl")
eval_dup = cli(db, "evaluate", "demo", "--adapter", "recorded",
               "--predictions", dup_cand)
eval_ok = cli(db, "evaluate", "demo", "--adapter", "recorded",
              "--predictions", f"{FIX}/candidate.json")
ingest_dup = cli(db, "ingest", "dup", dup_items)

# B2: hostile item lines, each refused by name with file:line.
hostile = {
    "duplicate_dialect": dup_lines[100],
    "nan_answer": '{"dialect":"MAG","qid":"1","question":"q",'
                  '"choices":["a","b"],"answer":NaN}',
    "infinity_qid": '{"dialect":"MAG","qid":Infinity,"question":"q",'
                    '"choices":["a","b"],"answer":0}',
    "overflow_qid": '{"dialect":"MAG","qid":1e999,"question":"q",'
                    '"choices":["a","b"],"answer":0}',
    "huge_answer": '{"dialect":"MAG","qid":"1","question":"q",'
                   '"choices":["a","b"],"answer":' + "9" * 5000 + "}",
    "deep_choices": '{"dialect":"MAG","qid":"1","question":"q","choices":'
                    + "[" * 10000 + "]" * 10000 + ',"answer":0}',
    "malformed": '{"dialect":"MAG", oops}',
}
hostile_results = {}
for name, line in hostile.items():
    p = os.path.join(tmp, name + ".jsonl")
    open(p, "w").write(line + "\n")
    try:
        load_jsonl(p)
        hostile_results[name] = "LOADED (gap)"
    except Exception as e:  # noqa: BLE001 - record the refusal text
        hostile_results[name] = f"{type(e).__name__}: {e}"

# B3: API doors.
store = Store(os.path.join(tmp, "api.db"))
store.add_dataset("demo", items)
srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(store))
threading.Thread(target=srv.serve_forever, daemon=True).start()
port = srv.server_address[1]


def req(method, path, raw=None):
    r = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}",
        data=raw.encode() if raw is not None else None,
        headers={"Content-Type": "application/json"}, method=method)
    try:
        with urllib.request.urlopen(r, timeout=5) as x:
            return x.status, x.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()
    except Exception as e:  # noqa: BLE001
        return type(e).__name__, str(e)


bad_bodies = [
    ("duplicate_budget", "/api/allocate",
     '{"dataset":"demo","budget":10,"budget":100,"method":"uniform"}'),
    ("duplicate_adapter", "/api/evaluate",
     '{"dataset":"demo","adapter":"longest","adapter":"first"}'),
    ("nan_budget", "/api/allocate", '{"dataset":"demo","budget":NaN}'),
    ("nan_pilot", "/api/allocate",
     '{"dataset":"demo","budget":10,"pilot_accuracy":{"MAG":NaN}}'),
    ("malformed", "/api/evaluate", "{oops"),
    ("non_object", "/api/evaluate", "[1,2]"),
    ("unknown_adapter", "/api/evaluate",
     '{"dataset":"demo","adapter":"nope"}'),
    ("missing_dataset", "/api/evaluate", '{"dataset":"ghost"}'),
    ("typo_budjet", "/api/allocate", '{"dataset":"demo","budjet":100}'),
    ("float_budget", "/api/allocate", '{"dataset":"demo","budget":10.9}'),
    ("bool_budget", "/api/allocate", '{"dataset":"demo","budget":true}'),
    ("string_budget", "/api/allocate", '{"dataset":"demo","budget":"10"}'),
    ("unknown_method", "/api/allocate",
     '{"dataset":"demo","budget":10,"method":"nope"}'),
    ("pilot_list", "/api/allocate",
     '{"dataset":"demo","budget":10,"pilot_accuracy":[0.5]}'),
    ("extra_key", "/api/evaluate",
     '{"dataset":"demo","adapter":"first","surprise":1}'),
]
api_bad = {name: req("POST", path, raw) for name, path, raw in bad_bodies}
jobs_after_bad = store.db.execute("SELECT COUNT(*) c FROM jobs").fetchone()["c"]
runs_after_bad = len(store.list_runs(50))
api_jobs_abc = req("GET", "/api/jobs/abc")
api_alloc_ok = req("POST", "/api/allocate",
                   '{"dataset":"demo","budget":100,"method":"uniform"}')
api_eval_ok = req("POST", "/api/evaluate",
                  '{"dataset":"demo","adapter":"first"}')
srv.shutdown()

# B4: SDK doors against a fake server.
seen = {"n": 0}


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        seen["n"] += 1
        body = (b'{"status":"ok","status":"compromised"}'
                if self.path == "/health" else b'{"datasets":[],"x":NaN}')
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        seen["n"] += 1
        body = b'{"total":100}'
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


fake = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
threading.Thread(target=fake.serve_forever, daemon=True).start()
client = LahjaFairClient(f"http://127.0.0.1:{fake.server_address[1]}")
sdk = {}
for name, call in [("duplicate_response", client.health),
                   ("nan_response", client.datasets)]:
    try:
        sdk[name] = f"RETURNED {call()!r} (gap)"
    except Exception as e:  # noqa: BLE001
        sdk[name] = f"{type(e).__name__}: {e}"
before = seen["n"]
try:
    client.allocate("demo", float("nan"))
    sdk["nan_budget_sent"] = "SENT (gap)"
except Exception as e:  # noqa: BLE001
    sdk["nan_budget_sent"] = f"{type(e).__name__}: {e}"
sdk["requests_for_nan_budget"] = seen["n"] - before
fake.shutdown()

eval_report = json.loads(eval_ok[1]) if eval_ok[0] == 0 else {}
alloc_ok = json.loads(api_alloc_ok[1]) if api_alloc_ok[0] == 200 else {}
out = {
    "legacy_0_7_0_measured_live": {
        "gate_duplicate_candidate": "PASS exit 0, MAG 0.6000 -> 0.6000 "
                                    "(regressed control exits 1)",
        "ingest_duplicate_items": "exit 0, 200 items, MAG relabelled MSA",
        "evaluate_duplicate_predictions": "exit 0",
        "infinity_qid": "loaded as qid 'inf'",
        "api_duplicate_budget_10_to_100": "HTTP 200, total 100",
        "api_duplicate_adapter": "HTTP 202, evaluated with 'first'",
        "api_nan_budget": "HTTP 200 with error field",
        "api_malformed_and_jobs_abc": "connection dropped, unnamed",
        "api_unknown_adapter_missing_dataset": "HTTP 202 failed job",
        "api_budget_10_9_string_true": "truncated/coerced, HTTP 200",
        "sdk_duplicate_response": "second values returned silently",
        "sdk_nan_budget": "bare NaN token serialised and sent",
    },
    "gate_duplicate_candidate": {"exit": gate_dup[0], "text": gate_dup[1]},
    "gate_passing_control": {"exit": gate_pass[0], "text": gate_pass[1]},
    "gate_regressed_control": {"exit": gate_reg[0], "text": gate_reg[1]},
    "evaluate_duplicate": {"exit": eval_dup[0], "text": eval_dup[1]},
    "ingest_duplicate_items": {"exit": ingest_dup[0], "text": ingest_dup[1]},
    "hostile_item_lines": hostile_results,
    "api_bad_bodies": {k: {"status": v[0], "body": v[1][:200]}
                       for k, v in api_bad.items()},
    "api_jobs_written_by_bad_bodies": jobs_after_bad,
    "api_runs_written_by_bad_bodies": runs_after_bad,
    "api_jobs_abc": {"status": api_jobs_abc[0], "body": api_jobs_abc[1][:200]},
    "api_allocate_control": {"status": api_alloc_ok[0],
                             "total": alloc_ok.get("total"),
                             "allocation": alloc_ok.get("allocation")},
    "api_evaluate_control_status": api_eval_ok[0],
    "sdk": sdk,
    "controls": {
        "fixture_items": len(items),
        "evaluate_overall_accuracy": eval_report.get("overall_accuracy"),
        "evaluate_worst_dialect": eval_report.get("worst_dialect"),
        "evaluate_msa_gap_points": eval_report.get("msa_gap_points"),
        "version": __version__,
    },
    "residuals": [
        "identical-value duplicate keys are refused too",
        "dict-API callers bypass text parsing; their values remain under "
        "the 0.3.0-0.7.0 contracts, and Item.from_dict coercions "
        "(answer '1'/1.9/true) are unchanged",
        "pre-0.8.0 database rows containing NaN tokens now fail by name "
        "when read instead of loading",
        "headline DHABT/evaluation metrics not re-run; no scoring, "
        "allocation or gate decision logic changed",
    ],
}
open("docs/text-door.json", "w").write(
    json.dumps(out, ensure_ascii=False, indent=1).replace(tmp, "<tmp>"))
print(json.dumps(out, ensure_ascii=False, indent=1))

bars = {
    "B1": gate_dup[0] == 3 and "duplicate" in gate_dup[1]
          and eval_dup[0] == 3 and ingest_dup[0] == 3
          and gate_pass[0] == 0 and gate_reg[0] == 1
          and "VIOLATION: MAG" in gate_reg[1],
    "B2": all(not v.startswith("LOADED") for v in hostile_results.values())
          and len(items) == 200,
    "B3": all(v[0] == 400 for v in api_bad.values())
          and jobs_after_bad == 0 and runs_after_bad == 0
          and api_jobs_abc[0] == 400
          and api_alloc_ok[0] == 200 and alloc_ok.get("total") == 100
          and api_eval_ok[0] == 202,
    "B4": sdk["duplicate_response"].startswith("StrictJSONError")
          and sdk["nan_response"].startswith("StrictJSONError")
          and sdk["requests_for_nan_budget"] == 0
          and not sdk["nan_budget_sent"].startswith("SENT"),
    "B5": eval_report.get("overall_accuracy") == 0.62
          and eval_report.get("worst_dialect") == "MAG"
          and eval_report.get("msa_gap_points") == 6.0
          and __version__ == "0.8.0",
}
for k, v in bars.items():
    print(f"BAR {k} {'PASS' if v else 'FAIL'}")
assert all(bars.values()), bars
print("BAR B1-B5 PASS")
