# Changelog
## 0.8.0 — 2026-12-30
- Text-door contract. The 0.3.0-0.7.0 contracts validate the parsed
  dict, but every text door parsed with plain `json.load/loads`, so
  duplicate JSON keys silently last-won and `NaN`/`Infinity` were
  accepted as tokens: measured live on unmodified 0.7.0, a gate
  candidate file carrying the regressed predictions plus duplicate
  `demo|*|MAG` keys with baseline values reported PASS exit 0 (MAG
  0.6000 -> 0.6000), hiding the -20 pt MAG collapse the regressed
  control catches with exit 1; duplicate `dialect`/`answer` keys in
  items JSONL ingested silently (MAG relabelled MSA); `qid: Infinity`
  loaded as qid `'inf'` and `answer: NaN` crashed unnamed; the API
  allocated total 100 for duplicate `budget` 10->100, evaluated with
  `'first'` for duplicate `adapter`, returned HTTP 200 with an error
  field for `budget: NaN`, dropped the connection unnamed on malformed
  JSON and `GET /api/jobs/abc`, returned 202 with a failed job for an
  unknown adapter / missing dataset, and truncated/coerced budget
  `10.9`/`"10"`/`true`; the SDK returned second values from a
  duplicate-key response and serialised a bare `NaN` budget token.
  New `strictjson.loads_json_strict` (duplicate keys at any depth,
  `NaN`/`Infinity`, `1e999` overflow, oversized integers, deep
  nesting, invalid UTF-8 refused by name) now guards items JSONL
  (file:line), prediction files, the gate, HF/model-endpoint
  responses, API bodies, SDK responses and stored rows; API bodies
  are contract-validated before enqueue (unknown/typo keys, unknown
  adapter/method, missing dataset, non-integer budget, non-object
  `pilot_accuracy` are HTTP 400 by name with zero writes; a failed
  job is HTTP 400, not 200/202). CLI refusals exit 3. Controls
  unchanged: gate passing/regressed exits 0/1, allocate total 100
  (50 MAG + 50 MSA), recorded evaluate overall 0.62, worst MAG, gap
  6.0 pts. Declared breaking: identical-value duplicates refused;
  last-wins/NaN payloads, extra keys and string/float budgets fail
  closed; pre-0.8.0 DB rows with `NaN` tokens fail by name on read.
  Headline DHABT/evaluation metrics not re-run (no scoring,
  allocation or gate decision logic changed). Pre-registered
  benchmark: `scripts/text_door_benchmark.py`, `docs/text-door.json`.
## 0.7.0 — 2026-12-29
- Worst-dialect definition contract. `score_predictions` chose the
  "worst dialect" over MSA + dialects while `bootstrap_gap_ci` and DHABT
  allocation choose over dialects only: measured live on 0.6.0, the
  shipped fixture baseline (MSA 0.60 = MAG 0.60) reported
  `worst_dialect: MSA`; a label-swapped pair (MSA 0.40, MAG 0.80)
  reported worst MSA with `msa_gap_points` 0.0 while the bootstrap gap
  on the same items/predictions was -40.0 points, and the gate floor
  fired as "worst dialect MSA at 0.4000"; a MAG-only set reported no
  worst dialect/dialect mean/fairness at all, an MSA-only set reported
  worst "MSA", and all-wrong predictions crashed with ZeroDivisionError
  in the fairness ratio. Worst is now the exact correct/n minimum over
  the dialects present (never MSA/English; exact ties listed in the new
  `worst_dialects`), the gap is signed (negative = worst dialect beats
  MSA) and None without MSA items, dialect-only sets report a worst
  dialect, MSA-only sets report none, and the fairness ratio is None
  when every dialect accuracy is 0. Arabic report, console and gate
  text handle the signed/None gap. Breaking, declared: consumers
  expecting worst_dialect == "MSA" or a non-negative gap, and the
  `min_worst_accuracy` floor no longer floors MSA itself (MSA remains
  protected by the per-variety max-drop rule). Fixture accuracies and
  gate decisions unchanged; headline metrics not re-run (MSA is highest
  in all 19 published profiles, so the legacy choice never fired
  there). Pre-registered benchmark:
  `scripts/worst_dialect_benchmark.py`, `docs/worst-dialect.json`.
## 0.6.0 — 2026-12-27
- CI release gate (distribution depth). LahjaFair could evaluate but not
  gate a release: measured live on 0.5.0, `lahjafair gate` was an invalid
  choice (exit 2), no `action.yml` existed, and `evaluate` exited 0 on a
  candidate where MAG fell 20 points (0.60 -> 0.40) while MSA rose 20 and
  the overall average stayed 0.60 — the exact collapse the platform exists
  to catch, invisible to any pipeline. New `lahjafair gate --items
  items.jsonl|--dataset name --baseline b.json --candidate c.json
  [--max-drop-points 2] [--max-gap-increase-points N]
  [--min-worst-accuracy X] [--format text|json]`: per-dialect deltas with
  McNemar, worst dialect and MSA gap both sides, exit 1 with named
  violations / 0 pass / 3 refusal by name (missing or ambiguous
  predictions, bad files, invalid thresholds, empty or dialect-free
  items). Composite `action.yml` for GitHub Actions; this repo's CI runs
  the shipped action on the passing fixture and asserts the regressed
  fixture exits 1. Point-estimate policy gate — thresholds are the team's
  choice; the DHABT sequential test remains the statistical layer.
  Headline metrics unchanged, not re-run. Pre-registered benchmark:
  `scripts/ci_gate_benchmark.py`, `docs/ci-gate.json`.
## 0.5.0 — 2026-12-26
- Sequential gate contract. `SequentialGate` used the alpha=0.01 boundary
  (2.576) for every alpha != 0.05 at interim looks but hardcoded the
  alpha=0.05 value (1.959964) at the final look: measured live on
  unmodified 0.4.0, an alpha=0.01 gate DROPped at z=2.20 on the final
  look, an alpha=0.10 gate's half-budget boundary was 3.063 (identical
  to alpha=0.01; correct 1.956), alpha=0.001 still got 2.576 (correct
  3.291), a terminal DROP flipped to NO_DROP on an extra look,
  drop_se=0 at max_items returned CONTINUE forever, and 14/14 invalid
  inputs (alpha 0/1.5/negative, max_items 0/negative, min_drop -0.5/2,
  NaN drop, inf/zero SE, items negative/over max/backwards, drop=5)
  were silently decided or crashed unnamed. The exact normal quantile
  for the requested alpha now applies at every look, terminal decisions
  latch (extra looks return the decision without counting), zero items
  spent cannot decide, and invalid inputs are refused with
  `GateContractError` naming the field. Default alpha=0.05 decisions
  match legacy on 224 swept cases except 3 zero-items DROPs (now
  CONTINUE, declared), so the headline gate simulation numbers stand
  unchanged and were not re-run. Pre-registered benchmark:
  `scripts/gate_contract_benchmark.py`, `docs/gate-contract.json`.
## 0.4.0 — 2026-12-25
- Allocation feasibility contract. `allocate()` stated sum == budget,
  a_s <= n_pop and a per-dialect floor but validated none of them: on the
  real 192 Arabic strata (population 18,810), a budget of 20,691 returned
  sum 19,002 with all 192 strata allocated one phantom item over their
  population cap, and budget 50,000 returned the same 19,002 — silently,
  as a successful CLI/worker allocation. Aggregate-impossible dialect floors
  (0.25 x 6 dialects) were likewise violated silently (a dialect smaller
  than its floor saturates at its whole population — kept, now documented), negative n_pop returned a negative
  allocation, pilot_p outside [0, 1] was silently clamped, and
  non-positive costs crashed with raw ZeroDivisionError/math-domain
  errors. Such requests are now refused with `AllocationInfeasibleError`
  naming the constraint (CLI exits 3; worker jobs fail by name); integer
  rounding is cap-aware and repairs dialect floors. Feasible allocations
  are unchanged: byte-identical to legacy on all 38 swept feasible cases
  (budgets 384..18,810, all methods, cost variants), so headline
  allocation numbers stand. Pre-registered benchmark:
  `scripts/allocation_feasibility_benchmark.py`,
  `docs/allocation-feasibility.json` (bar B1 did not trip as written at
  budget = population + 1 — sum matched, one phantom item; recorded in
  the JSON).
## 0.3.0 — 2026-12-24
- Recorded-prediction identity contract. The pre-0.3.0 key `qid|dialect`
  omitted the domain, but qid repeats across domains: on the real
  21,945-item DialectalArabicMMLU set there are only 100 qids x 32 domains,
  so legacy keys collide on 100% of items (700 unique keys, max
  multiplicity 32). An oracle prediction set imported through legacy keys
  scored 27.8% instead of 100%; longest-choice predictions changed on
  73.1% of items and accuracy moved 27.55% -> 24.23%, flipping the
  MSA-minus-MAG gap sign. Canonical key is now `domain|qid|dialect`
  (`prediction_key()`); legacy `qid|dialect` / bare-`qid` keys are accepted
  only when they match exactly one item and refused when ambiguous;
  missing predictions are refused by default instead of silently
  defaulting to choice 0 (`--allow-missing-predictions` opts in, counted
  in the report as `prediction_keys`); non-integer or out-of-range values
  are refused. CLI exits 3 naming the problem. Pre-registered benchmark:
  `scripts/prediction_identity_benchmark.py`, `docs/prediction-identity.json`.
## 0.2.0 — 2026-12-23
- Paired (cluster) bootstrap for the MSA-minus-worst-dialect gap CI:
  resamples parallel (domain, qid) item clusters across dialects instead
  of resampling dialects independently, which destroyed item-difficulty
  correlation and inflated the interval. Falls back to independent
  resampling (reported in `method`) when item keys do not align.
  Pre-registered benchmark (`scripts/paired_bootstrap_benchmark.py`,
  `docs/paired-bootstrap.json`): known-truth coverage 96.0% at mean width
  6.97 pts vs independent 98.5% at 7.87 (200 trials, ratio 1.129); on the
  real 18,810 Arabic items with the longest-choice baseline, CI width
  1.43 vs 3.80 pts; correctness correlation vs MSA 0.76-0.91.
## 0.1.0 — 2026-12-20
- First release: dataset registry + ingest, leakage/bias audit, model adapters
  (built-in baselines, recorded predictions, OpenAI-compatible HTTP),
  per-dialect scoring with Wilson CIs and gap reporting, DHABT budget
  allocation, sequential regression gate, worker queue, Arabic RTL console,
  SDK, CLI, Docker Compose self-hosting.
