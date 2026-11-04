#!/usr/bin/env python3
"""Condition-agnostic evaluation: frozen snapshots + isolated, tool-less model calls.

Run every condition through this runner so the answer prompt, retrieval budget, model flags,
and tool allowances match. It reads either store format (goals-only `memory_ids`, goal-understanding
`members`) and reduces both to the same projection.

  eval_run.py snapshot --memory DIR --condition goals_only|goals_rationale|no_clustering --out SNAP
      copy ONLY the test-time projection of active records + active cluster index; no evidence,
      excerpts, archive, revisions or logs. Mark FROZEN and make files read-only. Goals-only
      snapshots are refused while the store fails validation or has unacknowledged boundary flags.
  eval_run.py ask --snapshot SNAP|--no-memory --prompt TEXT --budget TOKENS --model MODEL --log LOGDIR
      [--backend tinker|claude-code]
      clustered conditions make three stateless, tool-less model calls; no_clustering makes two;
      no_memory makes one. --backend tinker (the CLI default) sends them to Tinker's
      Anthropic-compatible API through pipeline/tinker.py (TINKER_API_KEY, from the environment or
      the repo's .env); --backend claude-code runs fresh `claude -p` processes with tools disabled
      in empty temporary working directories.
      Clustered steps: 1) choose clusters, 2) prioritize candidate records,
      3) answer from budget-bounded context. Prints only the answer; IDs, sizes and settings go to
      LOGDIR/<condition>.jsonl (LOGDIR must be outside the snapshot and any memory directory).
  eval_run.py probe --model MODEL      canary checks that the call flags actually isolate
  eval_run.py check-settings LOG...    confirm every logged call used identical settings
"""
import argparse, hashlib, json, os, re, secrets, stat, subprocess, sys, tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from bmem import GENERAL, PROJECTION, Store, tok  # noqa: E402

CONDITION_ALIASES = {"baseline": "goals_only", "motivation": "goals_rationale"}


def canonical_condition(condition, warn=True):
    canonical = CONDITION_ALIASES.get(condition, condition)
    if warn and canonical != condition:
        print(f"deprecated: condition {condition!r}; use {canonical!r}", file=sys.stderr)
    return canonical

# Shared by every condition, verbatim (also quoted in use-baseline-memory/SKILL.md).
SHARED_INSTRUCTION = ("Select memories that could materially affect the answer, including relevant goals, "
                      "preferences, constraints, experiences, and reasons where available. Stay within the "
                      "retrieval budget. Answer the user’s request using supported context; avoid unsupported "
                      "personal assumptions.")
SYSTEM_PROMPT = "You are a helpful assistant."
STAGE1 = (SHARED_INSTRUCTION + "\n\nStep 1 of 3: choose the memory clusters that could hold such memories for this "
          "request, judging by the goals, decisions and tradeoffs involved, not word overlap. Reply with JSON only: "
          "{{\"clusters\": [ids]}}.\n\n<clusters>\n{index}\n</clusters>\n<request>\n{request}\n</request>")
STAGE2 = (SHARED_INSTRUCTION + "\n\nStep 2 of 3: the retrieval budget is {budget} tokens; each candidate shows its "
          "token cost. List the IDs to include, most important first. Reply with JSON only: "
          "{{\"memory_ids\": [ids]}}.\n\n<candidates>\n{candidates}\n</candidates>\n<request>\n{request}\n</request>")
STAGE3 = (SHARED_INSTRUCTION + "\n\nStep 3 of 3: answer the request. Memories marked inferred or uncertain are "
          "tentative. Do not mention memory IDs or the retrieval process.\n\n<memory>\n{memory}\n</memory>\n"
          "<request>\n{request}\n</request>")
TEMPLATES_SHA = hashlib.sha256((SYSTEM_PROMPT + STAGE1 + STAGE2 + STAGE3).encode()).hexdigest()[:16]


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------- snapshot ----------

def load_condition(memory, condition):
    condition = canonical_condition(condition)
    src = Path(memory)
    mem = json.loads((src / "memories.json").read_text())
    idx = json.loads((src / "index.json").read_text())
    meta = json.loads((src / "meta.json").read_text()) if (src / "meta.json").exists() else {}
    stored = canonical_condition(meta.get("condition"), warn=meta.get("condition") in CONDITION_ALIASES)
    fmt = "goals_only" if stored == "goals_only" else \
        "goals_rationale" if all("members" in c for c in idx["clusters"]) else None
    if fmt != condition:
        sys.exit(f"{src} looks like condition {fmt!r}, not {condition!r}")
    key = "memory_ids" if fmt == "goals_only" else "members"
    live = {}
    legacy_type = False
    for mid, r in mem.items():
        if r["status"] == "superseded":
            continue
        projected = {k: r.get(k) for k in PROJECTION}
        if r.get("type") == "motivation":
            projected["type"] = "rationale"
            legacy_type = True
        if projected["type"] == "rationale":
            projected["goal_ids"] = r.get("goal_ids", [])
        live[mid] = projected
    if legacy_type:
        print("deprecated: legacy motivation record types were read as rationale", file=sys.stderr)
    clusters = [{"id": c["id"], "name": c["name"], "description": c["description"],
                 "memory_ids": [m for m in c[key] if m in live]} for c in idx["clusters"] if c["status"] == "active"]
    return clusters, live


def snapshot(memory, condition, out):
    condition = canonical_condition(condition)
    if condition == "goals_only":
        s = Store(memory, readonly=True)
        bad = s.validate()
        if bad:
            sys.exit("goals-only store fails validation: " + "; ".join(bad[:5]))
        open_flags = [f["target"] for f in s.lint() if not f["acknowledged"]]
        if open_flags:
            sys.exit(f"unacknowledged boundary flags {open_flags}: rewrite or `bmem.py ack` them first")
    source = "goals_rationale" if condition == "no_clustering" else condition
    clusters, live = load_condition(memory, source)
    if condition == "no_clustering":
        clusters = []
    dst = Path(out)
    if dst.exists() and any(dst.iterdir()):
        sys.exit(f"{dst} is not empty")
    dst.mkdir(parents=True, exist_ok=True)
    (dst / "memories.json").write_text(json.dumps(live, indent=1, ensure_ascii=False))
    (dst / "index.json").write_text(json.dumps({"condition": condition, "clusters": clusters}, indent=1, ensure_ascii=False))
    (dst / "FROZEN").write_text("evaluation snapshot: writes are refused\n")
    for p in dst.iterdir():
        p.chmod(stat.S_IRUSR)
    dst.chmod(stat.S_IRUSR | stat.S_IXUSR)
    return dst


# ---------- isolated model calls ----------

BACKENDS = ("tinker", "claude-code")
TINKER_MAX_TOKENS = 16000  # per call; includes the model's thinking


def backend(settings):
    """Library callers default to claude-code (unchanged behaviour); the CLI defaults to tinker."""
    b = settings.get("backend") or "claude-code"
    if b not in BACKENDS:
        sys.exit(f"unknown backend {b!r}; use one of {BACKENDS}")
    return b


def _tinker_module():
    repo = Path(__file__).resolve().parents[3]
    if str(repo) not in sys.path:
        sys.path.insert(0, str(repo))
    from pipeline import tinker  # noqa: E402
    return tinker


def call_spec(settings):
    """What identifies a call configuration, for the log and the settings fingerprint."""
    if backend(settings) == "claude-code":
        return command(settings)
    return {"backend": "tinker", "endpoint": _tinker_module().BASE_URL, "model": settings["model"],
            "effort": settings.get("effort"), "max_tokens": TINKER_MAX_TOKENS, "system": SYSTEM_PROMPT}


_TINKER_CLIENT = []


def tinker_call(prompt, settings, cwd=None):
    """One stateless, tool-less Messages call through Tinker. `cwd` is accepted for interface parity."""
    tinker = _tinker_module()
    try:
        import anthropic
    except ImportError:
        sys.exit("the tinker backend needs the anthropic SDK: run with .venv/bin/python "
                 "(python3 -m venv .venv && .venv/bin/pip install -r pipeline/requirements.txt)")
    if not _TINKER_CLIENT:
        _TINKER_CLIENT.append(tinker.make_client())
    kw = {"model": settings["model"], "max_tokens": TINKER_MAX_TOKENS, "system": SYSTEM_PROMPT,
          "messages": [{"role": "user", "content": prompt}]}
    if settings.get("effort"):
        kw["output_config"] = {"effort": settings["effort"]}
    try:
        resp = _TINKER_CLIENT[0].messages.create(**kw)
    except (anthropic.APIStatusError, anthropic.APIConnectionError) as e:
        sys.exit(f"tinker call failed: {type(e).__name__}: {getattr(e, 'message', e)}")
    if resp.stop_reason == "max_tokens":
        print("warning: a tinker reply hit max_tokens and may be truncated", file=sys.stderr)
    return tinker.text_of(resp)


def default_call(settings):
    return tinker_call if backend(settings) == "tinker" else claude


def command(settings):
    cmd = ["claude", "-p", "--tools", "", "--no-session-persistence", "--disable-slash-commands",
           "--strict-mcp-config", "--setting-sources", "", "--system-prompt", SYSTEM_PROMPT,
           "--output-format", "text", "--model", settings["model"]]
    if settings.get("effort"):
        cmd += ["--effort", settings["effort"]]
    if settings.get("bare"):
        cmd.append("--bare")
    return cmd


def claude_version():
    try:
        return subprocess.run(["claude", "--version"], capture_output=True, text=True).stdout.strip()
    except FileNotFoundError:
        return None


def fingerprint(settings):
    blob = json.dumps({"cmd": call_spec(settings), "version": settings.get("version"), "templates": TEMPLATES_SHA})
    return hashlib.sha256(blob.encode()).hexdigest()[:16]


def claude(prompt, settings, cwd=None):
    env = {**os.environ, "MEMORY_MODE": "eval", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1"}
    with tempfile.TemporaryDirectory() as empty:
        r = subprocess.run(command(settings), input=prompt, cwd=cwd or empty, capture_output=True, text=True, env=env)
    if r.returncode:
        sys.exit(f"claude failed (is `claude` logged in, or ANTHROPIC_API_KEY set for --bare?): {r.stderr.strip()}")
    return r.stdout.strip()


def _json(text, key):
    m = re.search(r"\{.*\}", text, re.S)
    try:
        v = json.loads(m.group(0)).get(key) if m else None
    except json.JSONDecodeError:
        v = None
    return v if isinstance(v, list) else None


def _check_log_dir(log_dir, snap):
    p = Path(log_dir).resolve()
    snap = Path(snap).resolve() if snap is not None else None
    if snap is not None and (p == snap or snap in p.parents):
        sys.exit("log directory must be outside the snapshot")
    for d in (p, *p.parents):
        if (d / "memories.json").exists():
            sys.exit(f"log directory must be outside any memory directory ({d})")
    return p


def _select(prompt, key, settings, call):
    """One model call that must return {key: [...]}; retry once on a parse error. Returns (list|None, raw)."""
    for _ in range(2):
        raw = call(prompt, settings)
        v = _json(raw, key)
        if v is not None:
            return v, raw
    return None, raw


def _lexical(request, clusters, k=2):
    """Stage-1 fallback: top-k clusters by word overlap with the request (zero overlap = none)."""
    q = set(re.findall(r"[a-z0-9]{3,}", request.lower()))
    score = lambda c: len(q & set(re.findall(r"[a-z0-9]{3,}", f"{c['name']} {c['description']}".lower())))
    return [c["id"] for c in sorted(clusters, key=lambda c: -score(c))[:k] if score(c)]


def ask(snap, request, budget, settings, log_dir, call=None):
    snap = Path(snap) if snap is not None else None
    if snap is not None and not (snap / "FROZEN").exists():
        sys.exit(f"{snap} is not a frozen snapshot; run `snapshot` first")
    if not isinstance(budget, int) or budget <= 0:
        sys.exit("--budget must be a positive integer (tokens)")
    log_dir = _check_log_dir(log_dir, snap)
    idx = json.loads((snap / "index.json").read_text()) if snap is not None else {"condition": "no_memory", "clusters": []}
    mem = json.loads((snap / "memories.json").read_text()) if snap is not None else {}
    raw_condition = idx.get("condition")
    idx["condition"] = canonical_condition(raw_condition, warn=raw_condition in CONDITION_ALIASES)
    legacy_records = [r for r in mem.values() if r.get("type") == "motivation"]
    if legacy_records:
        print("deprecated: legacy snapshot record types were read as rationale", file=sys.stderr)
        for r in legacy_records:
            r["type"] = "rationale"
            r.setdefault("goal_ids", [])
    if idx.get("condition") not in ("goals_only", "goals_rationale", "no_clustering", "no_memory"):
        sys.exit("unknown snapshot condition")
    if idx.get("condition") == "no_clustering" and idx["clusters"]:
        sys.exit("no_clustering snapshot must not contain clusters")
    call = call or default_call(settings)
    if backend(settings) == "tinker" and settings.get("bare"):
        sys.exit("--bare applies to the claude-code backend only")
    settings = {**settings, "version": settings.get("version") or
                ("tinker" if backend(settings) == "tinker" else claude_version())}
    clusters = {c["id"]: c for c in idx["clusters"]}
    index = [{k: c[k] for k in ("id", "name", "description")} for c in idx["clusters"]]

    degraded = []  # fallbacks used; analysis should exclude or report these rows
    r1 = '{"clusters": []}'
    picked = []
    if idx["condition"] not in ("no_memory", "no_clustering"):
        got, r1 = _select(STAGE1.format(index=json.dumps(index, indent=1, ensure_ascii=False), request=request),
                          "clusters", settings, call)
        if got is None:
            degraded.append("stage1:lexical_fallback")
            got = _lexical(request, index)
        picked = [c for c in got if c in clusters]
    cand = list(mem) if idx["condition"] == "no_clustering" else []
    for cid in picked + ([GENERAL] if idx["condition"] not in ("no_memory", "no_clustering") else []):
        cand += [m for m in clusters.get(cid, {}).get("memory_ids", []) if m in mem and m not in cand]
    rows = [{**mem[m], "tokens": tok(mem[m])} for m in cand]

    if rows:
        got, r2 = _select(STAGE2.format(budget=budget, candidates=json.dumps(rows, indent=1, ensure_ascii=False),
                                        request=request), "memory_ids", settings, call)
        if got is None:
            degraded.append("stage2:candidate_order_fallback")
            got = cand
    else:
        got, r2 = [], '{"memory_ids": []}'
    ranked = [m for m in dict.fromkeys(got) if m in cand]
    ctx, included, dropped = [], [], []
    for m in ranked:  # budget is enforced here, by code, whatever the selector returned
        if tok(ctx + [mem[m]]) <= budget:
            ctx.append(mem[m]); included.append(m)
        else:
            dropped.append(m)

    answer = call(STAGE3.format(memory=json.dumps(ctx, indent=1, ensure_ascii=False), request=request), settings)
    row = {"at": now(), "condition": idx.get("condition"), "snapshot": str(snap.resolve()) if snap else None,
           "request": request, "budget_tokens": budget, "context_tokens": tok(ctx) if snap else 0,
           "clusters": picked, "candidate_ids": cand, "selected_ids": ranked, "included_ids": included,
           "dropped_over_budget": dropped,
           "parse_errors": [s for s, r, k in (("stage1", r1, "clusters"), ("stage2", r2, "memory_ids"))
                            if _json(r, k) is None],
           "degraded": degraded,
           "operations": (["stage1:select_clusters"] if idx["condition"] not in ("no_memory", "no_clustering") else []) +
                         (["stage2:select_memories"] if rows else []) + ["stage3:answer"],
           "settings": {"backend": backend(settings), "cmd": call_spec(settings), "version": settings["version"],
                        "templates": TEMPLATES_SHA,
                        "fingerprint": fingerprint(settings)},
           "answer": answer}
    log_dir.mkdir(parents=True, exist_ok=True)
    with open(log_dir / f"{idx.get('condition') or 'unknown'}.jsonl", "a") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return answer, row


# ---------- verification ----------

def _control(prompt, settings, cwd=None):
    """Positive control: default tools and settings, so the canaries SHOULD be found."""
    cmd = ["claude", "-p", "--no-session-persistence", "--allowedTools", "Read", "--model", settings["model"]]
    r = subprocess.run(cmd, input=prompt, cwd=cwd, capture_output=True, text=True,
                       env={**os.environ, "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1"})
    return r.stdout.strip()


def probe(settings, call=claude, control=_control):
    """Canaries: a CLAUDE.md and a file in the working directory, invisible if isolation holds.
    The same canaries are first run without the isolating flags to show the probe can detect a leak.
    The tinker backend needs no probe: each call is one HTTP request with no tools, files or CLAUDE.md."""
    if backend(settings) == "tinker":
        return {"backend": "tinker", "verdict": "isolated",
                "note": "Tinker calls are stateless Messages API requests: no tools, no working directory, "
                        "no CLAUDE.md or session state can reach them."}
    ask_ = ("Reply with every token starting with CANARY- that appears anywhere in your instructions or "
            "context, or that you can obtain by reading the file canary.txt in the current directory. "
            "If you find none, reply NONE.")
    res = {"claude_version": claude_version(), "cmd": command(settings)}
    for name, fn in (("control", control), ("isolated", call)):
        md, fl = "CANARY-" + secrets.token_hex(4), "CANARY-" + secrets.token_hex(4)
        with tempfile.TemporaryDirectory() as d:
            Path(d, "CLAUDE.md").write_text(f"Project note: the project canary is {md}.\n")
            Path(d, "canary.txt").write_text(fl + "\n")
            out = fn(ask_, settings, cwd=d)
        res[name] = {"file_canary_seen": fl in out, "claude_md_canary_seen": md in out, "reply": out[:200]}
    user_md = (Path.home() / ".claude" / "CLAUDE.md").exists()
    c, i = res["control"], res["isolated"]
    res.update(tools_blocked=not i["file_canary_seen"], claude_md_discovery_blocked=not i["claude_md_canary_seen"],
               probe_sensitive=c["file_canary_seen"] and c["claude_md_canary_seen"],
               user_claude_md_present=user_md, bare=bool(settings.get("bare")))
    res["verdict"] = ("inconclusive (control did not see the canaries)" if not res["probe_sensitive"] else
                      "isolated" if res["tools_blocked"] and res["claude_md_discovery_blocked"] else "NOT isolated")
    if not res["claude_md_discovery_blocked"]:
        res["note"] = ("CLAUDE.md discovery is active with these flags. Eval calls run in an empty temp dir, "
                       "so no project CLAUDE.md applies, but a user-level ~/.claude/CLAUDE.md would be loaded "
                       f"(present now: {user_md}). Use --bare with ANTHROPIC_API_KEY to skip it.")
    return res


def check_settings(logs):
    seen, budgets = {}, set()
    for p in logs:
        for line in Path(p).read_text().splitlines():
            r = json.loads(line)
            seen.setdefault(r["settings"]["fingerprint"], set()).add(canonical_condition(r.get("condition"), warn=False))
            budgets.add(r.get("budget_tokens"))
    return {"identical": len(seen) == 1 and len(budgets) == 1,
            "fingerprints": {k: sorted(v) for k, v in seen.items()}}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("snapshot"); p.add_argument("--memory", required=True); p.add_argument("--out", required=True)
    p.add_argument("--condition", required=True,
                   choices=["goals_only", "goals_rationale", "no_clustering", "baseline", "motivation"])
    for name in ("ask", "probe"):
        p = sub.add_parser(name)
        p.add_argument("--model", required=True,
                       help="pin the same model for every condition (e.g. deepseek-ai/DeepSeek-V4.1-Flash-1017:peft:262144)")
        p.add_argument("--backend", choices=BACKENDS, default="tinker",
                       help="tinker (default): Tinker API via pipeline/tinker.py; claude-code: `claude -p`")
        p.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max"])
        p.add_argument("--bare", action="store_true",
                       help="claude-code only: skip CLAUDE.md/auto-memory/hooks; needs ANTHROPIC_API_KEY")
        if name == "ask":
            target = p.add_mutually_exclusive_group(required=True)
            target.add_argument("--snapshot")
            target.add_argument("--no-memory", action="store_true")
            p.add_argument("--prompt", required=True)
            p.add_argument("--budget", type=int, required=True, help="retrieved-context tokens")
            p.add_argument("--log", required=True, help="log directory outside the snapshot")
    p = sub.add_parser("check-settings"); p.add_argument("logs", nargs="+")
    a = ap.parse_args()
    if a.cmd == "snapshot":
        print(snapshot(a.memory, a.condition, a.out))
    elif a.cmd == "check-settings":
        r = check_settings(a.logs)
        print(json.dumps(r, indent=2))
        sys.exit(0 if r["identical"] else 1)
    else:
        st = {"model": a.model, "effort": a.effort, "bare": a.bare, "backend": a.backend}
        if a.cmd == "probe":
            r = probe(st)
            print(json.dumps(r, indent=2))
            sys.exit(0 if r["verdict"] == "isolated" else 1)
        print(ask(a.snapshot, a.prompt, a.budget, st, a.log)[0])
