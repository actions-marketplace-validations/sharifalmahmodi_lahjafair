"""CI release gate: baseline vs candidate recorded predictions, per dialect.

The pooled average can stay flat while one dialect collapses (measured on
the shipped fixture: MSA +20 points, MAG -20, overall unchanged), so the
gate decides on per-dialect drops, the worst dialect, and the MSA gap --
never on the average alone. Point estimates only: this is a release-policy
check with team-chosen thresholds, not the DHABT sequential test.
"""
import math

from .domain import ARABIC_VARIETIES, DIALECT_ONLY
from .scoring import mcnemar, score_predictions


class GateRefusalError(ValueError):
    """The gate cannot honestly decide; the message names the field."""


def _check_threshold(name, value, lo, hi):
    if isinstance(value, bool) or not isinstance(value, (int, float)) \
            or not math.isfinite(value) or not lo <= value <= hi:
        raise GateRefusalError(
            f"{name} must be a finite number in [{lo}, {hi}], got {value!r}")


def compare_predictions(items, baseline_preds, candidate_preds,
                        max_drop_points=2.0, max_gap_increase_points=None,
                        min_worst_accuracy=None):
    """Return a gate report dict; report["passed"] is the decision.

    Violations: any Arabic variety dropping more than max_drop_points,
    the MSA-minus-worst gap widening more than max_gap_increase_points
    (when set), or the candidate worst dialect below min_worst_accuracy
    (when set). The worst dialect is a dialect, never MSA (0.7.0; the
    floor therefore does not floor MSA itself -- MSA is protected by
    the per-variety max-drop rule), and the gap is signed. Invalid
    thresholds / empty or dialect-free item sets are refused by name
    instead of silently passing.
    """
    _check_threshold("max_drop_points", max_drop_points, 0, 100)
    if max_gap_increase_points is not None:
        _check_threshold("max_gap_increase_points",
                         max_gap_increase_points, 0, 100)
    if min_worst_accuracy is not None:
        _check_threshold("min_worst_accuracy", min_worst_accuracy, 0, 1)
    if not items:
        raise GateRefusalError("items is empty; nothing to gate")
    if len(baseline_preds) != len(items) or len(candidate_preds) != len(items):
        raise GateRefusalError("predictions length does not match items")
    present = [d for d in ARABIC_VARIETIES
               if any(it.dialect == d for it in items)]
    if not any(d in DIALECT_ONLY for d in present):
        raise GateRefusalError(
            "items contain no Arabic dialect (EGY/KSA/MAG/SYR/UAE); "
            "a dialect gate cannot decide on MSA/English alone")

    base = score_predictions(items, baseline_preds)
    cand = score_predictions(items, candidate_preds)
    per_dialect, violations = {}, []
    for d in present:
        b = base["by_dialect"][d]["accuracy"]
        c = cand["by_dialect"][d]["accuracy"]
        delta = round(100 * (c - b), 2)
        sub = [(it, bp, cp) for it, bp, cp
               in zip(items, baseline_preds, candidate_preds)
               if it.dialect == d]
        per_dialect[d] = {
            "n": base["by_dialect"][d]["n"],
            "baseline_accuracy": b, "candidate_accuracy": c,
            "delta_points": delta,
            "mcnemar": mcnemar([s[0] for s in sub],
                               [s[1] for s in sub], [s[2] for s in sub]),
        }
        if delta < -max_drop_points:
            violations.append(
                f"{d} dropped {-delta:.2f} points "
                f"({b:.4f} -> {c:.4f}), over max_drop_points="
                f"{max_drop_points}")
    worst = cand.get("worst_dialect")
    gap_b, gap_c = base.get("msa_gap_points"), cand.get("msa_gap_points")
    if max_gap_increase_points is not None:
        if gap_b is None or gap_c is None:
            raise GateRefusalError(
                "max_gap_increase_points needs MSA items to form the gap")
        if round(gap_c - gap_b, 2) > max_gap_increase_points:
            violations.append(
                f"MSA gap widened {round(gap_c - gap_b, 2):.2f} points "
                f"({gap_b} -> {gap_c}), over max_gap_increase_points="
                f"{max_gap_increase_points}")
    if min_worst_accuracy is not None and worst is not None:
        worst_acc = cand["by_dialect"][worst]["accuracy"]
        if worst_acc < min_worst_accuracy:
            violations.append(
                f"worst dialect {worst} at {worst_acc:.4f}, below "
                f"min_worst_accuracy={min_worst_accuracy}")
    return {
        "passed": not violations,
        "violations": violations,
        "thresholds": {"max_drop_points": max_drop_points,
                       "max_gap_increase_points": max_gap_increase_points,
                       "min_worst_accuracy": min_worst_accuracy},
        "n": len(items),
        "overall": {"baseline_accuracy": base["overall_accuracy"],
                    "candidate_accuracy": cand["overall_accuracy"],
                    "delta_points": round(100 * (
                        cand["overall_accuracy"]
                        - base["overall_accuracy"]), 2)},
        "per_dialect": per_dialect,
        "worst_dialect": {"baseline": base.get("worst_dialect"),
                          "candidate": worst},
        "msa_gap_points": {"baseline": gap_b, "candidate": gap_c},
        "mcnemar_overall": mcnemar(items, baseline_preds, candidate_preds),
    }


def format_gate_text(report):
    lines = ["LahjaFair CI gate: " + ("PASS" if report["passed"] else "FAIL"),
             f"items={report['n']}  overall "
             f"{report['overall']['baseline_accuracy']:.4f} -> "
             f"{report['overall']['candidate_accuracy']:.4f} "
             f"({report['overall']['delta_points']:+.2f} pts)"]
    for d, row in report["per_dialect"].items():
        lines.append(
            f"  {d} n={row['n']} {row['baseline_accuracy']:.4f} -> "
            f"{row['candidate_accuracy']:.4f} "
            f"({row['delta_points']:+.2f} pts, McNemar p="
            f"{row['mcnemar']['p_approx']})")
    gap_b, gap_c = (report['msa_gap_points']['baseline'],
                    report['msa_gap_points']['candidate'])
    gap_txt = (f"{gap_b} -> {gap_c} pts" if gap_b is not None
               else "n/a (no MSA items)")
    lines.append(f"  worst dialect: {report['worst_dialect']['baseline']} -> "
                 f"{report['worst_dialect']['candidate']}; MSA gap: {gap_txt}")
    for v in report["violations"]:
        lines.append(f"  VIOLATION: {v}")
    return "\n".join(lines)
