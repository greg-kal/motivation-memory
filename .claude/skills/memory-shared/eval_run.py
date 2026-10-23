#!/usr/bin/env python3
"""Evaluation mode: frozen snapshot + isolated, tool-less model calls.

  eval_run.py snapshot --memory DIR --out SNAP   copy ONLY memories.json + index.json (excerpts stripped),
                                                 mark FROZEN, make files read-only
  eval_run.py ask --snapshot SNAP --prompt TEXT  two fresh `claude -p` calls with all tools disabled

Isolation is structural, not prompt-based: the snapshot contains no archive, revisions, batches or
other conditions' memories; the model processes run with --tools "" in an empty temp directory, so
there is nothing to read and nothing to write. Stage 1 sees only the cluster index; stage 2 sees only
the chosen clusters' memories. Use --bare (default when ANTHROPIC_API_KEY is set) to also skip
CLAUDE.md/auto-memory discovery; without it, user-level config may still load.
"""
import argparse, json, os, re, stat, subprocess, sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from mem import GENERAL, Store


def snapshot(memory, out):
    src, dst = Path(memory), Path(out)
    if dst.exists() and any(dst.iterdir()):
        sys.exit(f"{dst} is not empty")
    dst.mkdir(parents=True, exist_ok=True)
    mem = json.loads((src / "memories.json").read_text())
    for r in mem.values():
        for e in r["evidence"]:
            e.pop("excerpt", None)
    (dst / "memories.json").write_text(json.dumps(mem, indent=1, ensure_ascii=False))
    (dst / "index.json").write_text((src / "index.json").read_text())
    (dst / "FROZEN").write_text("evaluation snapshot: writes are refused\n")
    for p in dst.iterdir():
        p.chmod(stat.S_IRUSR)
    dst.chmod(stat.S_IRUSR | stat.S_IXUSR)
    return dst


def claude(prompt, model=None, bare=None):
    bare = bool(os.environ.get("ANTHROPIC_API_KEY")) if bare is None else bare
    cmd = ["claude", "-p", "--tools", "", "--no-session-persistence", "--disable-slash-commands",
           "--strict-mcp-config", "--setting-sources", ""]
    if bare:
        cmd.append("--bare")
    if model:
        cmd += ["--model", model]
    with tempfile.TemporaryDirectory() as empty:
        r = subprocess.run(cmd, input=prompt, cwd=empty, capture_output=True, text=True,
                           env={**os.environ, "MEMORY_MODE": "eval"})
    if r.returncode:
        sys.exit(f"claude failed: {r.stderr.strip()}")
    return r.stdout.strip()


def ask(snap, request, model=None, bare=None):
    s = Store(snap)  # FROZEN -> read-only
    assert s.readonly
    index = [{k: c[k] for k in ("id", "name", "description")} for c in s.idx["clusters"] if c["status"] == "active"]
    pick = claude(
        "Choose which memory clusters are relevant to the user's request, judging by the purpose and "
        "tradeoffs involved, not word overlap. Reply with JSON only: {\"clusters\": [ids]}.\n\n"
        f"<clusters>\n{json.dumps(index, indent=1)}\n</clusters>\n<request>\n{request}\n</request>", model, bare)
    m = re.search(r"\{.*\}", pick, re.S)
    ids = [c for c in (json.loads(m.group(0)).get("clusters", []) if m else []) if c in {x["id"] for x in index}]
    members = []
    for c in s.idx["clusters"]:
        if c["id"] in ids or c["id"] == GENERAL:
            members += [x for x in c["members"] if x not in members]
    mems = [{k: r[k] for k in ("id", "content", "type", "scope", "support", "status", "valid_from", "valid_until")}
            for r in s.read_memories(members) if r["status"] != "superseded"]
    answer = claude(
        "Answer the user's request using this memory of the user. Memories marked inferred or uncertain "
        "are tentative. Do not mention the memory unless it helps.\n\n"
        f"<memory>\n{json.dumps(mems, indent=1)}\n</memory>\n<request>\n{request}\n</request>", model, bare)
    return {"clusters": ids, "memory_ids": [m["id"] for m in mems], "answer": answer}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("snapshot"); p.add_argument("--memory", required=True); p.add_argument("--out", required=True)
    p = sub.add_parser("ask"); p.add_argument("--snapshot", required=True); p.add_argument("--prompt", required=True)
    p.add_argument("--model"); p.add_argument("--bare", action=argparse.BooleanOptionalAction, default=None)
    a = ap.parse_args()
    if a.cmd == "snapshot":
        print(snapshot(a.memory, a.out))
    else:
        print(json.dumps(ask(a.snapshot, a.prompt, a.model, a.bare), indent=2, ensure_ascii=False))
