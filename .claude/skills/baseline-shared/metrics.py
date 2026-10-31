#!/usr/bin/env python3
"""Designated-record retrieval metrics from eval_run.py logs + a gold file (no model calls).

These metrics measure whether designated records reached the answering model. They do not
measure whether records are correct and do not measure anything about the user.

  metrics.py --gold GOLD.json LOGS/*.jsonl

GOLD: {request: {condition: {"clusters": [ids], "memory_ids": [ids], "goal_ids": [ids],
                              "rationale_ids": [ids]?}}}.
Per condition: cluster/memory recall, precision, budget use, drop count, parse-error and degraded counts.
Recall/precision are over INCLUDED ids (what the answering model saw). Requests missing from GOLD are skipped.
"""
import argparse, json
from pathlib import Path

ALIASES = {"baseline": "goals_only", "motivation": "goals_rationale"}


def _ratio(a, b):
    return round(a / b, 3) if b else None


def score(row, gold):
    """Score retrieval of designated IDs, not record correctness or user attributes."""
    inc, cl = set(row["included_ids"]), set(row["clusters"])
    g, gc = set(gold["memory_ids"]), set(gold["clusters"])
    out = {"cluster_recall": _ratio(len(cl & gc), len(gc)),
           "memory_recall": _ratio(len(inc & g), len(g)),
           "precision": _ratio(len(inc & g), len(inc)),
           "budget_use": _ratio(row["context_tokens"], row["budget_tokens"]),
           "dropped": len(row["dropped_over_budget"]),
           "parse_errors": len(row["parse_errors"]), "degraded": len(row.get("degraded", []))}
    if gold.get("goal_ids"):
        out["goal_recall"] = _ratio(len(inc & set(gold["goal_ids"])), len(gold["goal_ids"]))
    rationale_ids = gold.get("rationale_ids", gold.get("motivation_ids", []))
    if rationale_ids:
        out["rationale_recall"] = _ratio(len(inc & set(rationale_ids)), len(rationale_ids))
        out["motivation_recall"] = out["rationale_recall"]  # deprecated compatibility alias
    return out


def report(gold, logs):
    """Aggregate designated-record retrieval metrics; this is not a user or correctness measure."""
    rows = [json.loads(l) for p in logs for l in Path(p).read_text().splitlines() if l.strip()]
    by = {}
    for r in rows:
        condition = ALIASES.get(r["condition"], r["condition"])
        conditions = gold.get(r["request"], {})
        g = conditions.get(condition)
        if g is None:
            legacy = next((old for old, new in ALIASES.items() if new == condition), None)
            g = conditions.get(legacy)
        if g:
            by.setdefault(condition, []).append(score(r, g))
    res = {}
    for cond, ss in by.items():
        res[cond] = {"n": len(ss)}
        for k in ss[0]:
            vals = [s[k] for s in ss if s.get(k) is not None]
            res[cond][k] = round(sum(vals) / len(vals), 3) if vals else None
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gold", required=True); ap.add_argument("logs", nargs="+")
    a = ap.parse_args()
    print(json.dumps(report(json.loads(Path(a.gold).read_text()), a.logs), indent=2))
