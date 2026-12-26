"""Pre-registered CI-gate benchmark (0.6.0). Run from repo root:
PYTHONPATH=src python3 scripts/ci_gate_benchmark.py
Writes docs/ci-gate.json. Legacy numbers were measured live on 0.5.0
before the fix and are recorded, not re-run."""
import json, subprocess, sys, time
sys.path.insert(0, "src")
from lahjafair.gate import compare_predictions, GateRefusalError
from lahjafair.ingest import load_jsonl
from lahjafair.models import RecordedPredictions

FIX = "examples/ci-gate"
items = load_jsonl(f"{FIX}/items.jsonl")
def preds(name):
    return RecordedPredictions(json.load(open(f"{FIX}/{name}"))).predict(items)
base, cand, reg = preds("baseline.json"), preds("candidate.json"), preds("candidate-regressed.json")

t0 = time.time()
passing = compare_predictions(items, base, cand)
regressed = compare_predictions(items, base, reg)
gap = compare_predictions(items, base, cand, max_gap_increase_points=5)
floor = compare_predictions(items, base, cand, min_worst_accuracy=0.6)
refusals = {}
for name, kw in [("max_drop_points=-1", dict(max_drop_points=-1)),
                 ("max_drop_points=nan", dict(max_drop_points=float("nan"))),
                 ("min_worst_accuracy=1.5", dict(min_worst_accuracy=1.5))]:
    try:
        compare_predictions(items, base, cand, **kw); refusals[name] = "NOT REFUSED"
    except GateRefusalError as e:
        refusals[name] = str(e)
try:
    compare_predictions([], [], []); refusals["empty items"] = "NOT REFUSED"
except GateRefusalError as e:
    refusals["empty items"] = str(e)
elapsed = time.time() - t0

def cli(candidate):
    r = subprocess.run([sys.executable, "-m", "lahjafair", "gate",
                        "--items", f"{FIX}/items.jsonl",
                        "--baseline", f"{FIX}/baseline.json",
                        "--candidate", f"{FIX}/{candidate}"],
                       capture_output=True, text=True,
                       env={"PYTHONPATH": "src", "PATH": "/usr/bin:/bin"})
    return r.returncode

out = {
  "legacy_0_5_0_measured_live": {
    "gate_subcommand": "invalid choice, exit 2",
    "action_yml": "absent",
    "regressed_pair_evaluate_exit": 0,
    "regressed_pair": "MSA 0.60->0.80, MAG 0.60->0.40, overall 0.60->0.60, no violation named"},
  "passing_pair": {"passed": passing["passed"],
                   "overall_delta_points": passing["overall"]["delta_points"],
                   "per_dialect_delta": {d: r["delta_points"] for d, r in passing["per_dialect"].items()},
                   "cli_exit": cli("candidate.json")},
  "regressed_pair": {"passed": regressed["passed"],
                     "violations": regressed["violations"],
                     "overall_delta_points": regressed["overall"]["delta_points"],
                     "per_dialect_delta": {d: r["delta_points"] for d, r in regressed["per_dialect"].items()},
                     "cli_exit": cli("candidate-regressed.json")},
  "gap_threshold_5pts_on_passing_pair": {"passed": gap["passed"], "violations": gap["violations"]},
  "worst_floor_0_6_on_passing_pair": {"passed": floor["passed"], "violations": floor["violations"]},
  "refusals_by_name": refusals,
  "four_comparisons_seconds": round(elapsed, 3),
  "residuals": ["point-estimate policy gate, thresholds are the team's choice; "
                "the DHABT sequential test is the statistical layer",
                "item labels in the supplied file are trusted"],
}
json.dump(out, open("docs/ci-gate.json", "w"), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False, indent=1))
assert passing["passed"] and not regressed["passed"]
assert all(v != "NOT REFUSED" for v in refusals.values())
