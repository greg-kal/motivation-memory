"""Summarize router JSONL logs without model calls."""
import argparse
import json
from collections import defaultdict
from pathlib import Path


def summarize(rows):
    groups = defaultdict(list)
    for row in rows:
        results = row.get("results") or [{"condition": row["condition"], "retrieval": {
            "snapshot": row.get("snapshot"), "included_ids": row.get("included_ids", []),
            "context_tokens": row.get("context_tokens", 0)},
            "flags": ["retrieval_degraded"] if row.get("degraded") else []}]
        for result in results:
            ret = result.get("retrieval") or {}
            ids = ret.get("included_ids", [])
            snap = ret.get("snapshot")
            records = json.loads((Path(snap) / "memories.json").read_text()) if snap else {}
            rationales = [records[mid] for mid in ids if mid in records and records[mid].get("type") == "rationale"]
            links = [gid in ids for r in rationales for gid in r.get("goal_ids", [])]
            groups[result["condition"]].append((ret.get("context_tokens", 0), len(ids), len(rationales),
                                                  "retrieval_degraded" in result.get("flags", []), links))
    summary = {}
    for condition, items in groups.items():
        links = [v for item in items for v in item[4]]
        summary[condition] = {"runs": len(items), "context_tokens": [x[0] for x in items],
                              "included_records": [x[1] for x in items],
                              "included_rationales": [x[2] for x in items],
                              "degraded_count": sum(x[3] for x in items),
                              "linked_goal_rate": sum(links) / len(links) if links else None,
                              "linked_goal_pairs": len(links)}
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("logs", nargs="+")
    a = p.parse_args()
    rows = [json.loads(line) for path in a.logs for line in Path(path).read_text().splitlines() if line.strip()]
    for condition, data in summarize(rows).items():
        print(condition, json.dumps(data))


if __name__ == "__main__": main()
