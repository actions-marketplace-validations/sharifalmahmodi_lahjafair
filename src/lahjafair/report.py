"""Arabic release-gate report from a scoring report dict."""
from .domain import DIALECTS

def arabic_report(report, model_name=""):
    lines = [f"# تقرير بوابة الإصدار — LahjaFair", ""]
    if model_name: lines.append(f"النموذج: {model_name}")
    lines.append(f"عدد البنود: {report['n']} | الدقة الكلية: {report['overall_accuracy']:.1%}")
    lines.append("")
    lines.append("| اللهجة | الدقة | فترة الثقة ٩٥٪ | العدد |")
    lines.append("|---|---|---|---|")
    for d, v in report["by_dialect"].items():
        name = DIALECTS.get(d, {}).get("name_ar", d)
        lines.append(f"| {name} ({d}) | {v['accuracy']:.1%} | {v['ci95'][0]:.1%}–{v['ci95'][1]:.1%} | {v['n']} |")
    if "worst_dialect" in report:
        w = report["worst_dialect"]
        tied = report.get("worst_dialects") or [w]
        worst_txt = "، ".join(f"{DIALECTS[d]['name_ar']} ({d})" for d in tied)
        if len(tied) > 1: worst_txt += " (تعادل)"
        gap = report.get("msa_gap_points")
        if gap is None:
            gap_txt = "فجوة الفصحى: لا بنود فصحى في هذه المجموعة"
        elif gap < 0:
            gap_txt = f"فجوة الفصحى عن أضعف لهجة: {gap} نقطة (أضعف لهجة أعلى من الفصحى)"
        else:
            gap_txt = f"فجوة الفصحى عن أضعف لهجة: {gap} نقطة"
        ratio = report.get("fairness_minmax_ratio")
        ratio_txt = ("غير معرّفة (دقة كل اللهجات صفر)" if ratio is None else str(ratio))
        lines += ["", f"أضعف لهجة: {worst_txt}", gap_txt,
                  f"نسبة الإنصاف (الأدنى/الأعلى بين اللهجات): {ratio_txt}"]
    lines += ["", "ملاحظة: الرقم الكلي وحده لا يكفي لقرار الإصدار؛ القرار على أضعف لهجة وفجوتها."]
    return "\n".join(lines)
