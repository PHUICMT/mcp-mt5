"""Backtest report comparison + regression detection."""
from __future__ import annotations

import re
from pathlib import Path

from .parsers import parse_tester_report, read_text_auto


_NUM_RE = re.compile(r"[-+]?\d+(?:\.\d+)?")


def _to_float(s: str | None) -> float | None:
    """Parse the first number in a report cell.

    MT5 prints thousands with a space ("10 000.00"), MT4 with none, some locales with a
    comma; composite cells such as "132 (43.85%)" yield the leading number (the count).
    """
    if s is None:
        return None
    cleaned = re.sub(r"[\s\u00a0\u2009,]", "", str(s))
    m = _NUM_RE.search(cleaned)
    return float(m.group(0)) if m else None


# Two reports only answer the same question when these agree. `expert` is deliberately not
# here: comparing two EAs is a valid thing to do, comparing two symbols or periods is not.
_IDENTITY_KEYS = ("symbol", "model", "initial_deposit", "currency", "leverage", "company")


def comparability(base: dict, cand: dict, base_period: dict, cand_period: dict) -> dict:
    """Whether a delta between these two reports means anything.

    A difference in symbol, period, broker or starting capital makes the two runs different
    experiments, and the numeric diff below is then measuring the setup, not the change under
    test. Fields absent from either report are listed in `unknown` instead of being assumed equal.
    """
    differences: list[dict] = []
    unknown: list[str] = []
    for key in _IDENTITY_KEYS:
        bv, cv = base.get(key), cand.get(key)
        if bv is None or cv is None:
            unknown.append(key)
        elif str(bv).strip() != str(cv).strip():
            differences.append({"key": key, "baseline": bv, "candidate": cv})
    for key in ("timeframe", "from", "to"):
        bv, cv = base_period.get(key), cand_period.get(key)
        if not bv or not cv:
            unknown.append(f"period_{key}")
        elif bv != cv:
            differences.append({"key": f"period_{key}", "baseline": bv, "candidate": cv})

    notes: list[str] = []
    if base.get("expert") and cand.get("expert") and base["expert"] != cand["expert"]:
        notes.append(f"different experts: {base['expert']} vs {cand['expert']}")
    bq, cq = base.get("history_quality"), cand.get("history_quality")
    if bq and cq and str(bq).strip() != str(cq).strip():
        notes.append(f"history quality differs: {bq} vs {cq}")
    return {"comparable": not differences, "differences": differences, "unknown": unknown, "notes": notes}


def compare_reports(baseline: str | Path, candidate: str | Path) -> dict:
    """Diff two MT5 tester HTML reports key-by-key."""
    bp = Path(baseline)
    cp = Path(candidate)
    if not bp.exists():
        return {"error": f"baseline missing: {bp}"}
    if not cp.exists():
        return {"error": f"candidate missing: {cp}"}

    base_parsed = parse_tester_report(read_text_auto(bp))
    cand_parsed = parse_tester_report(read_text_auto(cp))
    base = base_parsed["summary"]
    cand = cand_parsed["summary"]

    keys = set(base) | set(cand)
    diffs: list[dict] = []
    for k in sorted(keys):
        bv = base.get(k)
        cv = cand.get(k)
        bf = _to_float(bv)
        cf = _to_float(cv)
        delta = None
        pct = None
        if bf is not None and cf is not None:
            delta = round(cf - bf, 6)
            pct = round((delta / bf) * 100, 4) if bf != 0 else None
        diffs.append({"key": k, "baseline": bv, "candidate": cv, "delta": delta, "pct": pct})

    return {
        "baseline": str(bp),
        "candidate": str(cp),
        "baseline_summary": base,
        "candidate_summary": cand,
        "baseline_period": base_parsed.get("period") or {},
        "candidate_period": cand_parsed.get("period") or {},
        "comparability": comparability(base, cand, base_parsed.get("period") or {},
                                       cand_parsed.get("period") or {}),
        "parser_version": base_parsed.get("parser_version"),
        "diffs": diffs,
    }


def regression_check(baseline: str | Path, candidate: str | Path,
                     guards: dict[str, float] | None = None) -> dict:
    """Detect regressions vs guard thresholds.

    `guards` is a mapping of summary key → minimum acceptable percentage delta vs baseline.
    Example: `{"net_profit": -5, "profit_factor": -10}` means the candidate may not be
    more than 5% worse than baseline net profit, or 10% worse on profit factor.
    """
    cmp = compare_reports(baseline, candidate)
    if "error" in cmp:
        return cmp

    guards = guards or {"net_profit": -5.0, "profit_factor": -10.0, "max_drawdown": 25.0}
    violations: list[dict] = []
    comp = cmp["comparability"]
    if not comp["comparable"]:
        # Guards compare numbers from two different experiments here, so the pass/fail is
        # meaningless whatever the percentages say.
        violations.append({"key": "comparability", "kind": "not_comparable",
                           "differences": comp["differences"]})
    for d in cmp["diffs"]:
        key = d["key"]
        if key not in guards or d["pct"] is None:
            continue
        threshold = guards[key]
        # For drawdown / loss style metrics, an *increase* (positive pct) is bad.
        # Otherwise a *decrease* below threshold is bad.
        if "drawdown" in key or "loss" in key:
            if d["pct"] > threshold:
                violations.append({"key": key, "pct": d["pct"], "threshold": threshold,
                                   "kind": "regression"})
        else:
            if d["pct"] < threshold:
                violations.append({"key": key, "pct": d["pct"], "threshold": threshold,
                                   "kind": "regression"})

    return {
        "baseline": cmp["baseline"],
        "candidate": cmp["candidate"],
        "guards": guards,
        "comparability": comp,
        "violations": violations,
        "ok": len(violations) == 0,
    }
