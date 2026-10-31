#!/usr/bin/env python3
"""Memory store and CLI (stdlib only).

Source of truth: memories.json (each memory once, stable IDs) + index.json (clusters
referencing memory IDs). views/memory.md is generated. Every change to an existing memory
appends the previous version to revisions.jsonl. A store is read-only when <dir>/FROZEN
exists or MEMORY_MODE=eval; read-only stores refuse every write.
"""
import argparse, copy, json, os, re, sys
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = json.loads((Path(__file__).parent / "schema.json").read_text())
GENERAL = "general"


class MemError(Exception):
    pass


def _load(p, default):
    return json.loads(p.read_text()) if p.exists() else default


def _dump(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n")
    os.replace(tmp, p)


def ts(s):
    """Parse an ISO date/datetime to an aware UTC datetime (date-only = midnight UTC)."""
    try:
        d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        raise MemError(f"bad date: {s!r}")
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, root, readonly=None):
        self.root = Path(root)
        frozen = (self.root / "FROZEN").exists() or os.environ.get("MEMORY_MODE") == "eval"
        self.readonly = frozen if readonly is None else readonly
        self.mem = _load(self.root / "memories.json", {})
        self.idx = _load(self.root / "index.json", {"clusters": []})
        self.meta = _load(self.root / "meta.json", {})
        self._legacy_records = {mid: copy.deepcopy(r) for mid, r in self.mem.items()
                                if r.get("type") == "motivation"}
        self._legacy_condition = self.meta.get("condition") == "motivation"
        if self._legacy_records or self._legacy_condition:
            print("deprecated: legacy motivation identifiers were read as rationale/goals_rationale; run migrate", file=sys.stderr)
            for r in self.mem.values():
                if r.get("type") == "motivation":
                    r["type"] = "rationale"
                    r.setdefault("goal_ids", [])
            if self._legacy_condition:
                self.meta["condition"] = "goals_rationale"
        self.refs = _load(self.root / "archive" / "refs.json", None)  # None = no archive
        self._rev_log = []
        self._texts = None

    # ---------- persistence ----------
    def _guard(self):
        if self.readonly:
            raise MemError("store is read-only (evaluation mode / FROZEN); writes refused")

    def init(self, cutoff=None, budget=None):
        self._guard()
        if (self.root / "memories.json").exists():
            raise MemError("already initialised")
        if cutoff:
            ts(cutoff)
        self.meta = {"condition": "goals_rationale", "cutoff": cutoff, "budget_tokens": budget, "created": now()}
        self.idx = {"clusters": []}
        self.add_cluster("General pool and cross-cutting constraints that apply across goals",
                         name="General", cid=GENERAL)
        self.save()

    def save(self):
        self._guard()
        _dump(self.root / "memories.json", self.mem)
        _dump(self.root / "index.json", self.idx)
        _dump(self.root / "meta.json", self.meta)
        if self._rev_log:
            with open(self.root / "revisions.jsonl", "a") as f:
                for r in self._rev_log:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
            self._rev_log = []
        self.render()

    def transaction(self, fn):
        """Run fn(); roll back in-memory state and write nothing if it raises."""
        self._guard()
        snap = copy.deepcopy((self.mem, self.idx, self.meta, self._rev_log))
        try:
            out = fn()
        except Exception:
            self.mem, self.idx, self.meta, self._rev_log = snap
            raise
        self.save()
        return out

    # ---------- evidence ----------
    def _text(self, conv, msg):
        if self._texts is None:
            self._texts = {}
            for b in sorted((self.root / "archive" / "batches").glob("batch_*.json")):
                for c in json.loads(b.read_text())["conversations"]:
                    for m in c["messages"]:
                        self._texts[f"{c['id']}/{m['id']}"] = m["text"]
        return self._texts.get(f"{conv}/{msg}")

    def _check_evidence(self, evidence):
        if not isinstance(evidence, list) or not evidence:
            raise MemError("evidence must be a non-empty list")
        cutoff = ts(self.meta["cutoff"]) if self.meta.get("cutoff") else None
        out, has_user = [], False
        for e in evidence:
            if not isinstance(e, dict) or not all(k in e for k in ("conv", "msg", "date")):
                raise MemError(f"evidence needs conv, msg, date: {e!r}")
            e = dict(e)
            key = f"{e['conv']}/{e['msg']}"
            if str(e["conv"]).startswith("live:"):  # evidence from the current conversation
                if e.get("role") != "user":
                    raise MemError(f"live evidence must be a user message (role='user'): {key}")
                role = "user"
            else:
                if self.refs is not None:
                    ref = self.refs.get(key)
                    if ref is None:
                        raise MemError(f"evidence {key} not found in archive")
                    if str(e["date"])[:10] != ref["time"][:10]:
                        raise MemError(f"evidence {key} date {e['date']} != archive {ref['time'][:10]}")
                    when, role = ts(ref["time"]), ref["role"]
                else:
                    when, role = ts(e["date"]), e.get("role", "user")
                if cutoff and when > cutoff:
                    raise MemError(f"evidence {key} is after cutoff {self.meta['cutoff']}")
                ex = e.get("excerpt")
                if ex and self.refs is not None:
                    text = self._text(e["conv"], e["msg"])
                    if text is None or " ".join(ex.split()) not in " ".join(text.split()):
                        raise MemError(f"excerpt for {key} is not in the source message")
            ts(e["date"])
            has_user |= role == "user"
            e["role"] = role
            out.append(e)
        if not has_user:
            raise MemError("at least one evidence item must be a user message")
        return out

    # ---------- records ----------
    def _check_record(self, r):
        for k in SCHEMA["memory_required"]:
            if k not in r:
                raise MemError(f"missing field: {k}")
        if not isinstance(r["content"], str) or not r["content"].strip():
            raise MemError("content must be a non-empty string")
        for k, allowed in (("type", "types"), ("support", "support"), ("status", "status")):
            if r.get(k) not in SCHEMA[allowed]:
                raise MemError(f"{k} must be one of {SCHEMA[allowed]}, got {r.get(k)!r}")
        if not isinstance(r.get("scope", []), list) or not all(isinstance(s, str) for s in r.get("scope", [])):
            raise MemError("scope must be a list of strings")
        if r["type"] == "rationale":
            goal_ids = r.get("goal_ids", [])
            if not isinstance(goal_ids, list) or not all(isinstance(g, str) for g in goal_ids):
                raise MemError("goal_ids must be a list of goal memory IDs")
            if len(goal_ids) != len(set(goal_ids)):
                raise MemError("goal_ids must not contain duplicates")
            for goal_id in goal_ids:
                goal = self.mem.get(goal_id)
                if goal is None or goal.get("type") != "goal":
                    raise MemError(f"goal_ids references non-goal memory {goal_id!r}")
        elif "goal_ids" in r:
            raise MemError("goal_ids is allowed only on rationale records")
        vf, vu = r.get("valid_from"), r.get("valid_until")
        if vf and vu and ts(vf) > ts(vu):
            raise MemError("valid_from is after valid_until")
        if r["support"] == "inferred" and r["status"] == "active" and \
                len({e["conv"] for e in r["evidence"]}) < 2:
            raise MemError("inferred claim backed by one conversation must be status 'uncertain'")

    def _snapshot(self, mid, evidence=()):
        self._rev_log.append({"rev": None, "id": mid, "at": now(),
                              "evidence": [f"{e['conv']}/{e['msg']}" for e in evidence],
                              "before": copy.deepcopy(self.mem[mid])})

    def _get(self, mid):
        if mid not in self.mem:
            raise MemError(f"unknown memory {mid}")
        return self.mem[mid]

    def _cluster(self, cid):
        for c in self.idx["clusters"]:
            if c["id"] == cid:
                return c
        raise MemError(f"unknown cluster {cid}")

    def add_memory(self, rec):
        self._guard()
        if not isinstance(rec, dict):
            raise MemError("record must be an object")
        extra = set(rec) - set(SCHEMA["record_input_fields"])
        if extra:
            raise MemError(f"unknown record fields {sorted(extra)}; allowed: {SCHEMA['record_input_fields']}")
        rec = dict(rec)
        clusters = rec.pop("clusters", None)
        supersedes = rec.pop("supersedes", [])
        rec.setdefault("scope", [])
        rec.setdefault("status", "active")
        rec.setdefault("valid_from", None)
        rec.setdefault("valid_until", None)
        if rec.get("type") == "rationale":
            rec.setdefault("goal_ids", [])
        rec["evidence"] = self._check_evidence(rec.get("evidence"))
        self._check_record(rec)
        n = max([int(k[2:]) for k in self.mem] + [0]) + 1
        mid = f"m_{n:04d}"
        rec["id"] = mid
        rec["last_supported_at"] = max((e["date"] for e in rec["evidence"]), key=ts)
        refs = [f"{e['conv']}/{e['msg']}" for e in rec["evidence"]]
        rec["revision"] = {"supersedes": list(supersedes), "superseded_by": None,
                           "conflicts_with": [], "evidence": refs if supersedes else []}
        inherited = []
        for old in supersedes:
            o = self._get(old)
            self._snapshot(old, rec["evidence"])
            o["status"] = "superseded"
            o["revision"]["superseded_by"] = mid
            o["revision"]["evidence"] += refs
            inherited += [c["id"] for c in self.idx["clusters"] if old in c["members"]]
        self.mem[mid] = rec
        for cid in clusters or inherited or [GENERAL]:
            self.assign_to_cluster(mid, cid)
        return mid

    def update_memory(self, mid, changes, evidence):
        self._guard()
        r = self._get(mid)
        bad = set(changes) - set(SCHEMA["mutable_by_update"])
        if bad:
            raise MemError(f"cannot change {sorted(bad)}; mutable: {SCHEMA['mutable_by_update']}")
        if changes.get("status") == "superseded":
            raise MemError("use add_memory with supersedes to supersede a memory")
        ev = self._check_evidence(evidence)
        conflicts = changes.pop("conflicts_with", None) if isinstance(changes, dict) else None
        changes = dict(changes)
        self._snapshot(mid, ev)
        new = {**r, **changes}
        self._check_record(new)
        r.update(changes)
        r["evidence"] = r["evidence"] + [e for e in ev if e not in r["evidence"]]
        r["last_supported_at"] = max((e["date"] for e in r["evidence"]), key=ts)
        r["revision"]["evidence"] += [f"{e['conv']}/{e['msg']}" for e in ev]
        for other in conflicts or []:
            o = self._get(other)
            self._snapshot(other, ev)
            for a, b in ((r, other), (o, mid)):
                if b not in a["revision"]["conflicts_with"]:
                    a["revision"]["conflicts_with"].append(b)
                a["status"] = "uncertain"  # unresolved contradiction: neither side wins
        return mid

    def merge_memories(self, keep, drop):
        """Consolidate a duplicate: `drop` is superseded by `keep`, evidence and clusters are carried over."""
        self._guard()
        k, d = self._get(keep), self._get(drop)
        self._snapshot(keep)
        self._snapshot(drop)
        k["evidence"] += [e for e in d["evidence"] if e not in k["evidence"]]
        if k["type"] == d["type"] == "rationale":
            k["goal_ids"] = list(dict.fromkeys(k.get("goal_ids", []) + d.get("goal_ids", [])))
        k["last_supported_at"] = max((e["date"] for e in k["evidence"]), key=ts)
        k["revision"]["supersedes"].append(drop)
        d["status"] = "superseded"
        d["revision"]["superseded_by"] = keep
        for c in self.idx["clusters"]:
            if drop in c["members"]:
                self.assign_to_cluster(keep, c["id"])

    # ---------- clusters ----------
    def add_cluster(self, description, name, cid=None, members=()):
        self._guard()
        cid = cid or "c_" + re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
        if any(c["id"] == cid for c in self.idx["clusters"]):
            raise MemError(f"cluster {cid} exists")
        self.idx["clusters"].append({"id": cid, "name": name, "description": description,
                                     "members": [], "status": "active"})
        for m in members:
            self.assign_to_cluster(m, cid)
        return cid

    def update_cluster(self, cid, **changes):
        self._guard()
        c = self._cluster(cid)
        bad = set(changes) - {"name", "description", "status"}
        if bad:
            raise MemError(f"cannot change {sorted(bad)}")
        if "status" in changes and changes["status"] not in SCHEMA["cluster_status"]:
            raise MemError("bad cluster status")
        c.update(changes)

    def assign_to_cluster(self, mid, cid):
        self._guard()
        self._get(mid)
        c = self._cluster(cid)
        if c["status"] != "active":
            raise MemError(f"cluster {cid} is {c['status']}")
        if mid not in c["members"]:
            c["members"].append(mid)

    def unassign(self, mid, cid):
        self._guard()
        c = self._cluster(cid)
        if mid in c["members"]:
            c["members"].remove(mid)
        if not any(mid in x["members"] for x in self.idx["clusters"] if x["status"] == "active"):
            self.assign_to_cluster(mid, GENERAL)  # never orphan a memory

    def merge_clusters(self, src, dst):
        self._guard()
        s = self._cluster(src)
        for m in list(s["members"]):
            self.assign_to_cluster(m, dst)
        s["status"], s["merged_into"] = "merged", dst

    # ---------- reads (never modify) ----------
    def search_clusters(self, query, k=8):
        q = set(re.findall(r"[a-z0-9]{3,}", query.lower()))
        out = []
        for c in self.idx["clusters"]:
            if c["status"] != "active":
                continue
            text = f"{c['name']} {c['description']}".lower()
            score = len(q & set(re.findall(r"[a-z0-9]{3,}", text)))
            out.append({**c, "n_members": len(c["members"]), "score": score})
        # lexical shortlist only: the caller judges relevance from purpose and tradeoffs
        return sorted(out, key=lambda c: -c["score"])[:k]

    def read_memories(self, ids, with_evidence=False):
        out = []
        for i in ids:
            r = copy.deepcopy(self._get(i))
            if not with_evidence:
                r["evidence"] = [f"{e['conv']}/{e['msg']} ({e['date'][:10]})" for e in r["evidence"]]
            out.append(r)
        return out

    def history(self, mid):
        p = self.root / "revisions.jsonl"
        rows = [json.loads(l) for l in p.read_text().splitlines()] if p.exists() else []
        return [dict(r, rev=i + 1) for i, r in enumerate(rows) if r["id"] == mid]

    def restore(self, mid, rev):
        self._guard()
        rows = {r["rev"]: r for r in self.history(mid)}
        if rev not in rows:
            raise MemError(f"no revision {rev} for {mid}")
        self._snapshot(mid)
        self.mem[mid] = rows[rev]["before"]

    def migrate(self):
        """Persist read-time legacy aliases; safe to run repeatedly and never allowed on snapshots."""
        self._guard()
        changed = 0
        for mid, before in self._legacy_records.items():
            self._rev_log.append({"rev": None, "id": mid, "at": now(), "evidence": [], "before": before})
            self.mem[mid]["type"] = "rationale"
            self.mem[mid].setdefault("goal_ids", [])
            changed += 1
        if self._legacy_condition:
            self.meta["condition"] = "goals_rationale"
            changed += 1
        if changed:
            bad = self.validate()
            if bad:
                raise MemError("migration validation failed: " + "; ".join(bad[:5]))
            self.save()
        return {"migrated": len(self._legacy_records), "condition_renamed": self._legacy_condition}

    # ---------- checks, sizes, views ----------
    def validate(self):
        probs = []
        for mid, r in self.mem.items():
            try:
                r2 = dict(r)
                r2["evidence"] = self._check_evidence(r["evidence"])
                self._check_record(r2)
            except MemError as e:
                probs.append(f"{mid}: {e}")
            for s in r["revision"]["supersedes"] + r["revision"]["conflicts_with"]:
                if s not in self.mem:
                    probs.append(f"{mid}: revision references unknown {s}")
            if r["status"] == "superseded" and not r["revision"]["superseded_by"]:
                probs.append(f"{mid}: superseded without superseded_by")
        seen = set()
        for c in self.idx["clusters"]:
            for m in c["members"]:
                seen.add(m)
                if m not in self.mem:
                    probs.append(f"cluster {c['id']}: unknown member {m}")
        probs += [f"{m}: in no cluster" for m in self.mem if m not in seen]
        return probs

    def sizes(self):
        tok = lambda o: -(-len(json.dumps(o, ensure_ascii=False, separators=(",", ":"))) // 4)
        live = [r for r in self.mem.values() if r["status"] != "superseded"]
        compact = [{k: r.get(k) for k in ("id", "content", "type", "scope", "support", "status",
                                         "valid_from", "valid_until", "goal_ids") if k in r} for r in live]
        meta = [{k: r.get(k) for k in ("last_supported_at", "revision")} for r in live]
        ev = [r["evidence"] for r in self.mem.values()] + [r["content"] for r in self.mem.values()
                                                           if r["status"] == "superseded"]
        arch = sum(p.stat().st_size for p in (self.root / "archive").rglob("*") if p.is_file()) \
            if (self.root / "archive").exists() else 0
        rev = (self.root / "revisions.jsonl")
        budget = self.meta.get("budget_tokens")
        out = {"compact_memory_tokens": tok(compact),
               "index_and_metadata_tokens": tok(self.idx) + tok(meta),
               "evidence_and_archive_tokens": tok(ev),
               "archive_bytes_on_disk": arch + (rev.stat().st_size if rev.exists() else 0),
               "budget_tokens": budget,
               "over_budget": bool(budget) and tok(compact) > budget,
               "note": "tokens ~ chars/4; budget applies to compact_memory_tokens only"}
        return out

    def render(self):
        by = {m: r for m, r in self.mem.items()}
        L = ["# Memory (generated from JSON; do not edit)", ""]
        for c in self.idx["clusters"]:
            if c["status"] != "active":
                continue
            L += [f"## {c['name']} (`{c['id']}`)", c["description"], ""]
            for m in c["members"]:
                r = by[m]
                if r["status"] == "superseded":
                    continue
                tag = f"{r['type']}, {r['support']}, {r['status']}"
                span = f" [{r.get('valid_from') or '?'} → {r.get('valid_until') or '?'}]" \
                    if r.get("valid_from") or r.get("valid_until") else ""
                L.append(f"- `{m}` **{r['content']}** ({tag}){span}")
                if r["type"] == "rationale" and r.get("goal_ids"):
                    L.append(f"  - goals: {', '.join(f'`{g}`' for g in r['goal_ids'])}")
            L.append("")
        old = [r for r in by.values() if r["status"] == "superseded"]
        if old:
            L += ["## Superseded", ""] + [f"- `{r['id']}` {r['content']} → `{r['revision']['superseded_by']}`"
                                         for r in old]
        _dump_text(self.root / "views" / "memory.md", "\n".join(L) + "\n")

    # ---------- batch ops ----------
    def apply(self, ops):
        def run():
            for i, o in enumerate(ops):
                o = dict(o)
                kind = o.pop("op", None)
                try:
                    getattr(self, "_op_" + str(kind))(**o)
                except (MemError, TypeError, AttributeError) as e:
                    raise MemError(f"op {i} ({kind}): {e}")
            bad = self.validate()
            if bad:
                raise MemError("validation failed: " + "; ".join(bad[:5]))
        return self.transaction(run)

    def _op_add_memory(self, **r): self.add_memory(r)
    def _op_update_memory(self, id, changes, evidence): self.update_memory(id, changes, evidence)
    def _op_merge_memories(self, keep, drop): self.merge_memories(keep, drop)
    def _op_assign(self, memory, cluster): self.assign_to_cluster(memory, cluster)
    def _op_unassign(self, memory, cluster): self.unassign(memory, cluster)
    def _op_add_cluster(self, name, description, id=None, members=()): self.add_cluster(description, name, id, members)
    def _op_update_cluster(self, id, **c): self.update_cluster(id, **c)
    def _op_merge_clusters(self, src, dst): self.merge_clusters(src, dst)


def _dump_text(p, s):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(s)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dir", required=True, help="memory directory")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("init"); p.add_argument("--cutoff"); p.add_argument("--budget", type=int)
    p = sub.add_parser("apply"); p.add_argument("ops_file")
    p = sub.add_parser("search_clusters"); p.add_argument("query")
    p = sub.add_parser("read_memories"); p.add_argument("ids", nargs="+"); p.add_argument("--evidence", action="store_true")
    p = sub.add_parser("add_memory"); p.add_argument("record_json")
    p = sub.add_parser("update_memory"); p.add_argument("id"); p.add_argument("changes_json"); p.add_argument("evidence_json")
    p = sub.add_parser("assign_to_cluster"); p.add_argument("memory_id"); p.add_argument("cluster_id")
    p = sub.add_parser("history"); p.add_argument("id")
    p = sub.add_parser("restore"); p.add_argument("id"); p.add_argument("rev", type=int)
    for n in ("validate", "size", "render", "migrate"):
        sub.add_parser(n)
    a = ap.parse_args(argv)
    s = Store(a.dir)
    try:
        if a.cmd == "init":
            out = s.init(a.cutoff, a.budget) or "initialised"
        elif a.cmd == "apply":
            out = s.apply(json.loads(Path(a.ops_file).read_text())) or "applied"
        elif a.cmd == "search_clusters":
            out = s.search_clusters(a.query)
        elif a.cmd == "read_memories":
            out = s.read_memories(a.ids, a.evidence)
        elif a.cmd == "add_memory":
            out = s.transaction(lambda: s.add_memory(json.loads(a.record_json)))
        elif a.cmd == "update_memory":
            out = s.transaction(lambda: s.update_memory(a.id, json.loads(a.changes_json), json.loads(a.evidence_json)))
        elif a.cmd == "assign_to_cluster":
            out = s.transaction(lambda: s.assign_to_cluster(a.memory_id, a.cluster_id)) or "assigned"
        elif a.cmd == "history":
            out = s.history(a.id)
        elif a.cmd == "restore":
            out = s.transaction(lambda: s.restore(a.id, a.rev)) or "restored"
        elif a.cmd == "validate":
            out = s.validate()
            print(json.dumps(out or "ok", indent=2))
            return 1 if out else 0
        elif a.cmd == "size":
            out = s.sizes()
        elif a.cmd == "render":
            s._guard(); s.render(); out = "rendered"
        elif a.cmd == "migrate":
            out = s.migrate()
    except MemError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
