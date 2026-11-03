"""Retrieval for memory conditions: frozen snapshots, stages 1-2 of baseline-shared/eval_run.py, budget packing.

The stage templates, retrieval system prompt, token estimator and parse fallbacks are imported from
eval_run.py, so this API pipeline and the CLI runner cannot drift apart. Stage 3 (the answer) is not
here: the runner makes one tool-free answer call with BASE_SYSTEM + MEMORY_LAYER (see conditions.py).

  clustered: 1) choose clusters from the index, 2) rank records from the chosen clusters + `general`,
             3) code packs ranked records into the retrieval budget.
  flat:      2) rank every record in the snapshot, 3) pack. No cluster index is ever sent.
"""
import importlib.util
import json
import sys
from pathlib import Path

# Loaded under its own name: memory-shared/ also has an eval_run.py, and both may be imported in one process.
_PATH = Path(__file__).resolve().parents[1] / ".claude" / "skills" / "baseline-shared" / "eval_run.py"
eval_run = sys.modules.get("baseline_eval_run")
if eval_run is None:
    _spec = importlib.util.spec_from_file_location("baseline_eval_run", _PATH)
    eval_run = importlib.util.module_from_spec(_spec)
    sys.modules["baseline_eval_run"] = eval_run
    _spec.loader.exec_module(eval_run)

CONDITION_ALIASES, GENERAL, STAGE1, STAGE2 = eval_run.CONDITION_ALIASES, eval_run.GENERAL, eval_run.STAGE1, eval_run.STAGE2
SYSTEM_PROMPT, TEMPLATES_SHA, tok = eval_run.SYSTEM_PROMPT, eval_run.TEMPLATES_SHA, eval_run.tok
canonical_condition, _json, _lexical = eval_run.canonical_condition, eval_run._json, eval_run._lexical

MODES = ("clustered", "flat")
SNAPSHOT_CONDITIONS = {"goals_rationale": "clustered", "goals_only": "clustered", "no_clustering": "flat"}


class Snapshot:
    """A frozen snapshot from `eval_run.py snapshot`, loaded once and only read afterwards."""

    def __init__(self, path):
        self.root = Path(path).expanduser().resolve()
        for name in ("FROZEN", "index.json", "memories.json"):
            if not (self.root / name).is_file():
                raise ValueError(f"{self.root} is not a frozen snapshot (missing {name}); run eval_run.py snapshot")
        idx = json.loads((self.root / "index.json").read_text())
        records = json.loads((self.root / "memories.json").read_text())
        raw = idx.get("condition")
        self.condition = canonical_condition(raw, warn=raw in CONDITION_ALIASES)
        if self.condition not in SNAPSHOT_CONDITIONS:
            raise ValueError(f"{self.root}: unknown snapshot condition {raw!r}")
        for r in records.values():  # legacy stores, read the same way eval_run.ask reads them
            if r.get("type") == "motivation":
                r["type"] = "rationale"
                r.setdefault("goal_ids", [])
        self.records = records
        self.clusters = {c["id"]: c for c in idx.get("clusters", [])}
        if self.condition == "no_clustering" and self.clusters:
            raise ValueError(f"{self.root}: no_clustering snapshot must not contain clusters")
        self.index = [{k: c[k] for k in ("id", "name", "description")} for c in idx.get("clusters", [])]

    @property
    def mode(self):
        return SNAPSHOT_CONDITIONS[self.condition]


def _select(call, stage, prompt, key):
    """One stateless call that must return {key: [...]}; retry once on a parse error. Returns (list|None, tries)."""
    for tries in (1, 2):
        got = _json(call(stage, prompt), key)
        if got is not None:
            return [x for x in got if isinstance(x, str)], tries
    return None, tries


def retrieve(call, snap, mode, question, budget, max_clusters=None, context_mode="ranked"):
    """`call(stage, prompt) -> text` makes one stateless model call with SYSTEM_PROMPT. Returns (records, log)."""
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    log = {"snapshot": str(snap.root), "snapshot_condition": snap.condition, "mode": mode,
           "budget_tokens": budget, "max_clusters": max_clusters, "clusters": [], "clusters_over_limit": [],
           "candidate_ids": [], "selected_ids": [], "included_ids": [], "dropped_over_budget": [],
           "context_tokens": 0, "operations": [], "retried": [], "degraded": []}
    mem = snap.records

    if mode == "clustered":
        prompt = STAGE1.format(index=json.dumps(snap.index, indent=1, ensure_ascii=False), request=question)
        got, tries = _select(call, "stage1", prompt, "clusters")
        log["operations"] += ["stage1:select_clusters"] * tries
        if tries > 1:
            log["retried"].append("stage1")
        if got is None:
            log["degraded"].append("stage1:lexical_fallback")
            got = _lexical(question, snap.index, k=max_clusters or 2)
        picked = [c for c in dict.fromkeys(got) if c in snap.clusters and c != GENERAL]
        if max_clusters is not None:
            picked, log["clusters_over_limit"] = picked[:max_clusters], picked[max_clusters:]
        log["clusters"] = picked
        cand = []
        for cid in picked + [GENERAL]:
            cand += [m for m in snap.clusters.get(cid, {}).get("memory_ids", []) if m in mem and m not in cand]
    else:
        cand = list(mem)
    log["candidate_ids"] = cand

    if cand:
        rows = [{**mem[m], "tokens": tok(mem[m])} for m in cand]
        prompt = STAGE2.format(budget=budget, candidates=json.dumps(rows, indent=1, ensure_ascii=False),
                               request=question)
        got, tries = _select(call, "stage2", prompt, "memory_ids")
        log["operations"] += ["stage2:select_memories"] * tries
        if tries > 1:
            log["retried"].append("stage2")
        if got is None:
            log["degraded"].append("stage2:candidate_order_fallback")
            got = cand
    else:
        got = []
    ranked = [m for m in dict.fromkeys(got) if m in cand]
    log["selected_ids"] = ranked

    ctx = []
    packing = ranked + ([m for m in cand if m not in ranked] if context_mode == "fill_budget" else [])
    for m in packing:  # the budget is enforced here, by code, whatever the selector returned
        if tok(ctx + [mem[m]]) <= budget:
            ctx.append(mem[m])
            log["included_ids"].append(m)
        else:
            log["dropped_over_budget"].append(m)
    log["context_tokens"] = tok(ctx) if ctx else 0
    return ctx, log
