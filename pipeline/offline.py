"""Offline memory controls and audits. Inputs and outputs may contain private data."""
import argparse
import csv
import json
import random
import re
from pathlib import Path

from .retrieve import Snapshot, eval_run

REASONS = re.compile(r"\b(?:because|since|so that|in order to|motivated|motivation|reason|why|purpose|"
                     r"value|valued|matters? to|important to|care about|enjoy|fulfill|meaningful|"
                     r"driven by|hoping to|want to see|want to know|before committing)\b", re.I)
REPO = Path(__file__).resolve().parents[1]


def private_output(path):
    path = Path(path).expanduser().resolve()
    if path == REPO or REPO in path.parents:
        raise ValueError("report output must be outside the repository")
    if path.exists():
        raise ValueError("refusing to overwrite existing report")
    return path


def derive(source, out):
    """Derive a frozen matched A2 projection from E, preserving all surviving record bytes."""
    out = Path(out)
    if out.exists() and any(out.iterdir()):
        raise ValueError("output directory must be empty")
    clusters, records = eval_run.load_condition(source, "goals_rationale")
    removed = {mid for mid, r in records.items() if r["type"] == "rationale"}
    kept = {mid: r for mid, r in records.items() if mid not in removed}
    index = [{**c, "memory_ids": [mid for mid in c["memory_ids"] if mid in kept]}
             for c in clusters]
    index = [c for c in index if c["memory_ids"] or c["id"] == "general"]
    if set(kept) & removed or any(mid not in kept for c in index for mid in c["memory_ids"]):
        raise ValueError("derived snapshot has dangling references")
    if any(r != records[mid] for mid, r in kept.items()):
        raise ValueError("surviving records changed")
    out.mkdir(parents=True, exist_ok=True)
    (out / "memories.json").write_text(json.dumps(kept, indent=1, ensure_ascii=False))
    (out / "index.json").write_text(json.dumps({"condition": "goals_only", "clusters": index}, indent=1, ensure_ascii=False))
    (out / "FROZEN").write_text("matched goals-only projection; read-only\n")
    Snapshot(out)  # validate the same files the router will load
    return len(records), len(kept)


def audit(stores, output):
    with open(private_output(output), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["store", "record_id", "field", "matched_phrase", "text", "human_leak_label"])
        for label, path in stores:
            records = json.loads((Path(path) / "memories.json").read_text())
            for mid, rec in records.items():
                if rec.get("type") == "rationale":
                    continue
                for field in ("content", "scope"):
                    value = rec.get(field, "")
                    text = " ".join(value) if isinstance(value, list) else str(value)
                    for hit in REASONS.finditer(text):
                        w.writerow([label, mid, field, hit.group(), text, ""])


def checklist(source, output, sample, seed):
    root = Path(source)
    records = json.loads((root / "memories.json").read_text())
    evidence = {}
    archive = root / "archive" / "evidence.jsonl"
    if archive.exists():
        for line in archive.read_text().splitlines():
            row = json.loads(line)
            evidence.setdefault(row.get("memory"), []).append(row)
    others = [r for r in records.values() if r.get("type") != "rationale"]
    chosen = [r for r in records.values() if r.get("type") == "rationale"] + random.Random(seed).sample(others, min(sample, len(others)))
    refs = json.loads((root / "archive" / "refs.json").read_text()) if (root / "archive" / "refs.json").exists() else {}
    titles = {}
    for batch in (root / "archive" / "batches").glob("*.json"):
        data = json.loads(batch.read_text())
        for conv in data.get("conversations", []):
            titles[conv["id"]] = conv.get("title", conv["id"])
    with open(private_output(output), "w") as f:
        for r in chosen:
            f.write(f"\n- [ ] {r['id']} ({r['type']}): {r['content']}\n")
            for ev in r.get("evidence", []):
                ref = refs.get(f"{ev['conv']}/{ev['msg']}", {})
                f.write(f"  - {titles.get(ev['conv'], ev['conv'])}: {ev.get('excerpt', '')}\n")
            for ev in evidence.get(r["id"], []):
                f.write(f"  - {titles.get(ev['conv'], ev['conv'])}: {ev.get('excerpt', '')}\n")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    d = sub.add_parser("derive"); d.add_argument("--source", required=True); d.add_argument("--out", required=True)
    a = sub.add_parser("audit"); a.add_argument("--e", required=True); a.add_argument("--a2", required=True); a.add_argument("--out", required=True)
    c = sub.add_parser("checklist"); c.add_argument("--source", required=True); c.add_argument("--out", required=True); c.add_argument("--sample", type=int, default=20); c.add_argument("--seed", type=int, default=0)
    x = p.parse_args()
    if x.command == "derive":
        print("source and retained records:", *derive(x.source, x.out))
    elif x.command == "audit":
        audit([("E", x.e), ("A2", x.a2)], x.out)
    else:
        if x.sample < 0: p.error("sample must be nonnegative")
        checklist(x.source, x.out, x.sample, x.seed)


if __name__ == "__main__": main()
