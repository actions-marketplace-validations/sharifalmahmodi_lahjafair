"""Pre-registered worst-dialect benchmark (0.7.0). Run from repo root:
PYTHONPATH=src python3 scripts/worst_dialect_benchmark.py
Writes docs/worst-dialect.json.

Gap (measured live on unmodified 0.6.0, shipped examples/ci-gate fixture
plus declared label-swap/subset transformations of it):
score_predictions chose the "worst dialect" over MSA + dialects, while
bootstrap_gap_ci and DHABT allocation choose it over dialects only.
- Fixture baseline (MSA 0.60 = MAG 0.60): worst_dialect reported "MSA".
- Label-swapped regressed pair (MSA 0.40, MAG 0.80): worst_dialect "MSA",
  msa_gap_points 0.0, while bootstrap_gap_ci on the same items/preds
  reported median gap -40.0 points. The gate floor then fired as
  "worst dialect MSA at 0.4000, below min_worst_accuracy=0.5".
- MAG-only subset: no worst_dialect / dialect_mean / fairness keys at all.
- MSA-only subset: worst_dialect "MSA", gap 0.0.
- All-wrong predictions on the fixture: ZeroDivisionError (fairness
  min/max with max = 0).
On the 19 published profiles MSA is above every dialect, so the legacy
choice never fired there; it fires on ties, dialect-tuned models, and
small samples -- exactly where a fairness report must not mislabel.

Pre-registered success bar (written before the fix):
B1 Fixture baseline/candidate/regressed: worst_dialect MAG/MAG/MAG with
   gaps 0.0/6.0/40.0 and per-dialect/overall accuracies unchanged.
B2 Label-swapped pair: worst_dialect MAG, msa_gap_points -40.0, agreeing
   in sign and value with the bootstrap median on the same data.
B3 MAG-only: worst_dialect MAG, dialect_mean and fairness present,
   msa_gap_points None. MSA-only: no worst_dialect key.
B4 All-wrong: no crash; fairness_minmax_ratio None (undefined at max=0),
   worst_dialects lists every dialect present (exact tie).
B5 Gate decisions on the shipped fixture unchanged (passing passes,
   regressed fails naming MAG); the min_worst_accuracy floor names a
   dialect, never MSA.
B6 Full test suite passes; headline metrics not re-run and unchanged.
Declared trade-off: consumers expecting worst_dialect == "MSA" or a
non-negative gap break; the floor no longer floors MSA itself (MSA is
still protected by the per-variety max-drop rule).
"""
import json, sys
sys.path.insert(0, "src")
from dataclasses import replace
from lahjafair.ingest import load_jsonl
from lahjafair.models import RecordedPredictions
from lahjafair.scoring import score_predictions, bootstrap_gap_ci
from lahjafair.gate import compare_predictions
from lahjafair.domain import PUBLISHED_PROFILES, DIALECT_ONLY

FIX = "examples/ci-gate"
items = load_jsonl(f"{FIX}/items.jsonl")
def preds(name):
    return RecordedPredictions(json.load(open(f"{FIX}/{name}"))).predict(items)
base, cand, reg = preds("baseline.json"), preds("candidate.json"), preds("candidate-regressed.json")

def summarise(r):
    return {"acc": {d: v["accuracy"] for d, v in sorted(r["by_dialect"].items())},
            "overall_accuracy": r["overall_accuracy"],
            "worst_dialect": r.get("worst_dialect"),
            "worst_dialects": r.get("worst_dialects"),
            "msa_gap_points": r.get("msa_gap_points"),
            "dialect_mean": r.get("dialect_mean"),
            "fairness_minmax_ratio": r.get("fairness_minmax_ratio")}

swap = [replace(it, dialect=("MAG" if it.dialect == "MSA" else "MSA")) for it in items]
subsets = {}
for label, d in [("mag_only", "MAG"), ("msa_only", "MSA")]:
    idx = [i for i, it in enumerate(items) if it.dialect == d]
    subsets[label] = summarise(score_predictions(
        [items[i] for i in idx], [base[i] for i in idx]))
all_wrong = [(it.answer + 1) % len(it.choices) for it in items]
gate_pass = compare_predictions(items, base, cand)
gate_reg = compare_predictions(items, base, reg)
gate_floor = compare_predictions(swap, base, reg, min_worst_accuracy=0.5)

out = {
  "legacy_0_6_0_measured_live": {
    "fixture_baseline_msa_0.60_mag_0.60_worst_dialect": "MSA",
    "label_swap_msa_0.40_mag_0.80": {"worst_dialect": "MSA",
        "msa_gap_points": 0.0, "bootstrap_gap_median": -40.0},
    "mag_only_keys_present": [],
    "msa_only_worst_dialect": "MSA",
    "all_wrong": "ZeroDivisionError: float division by zero",
    "gate_floor_violation": "worst dialect MSA at 0.4000, below min_worst_accuracy=0.5"},
  "fixture": {"baseline": summarise(score_predictions(items, base)),
              "candidate": summarise(score_predictions(items, cand)),
              "regressed": summarise(score_predictions(items, reg))},
  "label_swap_msa_lowest": {**summarise(score_predictions(swap, reg)),
      "bootstrap_gap_median": bootstrap_gap_ci(swap, reg, reps=200)["gap_points_median"]},
  "subsets": subsets,
  "all_wrong": summarise(score_predictions(items, all_wrong)),
  "gate": {"passing_passed": gate_pass["passed"],
           "passing_worst_dialect": gate_pass["worst_dialect"],
           "regressed_passed": gate_reg["passed"],
           "regressed_violations": gate_reg["violations"],
           "floor_on_msa_lowest_violations": gate_floor["violations"],
           "floor_on_msa_lowest_worst_dialect": gate_floor["worst_dialect"]},
  "published_profiles": {
      "n": len(PUBLISHED_PROFILES),
      "msa_above_every_dialect_in_all": all(
          p["MSA"] > max(p[d] for d in DIALECT_ONLY)
          for p in PUBLISHED_PROFILES.values())},
  "residuals": ["with a single dialect present fairness_minmax_ratio "
                "is 1.0 by construction (min = max), not evidence of fairness",
                "worst dialect is a point-estimate minimum over the "
                "dialects present; ties are listed in worst_dialects, "
                "uncertainty belongs to the Wilson/bootstrap intervals",
                "headline allocation/gate simulation numbers not re-run; "
                "unchanged because MSA is highest in all 19 published "
                "profiles and fixture accuracies are untouched"],
}
json.dump(out, open("docs/worst-dialect.json", "w"), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False, indent=1))

f = out["fixture"]
assert (f["baseline"]["worst_dialect"], f["baseline"]["msa_gap_points"]) == ("MAG", 0.0)  # B1
assert (f["candidate"]["worst_dialect"], f["candidate"]["msa_gap_points"]) == ("MAG", 6.0)
assert (f["regressed"]["worst_dialect"], f["regressed"]["msa_gap_points"]) == ("MAG", 40.0)
s = out["label_swap_msa_lowest"]
assert s["worst_dialect"] == "MAG" and s["msa_gap_points"] == -40.0  # B2
assert s["bootstrap_gap_median"] == -40.0
assert subsets["mag_only"]["worst_dialect"] == "MAG"  # B3
assert subsets["mag_only"]["msa_gap_points"] is None
assert subsets["mag_only"]["dialect_mean"] == 0.6
assert subsets["msa_only"]["worst_dialect"] is None
assert out["all_wrong"]["fairness_minmax_ratio"] is None  # B4
assert out["all_wrong"]["worst_dialects"] == ["MAG"]
assert gate_pass["passed"] and not gate_reg["passed"]  # B5
assert all("worst dialect MSA" not in v for v in gate_floor["violations"])
print("BAR B1-B5 PASS")
