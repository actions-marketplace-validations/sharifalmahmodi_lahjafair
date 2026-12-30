# CLI reference
`lahjafair [--db PATH] <command>`
- `fetch NAME [--max-rows N]` — download DialectalArabicMMLU into the registry
- `ingest NAME items.jsonl` — register a JSONL item set
- `audit NAME` — leakage/bias audit (JSON)
- `allocate NAME --budget B [--method dhabt|uniform|neyman]`
- `evaluate NAME [--adapter longest|first|keyword|keyword-plain|recorded]
  [--predictions preds.json] [--allow-missing-predictions] [--report-ar]` —
  recorded predictions are keyed `domain|qid|dialect`; ambiguous legacy
  `qid|dialect`/`qid` keys, missing predictions (unless explicitly allowed,
  then defaulted to choice 0 and counted), and non-integer/out-of-range
  values are refused with exit code 3
- `gate (--items items.jsonl | --dataset NAME) --baseline b.json
  --candidate c.json [--max-drop-points 2] [--max-gap-increase-points N]
  [--min-worst-accuracy X] [--format text|json]` — CI release gate;
  exit 0 pass / 1 named violations / 3 refusal. The worst dialect is a
  dialect, never MSA (0.7.0), the MSA gap is signed, and
  `--min-worst-accuracy` floors the worst dialect only (MSA is covered
  by `--max-drop-points`)
- `serve [--host H] [--port P]` — API + Arabic console. All JSON text
  doors are strict (0.8.0): duplicate keys, `NaN`/`Infinity` and
  non-finite numbers are refused by name (CLI exit 3, API HTTP 400
  with zero writes); API bodies are contract-validated before enqueue
  (unknown fields/adapter/method, missing dataset and non-integer
  budgets are named 400s)
- `worker` — process queued jobs; `datasets`, `runs` — list registry/runs
