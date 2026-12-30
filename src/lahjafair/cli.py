"""Command-line interface."""
import argparse, json, os, sys, collections
from .store import Store
from .ingest import load_jsonl, fetch_hf_rows, audit_items, dump_jsonl
from .models import ADAPTERS, RecordedPredictions, PredictionIdentityError
from .scoring import score_predictions, bootstrap_gap_ci
from .dhabt import allocate, AllocationInfeasibleError
from .domain import ARABIC_VARIETIES, PUBLISHED_AVERAGE
from .report import arabic_report
from .gate import compare_predictions, format_gate_text, GateRefusalError
from .strictjson import loads_json_strict, StrictJSONError

def main(argv=None):
    ap = argparse.ArgumentParser(prog="lahjafair", description="Dialect-fair Arabic LLM evaluation platform")
    ap.add_argument("--db", default=os.environ.get("LAHJAFAIR_DB", "lahjafair.db"))
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("ingest"); p.add_argument("name"); p.add_argument("path")
    p = sub.add_parser("fetch"); p.add_argument("name"); p.add_argument("--max-rows", type=int)
    p = sub.add_parser("audit"); p.add_argument("name")
    p = sub.add_parser("evaluate"); p.add_argument("name")
    p.add_argument("--adapter", default="longest", choices=list(ADAPTERS)+["recorded"])
    p.add_argument("--predictions"); p.add_argument("--report-ar", action="store_true")
    p.add_argument("--allow-missing-predictions", action="store_true",
                   help="default items without a recorded prediction to choice 0 (counted in the report)")
    p = sub.add_parser("allocate"); p.add_argument("name"); p.add_argument("--budget", type=int, required=True)
    p.add_argument("--method", default="dhabt", choices=["dhabt","uniform","neyman"])
    p = sub.add_parser("gate", help="CI release gate: baseline vs candidate predictions per dialect")
    p.add_argument("--items", help="items JSONL (dialect/qid/question/choices/answer/domain)")
    p.add_argument("--dataset", help="dataset name already ingested in --db (instead of --items)")
    p.add_argument("--baseline", required=True, help="baseline predictions JSON (domain|qid|dialect keys)")
    p.add_argument("--candidate", required=True, help="candidate predictions JSON")
    p.add_argument("--max-drop-points", type=float, default=2.0)
    p.add_argument("--max-gap-increase-points", type=float)
    p.add_argument("--min-worst-accuracy", type=float)
    p.add_argument("--format", default="text", choices=["text","json"])
    p = sub.add_parser("serve"); p.add_argument("--host", default="127.0.0.1"); p.add_argument("--port", type=int, default=8765)
    p = sub.add_parser("worker")
    sub.add_parser("datasets"); sub.add_parser("runs")
    args = ap.parse_args(argv)
    store = Store(args.db)
    if args.cmd == "ingest":
        try:
            items = load_jsonl(args.path)
        except (OSError, ValueError) as e:
            print(f"ingest refusal: {e}", file=sys.stderr); sys.exit(3)
        store.add_dataset(args.name, items)
        print(json.dumps({"dataset": args.name, "n": len(items)}))
    elif args.cmd == "fetch":
        try:
            items = fetch_hf_rows(max_rows=args.max_rows)
        except (OSError, ValueError, KeyError, TypeError) as e:
            print(f"fetch refusal: {e}", file=sys.stderr); sys.exit(3)
        store.add_dataset(args.name, items)
        print(json.dumps({"dataset": args.name, "n": len(items)}))
    elif args.cmd == "audit":
        try:
            items = store.get_items(args.name)
        except KeyError as e:
            print(f"audit refusal: {e}", file=sys.stderr); sys.exit(3)
        print(json.dumps(audit_items(items), ensure_ascii=False, indent=1))
    elif args.cmd == "evaluate":
        try:
            items = store.get_items(args.name)
        except KeyError as e:
            print(f"evaluate refusal: {e}", file=sys.stderr); sys.exit(3)
        if args.adapter == "recorded":
            if not args.predictions:
                print("evaluate refusal: --adapter recorded needs "
                      "--predictions preds.json", file=sys.stderr); sys.exit(3)
            try:
                with open(args.predictions, encoding="utf-8") as f:
                    mapping = loads_json_strict(f.read(), source=args.predictions)
            except (OSError, StrictJSONError) as e:
                print(f"evaluate refusal: {e}", file=sys.stderr); sys.exit(3)
            if not isinstance(mapping, dict):
                print(f"evaluate refusal: {args.predictions}: predictions "
                      f"must be a JSON object", file=sys.stderr); sys.exit(3)
            adapter = RecordedPredictions(
                mapping, allow_missing=args.allow_missing_predictions)
        else:
            adapter = ADAPTERS[args.adapter]()
        try:
            preds = adapter.predict(items)
        except PredictionIdentityError as e:
            print(f"prediction identity error: {e}", file=sys.stderr); sys.exit(3)
        report = score_predictions(items, preds)
        if args.adapter == "recorded":
            report["prediction_keys"] = adapter.key_forms
        store.add_run(args.name, adapter.name, report)
        if args.report_ar: print(arabic_report(report, adapter.name))
        else: print(json.dumps(report, ensure_ascii=False, indent=1))
    elif args.cmd == "allocate":
        try:
            items = store.get_items(args.name)
        except KeyError as e:
            print(f"allocate refusal: {e}", file=sys.stderr); sys.exit(3)
        cells = collections.Counter((it.dialect, it.domain) for it in items)
        strata = [{"dialect": d, "domain": dom, "n_pop": n,
                   "pilot_p": PUBLISHED_AVERAGE.get(d, 50)/100, "pilot_n": 30}
                  for (d, dom), n in sorted(cells.items()) if d in ARABIC_VARIETIES]
        try:
            alloc = allocate(strata, args.budget, method=args.method)
        except AllocationInfeasibleError as e:
            print(f"allocation infeasible: {e}", file=sys.stderr); sys.exit(3)
        by_d = collections.Counter()
        for s, a in zip(strata, alloc): by_d[s["dialect"]] += a
        print(json.dumps({"method": args.method, "budget": args.budget,
                          "by_dialect": dict(by_d), "total": sum(alloc)}, ensure_ascii=False))
    elif args.cmd == "gate":
        try:
            if bool(args.items) == bool(args.dataset):
                raise GateRefusalError("give exactly one of --items or --dataset")
            items = load_jsonl(args.items) if args.items else store.get_items(args.dataset)
            preds = []
            for path in (args.baseline, args.candidate):
                with open(path, encoding="utf-8") as f:
                    mapping = loads_json_strict(f.read(), source=path)
                if not isinstance(mapping, dict):
                    raise GateRefusalError(f"{path}: predictions must be a JSON object")
                preds.append(RecordedPredictions(mapping).predict(items))
            report = compare_predictions(
                items, preds[0], preds[1],
                max_drop_points=args.max_drop_points,
                max_gap_increase_points=args.max_gap_increase_points,
                min_worst_accuracy=args.min_worst_accuracy)
        except (GateRefusalError, PredictionIdentityError, OSError,
                ValueError, KeyError) as e:
            print(f"gate refusal: {e}", file=sys.stderr); sys.exit(3)
        print(json.dumps(report, ensure_ascii=False, indent=1)
              if args.format == "json" else format_gate_text(report))
        sys.exit(0 if report["passed"] else 1)
    elif args.cmd == "serve":
        from .server import serve; serve(store, args.host, args.port)
    elif args.cmd == "worker":
        from .worker import run_forever; run_forever(store)
    elif args.cmd == "datasets":
        print(json.dumps(store.list_datasets(), ensure_ascii=False))
    elif args.cmd == "runs":
        print(json.dumps(store.list_runs(10), ensure_ascii=False, indent=1))
if __name__ == "__main__": main()
