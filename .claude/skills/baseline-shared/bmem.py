#!/usr/bin/env python3
"""Goals-only condition memory store and CLI (stdlib only).

Goal-aware personalization without rationale records. Types: goal, preference, constraint,
experience, fact. Layout under --dir:
  memories.json      compact records; evidence refs only (no excerpts)        source of truth
  index.json         goal-centered clusters {id, name, description, memory_ids, status}
  meta.json          condition, cutoff, budget, build model, batches applied, boundary acks
  build_report.json  coverage, skipped items, ambiguities, boundary flags, sizes
  views/             memory.md, build_report.md (generated; do not edit)
  archive/           parser output (batches/, refs.json, parse_report.json) plus
                     evidence.jsonl (verified excerpts), revisions.jsonl (prior versions),
                     ambiguities.jsonl (flagged messages)
A store is read-only when <dir>/FROZEN exists or MEMORY_MODE=eval; read-only stores refuse every
write and refuse to open the evidence archive.
"""
import argparse, copy, hashlib, json, os, re, sys
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = json.loads((Path(__file__).parent / "schema.json").read_text())
GENERAL = "general"
GENERAL_DESC = "General pool and cross-cutting constraints that apply across goals"
PROJECTION = tuple(SCHEMA["test_time_projection"])
REF_KEYS = ("conv", "msg", "stated_at", "role")

# Phrases that may explain why a goal matters. A heuristic for inspection, not a classifier:
# flagged text must be rewritten or acknowledged by a person before an evaluation snapshot.
PURPOSE = re.compile(
    r"\b(because|so that|so as to|in order to|motivat\w*|reasons?|why|purpose|the point (?:is|was)|"
    r"for the sake of|driven by|in the hope|hoping to|so (?:I|they|she|he|we) can|"
    r"to (?:see|test|find out|check|figure out|learn|discover) (?:if|whether)|before (?:committing|deciding))\b",
    re.I)


class MemError(Exception):
    pass


def _load(p, default):
    return json.loads(p.read_text()) if p.exists() else default


def _dump(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=1, ensure_ascii=False))
    tmp.replace(p)


def _append(p, rows):
    if rows:
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")


def _jsonl(p):
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()] if p.exists() else []


def tok(o):
    """Token estimate (~chars/4 of compact JSON), the same estimator as the goal-understanding store."""
    return -(-len(json.dumps(o, ensure_ascii=False, separators=(",", ":"))) // 4)


def sha(s):
    return hashlib.sha256(str(s).encode()).hexdigest()[:16]


def ts(s):
    try:
        d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        raise MemError(f"bad ISO date/time: {s!r}")
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def project(r):
    return {k: r.get(k) for k in PROJECTION}


class Store:
    def __init__(self, root, readonly=None):
        self.root = Path(root)
        frozen = (self.root / "FROZEN").exists() or os.environ.get("MEMORY_MODE") == "eval"
        self.readonly = frozen if readonly is None else readonly
        self.arch = self.root / "archive"
        self.mem = _load(self.root / "memories.json", {})
        self.idx = _load(self.root / "index.json", {"clusters": []})
        self.meta = _load(self.root / "meta.json", {})
        self._legacy_condition = self.meta.get("condition") == "baseline"
        if self._legacy_condition:
            print("deprecated: condition 'baseline' was read as 'goals_only'; run migrate", file=sys.stderr)
            self.meta["condition"] = "goals_only"
        self.refs = _load(self.arch / "refs.json", None)  # None = no archive (e.g. a snapshot)
        self._pending = {"revisions": [], "evidence": [], "ambiguities": []}
        self._texts = self._conv_batch = None
        self._batch = None  # batch number while `apply --batch N` runs

    # ---------- persistence ----------
    def _guard(self):
        if self.readonly:
            raise MemError("store is read-only (evaluation mode / FROZEN); writes refused")

    def init(self, cutoff=None, budget=None, build_model=None):
        self._guard()
        if (self.root / "memories.json").exists():
            raise MemError("already initialised")
        rep = _load(self.arch / "parse_report.json", None)
        if rep is None:
            raise MemError("no parsed archive: run memory-shared/parse_export.py --out DIR first")
        pc = rep.get("cutoff")
        if cutoff is None:
            cutoff = pc
        elif pc is None or ts(pc) > ts(cutoff):
            raise MemError(f"archive was parsed with cutoff {pc}; re-parse with --cutoff {cutoff} "
                           "so later messages are never stored")
        self.meta = {"condition": "goals_only", "cutoff": cutoff, "budget_tokens": budget,
                     "build_model": build_model, "created": now(), "batches_total": rep.get("batches", 0),
                     "batches_done": [], "boundary_acks": {}}
        self.idx = {"clusters": []}
        self.add_cluster("General", GENERAL_DESC, GENERAL)
        self.save()

    def save(self):
        self._guard()
        _dump(self.root / "memories.json", self.mem)
        _dump(self.root / "index.json", self.idx)
        _dump(self.root / "meta.json", self.meta)
        for name, rows in self._pending.items():
            _append(self.arch / f"{name}.jsonl", rows)
        self._pending = {k: [] for k in self._pending}
        self.render()

    def transaction(self, fn, validate=True):
        """Run fn(); if it raises or leaves the store invalid, roll back and write nothing."""
        self._guard()
        snap = copy.deepcopy((self.mem, self.idx, self.meta, self._pending))
        try:
            out = fn()
            bad = self.validate() if validate else []
            if bad:
                raise MemError("validation failed: " + "; ".join(bad[:5]))
        except Exception:
            self.mem, self.idx, self.meta, self._pending = snap
            raise
        self.save()
        return out

    # ---------- evidence ----------
    def _batches(self):
        if self._texts is None:
            self._texts, self._conv_batch = {}, {}
            for b in sorted((self.arch / "batches").glob("batch_*.json")):
                d = json.loads(b.read_text())
                for c in d["conversations"]:
                    self._conv_batch[c["id"]] = d["batch"]
                    for m in c["messages"]:
                        self._texts[f"{c['id']}/{m['id']}"] = m["text"]
        return self._texts, self._conv_batch

    def _read_limit(self):
        done = self.meta.get("batches_done") or []
        return self._batch or (max(done) if done else 0)

    def _check_ref(self, conv, msg):
        """Archive message must exist, be within the cutoff and be in a batch already read."""
        key = f"{conv}/{msg}"
        if self.refs is None:
            raise MemError("no archive refs in this store; only live evidence is accepted")
        ref = self.refs.get(key)
        if ref is None:
            raise MemError(f"evidence {key} not found in archive")
        cut = self.meta.get("cutoff")
        if cut and ts(ref["time"]) > ts(cut):
            raise MemError(f"evidence {key} is after cutoff {cut}")
        b, limit = self._batches()[1].get(conv), self._read_limit()
        if b is None or b > limit:
            raise MemError(f"evidence {key} is in batch {b}; only batches <= {limit} have been read")
        return key, ref

    def _check_evidence(self, evidence):
        if not isinstance(evidence, list) or not evidence:
            raise MemError("evidence must be a non-empty list")
        out = []
        for e in evidence:
            if not isinstance(e, dict) or not all(k in e for k in ("conv", "msg", "stated_at")):
                raise MemError(f"evidence needs conv, msg, stated_at: {e!r}")
            extra = set(e) - set(SCHEMA["evidence_fields"])
            if extra:
                raise MemError(f"evidence has unknown fields {sorted(extra)}")
            e, key = dict(e), f"{e['conv']}/{e['msg']}"
            ex = e.get("excerpt")
            if ex is not None and (not isinstance(ex, str) or len(ex) > SCHEMA["max_excerpt_chars"]):
                raise MemError(f"excerpt for {key} must be a string of at most {SCHEMA['max_excerpt_chars']} chars")
            ts(e["stated_at"])
            if str(e["conv"]).startswith("live:"):  # the user's message in the current conversation
                if e.get("role") != "user":
                    raise MemError(f"live evidence must be a user message (role='user'): {key}")
                if not ex:
                    raise MemError(f"live evidence needs the user's words as excerpt: {key}")
            else:
                key, ref = self._check_ref(e["conv"], e["msg"])
                if str(e["stated_at"])[:10] != ref["time"][:10]:
                    raise MemError(f"evidence {key} stated_at {e['stated_at']} != archive {ref['time'][:10]}")
                if ex:
                    text = self._batches()[0].get(key)
                    if text is None or " ".join(ex.split()) not in " ".join(text.split()):
                        raise MemError(f"excerpt for {key} is not in the source message")
                e["stated_at"], e["role"] = ref["time"], ref["role"]
            out.append(e)
        if not any(e["role"] == "user" for e in out):
            raise MemError("at least one evidence item must be a user message")
        return out

    def _archive_evidence(self, mid, ev):
        """Excerpts go to archive/evidence.jsonl only; the record keeps bare references."""
        for e in ev:
            self._pending["evidence"].append({"memory": mid, **e, "added_at": now()})
        return [{k: e[k] for k in REF_KEYS} for e in ev]

    # ---------- records ----------
    def _check_record(self, r):
        for k in SCHEMA["memory_required"]:
            if k not in r:
                raise MemError(f"missing field: {k}")
        if not isinstance(r["content"], str) or not r["content"].strip():
            raise MemError("content must be a non-empty string")
        if r.get("type") in SCHEMA["excluded_types"]:
            raise MemError(f"type {r['type']!r} is excluded in the goals-only condition")
        for k, allowed in (("type", "types"), ("support", "support"), ("status", "status")):
            if r.get(k) not in SCHEMA[allowed]:
                raise MemError(f"{k} must be one of {SCHEMA[allowed]}, got {r.get(k)!r}")
        if not isinstance(r.get("scope", []), list) or not all(isinstance(s, str) for s in r.get("scope", [])):
            raise MemError("scope must be a list of strings")
        vf, vu = r.get("valid_from"), r.get("valid_until")
        if vf and vu and ts(vf) > ts(vu):
            raise MemError("valid_from is after valid_until")
        if r["support"] == "inferred" and r["status"] == "active" and \
                len({e["conv"] for e in r["evidence"]}) < 2:
            raise MemError("inferred claim backed by one conversation must be status 'uncertain'")

    def _snapshot(self, mid, evidence=()):
        self._pending["revisions"].append({"id": mid, "at": now(),
                                           "evidence": [f"{e['conv']}/{e['msg']}" for e in evidence],
                                           "before": copy.deepcopy(self.mem[mid])})

    def _get(self, mid):
        if mid not in self.mem:
            raise MemError(f"unknown memory {mid}")
        return self.mem[mid]

    def _next_id(self):
        return f"m_{max([int(k[2:]) for k in self.mem] + [0]) + 1:04d}"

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
        for k, v in (("scope", []), ("status", "active"), ("valid_from", None), ("valid_until", None)):
            rec.setdefault(k, v)
        ev = self._check_evidence(rec.get("evidence"))
        rec["evidence"] = ev
        self._check_record(rec)
        mid = self._next_id()
        rec["id"] = mid
        rec["evidence"] = self._archive_evidence(mid, ev)
        rec["last_supported_at"] = max((e["stated_at"] for e in ev), key=ts)
        refs = [f"{e['conv']}/{e['msg']}" for e in ev]
        rec["revision"] = {"supersedes": list(supersedes), "superseded_by": None,
                           "conflicts_with": [], "evidence": refs if supersedes else []}
        inherited = []
        for old in supersedes:
            o = self._get(old)
            if o["status"] == "superseded":
                raise MemError(f"{old} is already superseded by {o['revision']['superseded_by']}")
            self._snapshot(old, ev)
            o["status"] = "superseded"
            o["revision"]["superseded_by"] = mid
            o["revision"]["evidence"] += refs
            inherited += [c["id"] for c in self._active() if old in c["memory_ids"] and c["id"] not in inherited]
        self.mem[mid] = rec
        for cid in clusters or inherited or [GENERAL]:
            self.assign_to_cluster(mid, cid)
        return mid

    def update_memory(self, mid, changes, evidence):
        self._guard()
        r = self._get(mid)
        if not isinstance(changes, dict) or not changes:
            raise MemError("changes must be a non-empty object")
        bad = set(changes) - set(SCHEMA["mutable_by_update"])
        if bad:
            raise MemError(f"cannot change {sorted(bad)}; mutable: {SCHEMA['mutable_by_update']}")
        if changes.get("status") == "superseded":
            raise MemError("use add_memory with supersedes to supersede a memory")
        ev = self._check_evidence(evidence)
        changes = dict(changes)
        conflicts = changes.pop("conflicts_with", None) or []
        if mid in conflicts:
            raise MemError("a memory cannot conflict with itself")
        self._snapshot(mid, ev)
        self._check_record({**r, **changes, "evidence": r["evidence"] + ev})
        r.update(changes)
        refs = self._archive_evidence(mid, ev)
        r["evidence"] += [e for e in refs if e not in r["evidence"]]
        r["last_supported_at"] = max((e["stated_at"] for e in r["evidence"]), key=ts)
        r["revision"]["evidence"] += [f"{e['conv']}/{e['msg']}" for e in ev]
        for other in conflicts:
            o = self._get(other)
            self._snapshot(other, ev)
            for a, b in ((r, other), (o, mid)):
                if b not in a["revision"]["conflicts_with"]:
                    a["revision"]["conflicts_with"].append(b)
                a["status"] = "uncertain"  # unresolved contradiction: neither side wins
        return mid

    def merge_memories(self, keep, drop):
        """Consolidate a duplicate: `drop` is superseded by `keep`; evidence and clusters carry over."""
        self._guard()
        if keep == drop:
            raise MemError("cannot merge a memory with itself")
        k, d = self._get(keep), self._get(drop)
        for x in (k, d):
            if x["status"] == "superseded":
                raise MemError(f"{x['id']} is superseded")
        self._snapshot(keep)
        self._snapshot(drop)
        k["evidence"] += [e for e in d["evidence"] if e not in k["evidence"]]
        k["last_supported_at"] = max((e["stated_at"] for e in k["evidence"]), key=ts)
        k["revision"]["supersedes"].append(drop)
        d["status"] = "superseded"
        d["revision"]["superseded_by"] = keep
        for c in self._active():
            if drop in c["memory_ids"]:
                self.assign_to_cluster(keep, c["id"])

    def flag(self, conv, msg, note):
        """Record a message whose reading is ambiguous (e.g. outcome + reason) for human inspection."""
        self._guard()
        key, _ = self._check_ref(conv, msg)
        if not isinstance(note, str) or not note.strip():
            raise MemError("flag needs a note")
        self._pending["ambiguities"].append({"ref": key, "note": note, "batch": self._batch, "at": now()})

    # ---------- clusters ----------
    def _active(self):
        return [c for c in self.idx["clusters"] if c["status"] == "active"]

    def _cluster(self, cid):
        for c in self.idx["clusters"]:
            if c["id"] == cid:
                return c
        raise MemError(f"unknown cluster {cid}")

    def _rehome(self, mids):
        """Never orphan a memory: anything left in no active cluster returns to general."""
        for m in mids:
            if not any(m in c["memory_ids"] for c in self._active()):
                self.assign_to_cluster(m, GENERAL)

    def add_cluster(self, name, description, id=None, memory_ids=()):
        self._guard()
        cid = id or "c_" + re.sub(r"[^a-z0-9]+", "_", str(name).lower()).strip("_")
        if cid != GENERAL and not re.fullmatch(r"c_[a-z0-9_]+", cid):
            raise MemError(f"cluster id must look like c_<slug>: {cid}")
        if not str(name).strip() or not str(description).strip():
            raise MemError("cluster needs a name and a membership description")
        if any(c["id"] == cid for c in self.idx["clusters"]):
            raise MemError(f"cluster {cid} exists")
        self.idx["clusters"].append({"id": cid, "name": name, "description": description,
                                     "memory_ids": [], "status": "active"})
        for m in memory_ids:
            self.assign_to_cluster(m, cid)
        return cid

    def update_cluster(self, id, **changes):
        self._guard()
        c = self._cluster(id)
        bad = set(changes) - {"name", "description", "status"}
        if bad:
            raise MemError(f"cannot change {sorted(bad)}")
        if "status" in changes:
            if changes["status"] not in SCHEMA["cluster_status"]:
                raise MemError("bad cluster status")
            if id == GENERAL and changes["status"] != "active":
                raise MemError("the general cluster cannot be retired or merged")
        c.update(changes)
        if c["status"] != "active":
            self._rehome(c["memory_ids"])

    def assign_to_cluster(self, memory_id, cluster_id):
        self._guard()
        self._get(memory_id)
        c = self._cluster(cluster_id)
        if c["status"] != "active":
            raise MemError(f"cluster {cluster_id} is {c['status']}")
        if memory_id not in c["memory_ids"]:
            c["memory_ids"].append(memory_id)

    def unassign(self, memory_id, cluster_id):
        self._guard()
        c = self._cluster(cluster_id)
        if memory_id in c["memory_ids"]:
            c["memory_ids"].remove(memory_id)
        self._rehome([memory_id])

    def merge_clusters(self, src, dst):
        self._guard()
        if src == dst:
            raise MemError("cannot merge a cluster into itself")
        if src == GENERAL:
            raise MemError("the general cluster cannot be merged away")
        s = self._cluster(src)
        if s["status"] != "active":
            raise MemError(f"cluster {src} is {s['status']}")
        for m in list(s["memory_ids"]):
            self.assign_to_cluster(m, dst)
        s["status"], s["merged_into"] = "merged", dst

    # ---------- reads (never modify) ----------
    def index(self):
        return [{"id": c["id"], "name": c["name"], "description": c["description"],
                 "memory_ids": c["memory_ids"], "n_members": len(c["memory_ids"])} for c in self._active()]

    def search_clusters(self, query, k=None):
        """All active clusters, ordered by a lexical score. The order is a convenience only:
        the model chooses clusters by purpose; this function makes no semantic judgment."""
        q = set(re.findall(r"[a-z0-9]{3,}", query.lower()))
        out = []
        for c in self.index():
            score = len(q & set(re.findall(r"[a-z0-9]{3,}", f"{c['name']} {c['description']}".lower())))
            out.append({**c, "lexical_score": score})
        out.sort(key=lambda c: -c["lexical_score"])
        return out[:k] if k else out

    def read_memories(self, ids):
        out = []
        for i in ids:
            r = copy.deepcopy(self._get(i))
            if "evidence" in r:
                r["evidence"] = [f"{e['conv']}/{e['msg']} ({str(e['stated_at'])[:10]})" for e in r["evidence"]]
            out.append(r)
        return out

    def context(self, ids, budget):
        """Assemble retrieved context in the given priority order, never exceeding `budget` tokens."""
        if not isinstance(budget, int) or budget <= 0:
            raise MemError("retrieval budget must be a positive integer (tokens)")
        ctx, included, dropped, skipped = [], [], [], []
        for i in dict.fromkeys(ids):
            r = self.mem.get(i)
            if r is None or r["status"] == "superseded":
                skipped.append(i)
                continue
            if tok(ctx + [project(r)]) <= budget:
                ctx.append(project(r))
                included.append(i)
            else:
                dropped.append(i)
        return {"context": ctx, "included": included, "dropped_over_budget": dropped,
                "skipped": skipped, "context_tokens": tok(ctx), "budget_tokens": budget}

    def evidence(self, mid):
        """Audit only (build time): the archived evidence rows, with excerpts, for one memory."""
        if self.readonly:
            raise MemError("evidence archive is not available in evaluation mode")
        self._get(mid)
        return [r for r in _jsonl(self.arch / "evidence.jsonl") if r["memory"] == mid]

    def history(self, mid):
        rows = _jsonl(self.arch / "revisions.jsonl")
        return [dict(r, rev=i + 1) for i, r in enumerate(rows) if r["id"] == mid]

    def restore(self, mid, rev):
        self._guard()
        rows = {r["rev"]: r for r in self.history(mid)}
        if rev not in rows:
            raise MemError(f"no revision {rev} for {mid}")
        self._snapshot(mid)
        self.mem[mid] = rows[rev]["before"]

    def migrate(self):
        """Persist the legacy baseline condition alias; safe to run repeatedly."""
        self._guard()
        if self._legacy_condition:
            self.meta["condition"] = "goals_only"
            self.save()
        return {"condition_renamed": self._legacy_condition}

    # ---------- goals-only boundary ----------
    def _target_text(self, target):
        oid, _, field = target.partition(":")
        if oid in self.mem and field in ("content", "scope"):
            v = self.mem[oid][field]
            return " ".join(v) if isinstance(v, list) else v
        if field in ("name", "description"):
            return self._cluster(oid)[field]
        raise MemError(f"bad target {target!r}; use <memory_id>:content|scope or <cluster_id>:name|description")

    def lint(self):
        """Purpose-clause flags in text that reaches the answering model (content, scope, cluster text)."""
        acks, out = self.meta.get("boundary_acks", {}), []
        targets = [f"{m}:{f}" for m, r in self.mem.items() if r["status"] != "superseded" for f in ("content", "scope")]
        targets += [f"{c['id']}:{f}" for c in self._active() for f in ("name", "description")]
        for t in targets:
            text = self._target_text(t)
            hit = PURPOSE.search(text or "")
            if hit:
                out.append({"target": t, "text": text, "match": hit.group(0),
                            "acknowledged": acks.get(t, {}).get("sha") == sha(text)})
        return out

    def ack(self, target, note):
        """A person confirms flagged text is not a goal-rationale explanation. Invalidated if the text changes."""
        self._guard()
        text = self._target_text(target)
        if not PURPOSE.search(text or ""):
            raise MemError(f"{target} is not flagged")
        if not note or not note.strip():
            raise MemError("ack needs a note saying why the text is not a goal-rationale explanation")
        self.meta.setdefault("boundary_acks", {})[target] = {"sha": sha(text), "note": note, "at": now()}

    # ---------- checks, sizes, views ----------
    def validate(self):
        probs = []
        cut = self.meta.get("cutoff")
        for mid, r in self.mem.items():
            extra = set(r) - set(SCHEMA["record_input_fields"]) - {"id", "last_supported_at", "revision"}
            if extra:
                probs.append(f"{mid}: unknown fields {sorted(extra)}")
            try:
                self._check_record(r)
            except MemError as e:
                probs.append(f"{mid}: {e}")
            for e in r.get("evidence", []):
                key = f"{e['conv']}/{e['msg']}"
                if "excerpt" in e:
                    probs.append(f"{mid}: excerpt stored in compact record ({key})")
                if str(e["conv"]).startswith("live:"):
                    continue
                ref = (self.refs or {}).get(key)
                if ref is None:
                    probs.append(f"{mid}: evidence {key} not in archive")
                elif str(e["stated_at"])[:10] != ref["time"][:10] or e.get("role") != ref["role"]:
                    probs.append(f"{mid}: evidence {key} does not match archive")
                elif cut and ts(ref["time"]) > ts(cut):
                    probs.append(f"{mid}: evidence {key} after cutoff")
            if not any(e.get("role") == "user" for e in r.get("evidence", [])):
                probs.append(f"{mid}: no user-message evidence")
            rv = r["revision"]
            for s in rv["supersedes"] + rv["conflicts_with"] + ([rv["superseded_by"]] if rv["superseded_by"] else []):
                if s not in self.mem:
                    probs.append(f"{mid}: revision references unknown {s}")
            if r["status"] == "superseded" and not rv["superseded_by"]:
                probs.append(f"{mid}: superseded without superseded_by")
        try:
            if self._cluster(GENERAL)["status"] != "active":
                probs.append("general cluster is not active")
        except MemError:
            probs.append("general cluster missing")
        for c in self.idx["clusters"]:
            probs += [f"cluster {c['id']}: unknown member {m}" for m in c["memory_ids"] if m not in self.mem]
        homed = {m for c in self._active() for m in c["memory_ids"]}
        probs += [f"{m}: in no active cluster" for m, r in self.mem.items()
                  if r["status"] != "superseded" and m not in homed]
        return probs

    def sizes(self):
        live = [r for r in self.mem.values() if r["status"] != "superseded"]
        compact = [project(r) for r in live]
        meta = [{k: r.get(k) for k in ("evidence", "last_supported_at", "revision")} for r in live]
        files = [self.arch / f"{n}.jsonl" for n in self._pending] + sorted((self.arch / "batches").glob("*.json"))
        arch_chars = sum(len(p.read_text()) for p in files if p.exists())
        superseded = [r for r in self.mem.values() if r["status"] == "superseded"]
        view = self.root / "views" / "memory.md"
        budget = self.meta.get("budget_tokens")
        return {"compact_memory_tokens": tok(compact),
                "index_and_metadata_tokens": tok(self.idx) + tok(meta) + tok(self.meta),
                "archive_tokens": -(-arch_chars // 4) + tok(superseded),
                "archive_bytes_on_disk": sum(p.stat().st_size for p in self.arch.rglob("*") if p.is_file())
                if self.arch.exists() else 0,
                "markdown_view_tokens": -(-len(view.read_text()) // 4) if view.exists() else 0,
                "budget_tokens": budget,
                "over_budget": bool(budget) and tok(compact) > budget,
                "note": "tokens ~ chars/4; the budget applies to compact_memory_tokens only; "
                        "the Markdown view is a rendering, not the stored memory"}

    def render(self):
        L = ["# Goals-only memory (generated from JSON; do not edit)", "",
             f"cutoff: {self.meta.get('cutoff')} · budget: {self.meta.get('budget_tokens')} tokens", ""]
        for c in self._active():
            L += [f"## {c['name']} (`{c['id']}`)", c["description"], ""]
            for m in c["memory_ids"]:
                r = self.mem[m]
                if r["status"] == "superseded":
                    continue
                span = f" [{r.get('valid_from') or '?'} → {r.get('valid_until') or '?'}]" \
                    if r.get("valid_from") or r.get("valid_until") else ""
                L.append(f"- `{m}` **{r['content']}** ({r['type']}, {r['support']}, {r['status']}){span}")
            L.append("")
        old = [r for r in self.mem.values() if r["status"] == "superseded"]
        if old:
            L += ["## Superseded (audit only; never retrieved)", ""] + \
                 [f"- `{r['id']}` {r['content']} → `{r['revision']['superseded_by']}`" for r in old]
        p = self.root / "views" / "memory.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("\n".join(L) + "\n")

    def report(self):
        """Write build_report.json and views/build_report.md."""
        self._guard()
        rep = _load(self.arch / "parse_report.json", {})
        refs = self.refs or {}
        cited = {f"{e['conv']}/{e['msg']}" for r in self.mem.values() for e in r.get("evidence", [])}
        users = {k for k, v in refs.items() if v["role"] == "user"}
        done = sorted(self.meta.get("batches_done") or [])
        total = self.meta.get("batches_total", 0)
        flags = self.lint()
        ev_rows = _jsonl(self.arch / "evidence.jsonl")
        count = lambda k: {v: sum(r[k] == v for r in self.mem.values()) for v in {r[k] for r in self.mem.values()}}
        out = {
            "condition": "goals_only", "generated": now(), "cutoff": self.meta.get("cutoff"),
            "build_model": self.meta.get("build_model"),
            "input": {k: rep.get(k) for k in ("sources", "conversations", "messages", "batches",
                                               "dropped_after_cutoff", "dropped_unknown_time", "empty_conversations")},
            "skipped": {"sources": rep.get("skipped_sources", []), "ambiguous_conversations": rep.get("ambiguous", []),
                        "excluded_branches": rep.get("excluded_branches", [])},
            "coverage": {"batches_done": done, "batches_pending": [b for b in range(1, total + 1) if b not in done],
                         "user_messages": len(users), "user_messages_cited": len(cited & users),
                         "conversations_cited": len({k.split("/")[0] for k in cited if not k.startswith("live:")})},
            "ambiguities": _jsonl(self.arch / "ambiguities.jsonl"),
            "boundary_flags": flags,
            "unacknowledged_boundary_flags": sum(not f["acknowledged"] for f in flags),
            "archived_excerpts_with_purpose_markers": sum(bool(PURPOSE.search(r.get("excerpt") or "")) for r in ev_rows),
            "records": {"by_type": count("type"), "by_status": count("status"), "by_support": count("support")},
            "clusters": [{"id": c["id"], "name": c["name"], "n": len(c["memory_ids"])} for c in self._active()],
            "sizes": self.sizes(),
            "validation": self.validate() or "ok"}
        _dump(self.root / "build_report.json", out)
        i, cov, sz = out["input"], out["coverage"], out["sizes"]
        L = ["# Goals-only build report", "",
             f"- Cutoff: {out['cutoff']} · build model: {out['build_model']}",
             f"- Input: {i['conversations']} conversations, {i['messages']} messages, {i['batches']} batches; "
             f"dropped after cutoff: {i['dropped_after_cutoff']}, unknown time: {i['dropped_unknown_time']}",
             f"- Batches done: {cov['batches_done']}; pending: {cov['batches_pending']}",
             f"- User messages cited: {cov['user_messages_cited']}/{cov['user_messages']}",
             f"- Skipped sources: {len(out['skipped']['sources'])}; ambiguous conversations: "
             f"{len(out['skipped']['ambiguous_conversations'])}; excluded branches: {len(out['skipped']['excluded_branches'])}",
             f"- Records: {out['records']['by_type']} · {out['records']['by_status']}",
             f"- Sizes (tokens): compact memory {sz['compact_memory_tokens']} / budget {sz['budget_tokens']}; "
             f"index+metadata {sz['index_and_metadata_tokens']}; archive {sz['archive_tokens']}",
             f"- Validation: {out['validation'] if out['validation'] == 'ok' else len(out['validation'])} ", "",
             "## Ambiguous messages (inspect)", ""]
        L += [f"- `{a['ref']}`: {a['note']}" for a in out["ambiguities"]] or ["- none"]
        L += ["", "## Boundary flags (purpose-clause heuristic)", ""]
        L += [f"- `{f['target']}` matched “{f['match']}”: {f['text']} "
              f"({'acknowledged' if f['acknowledged'] else 'NOT acknowledged'})" for f in flags] or ["- none"]
        p = self.root / "views" / "build_report.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("\n".join(L) + "\n")
        return out

    # ---------- batch ops ----------
    def apply(self, ops, batch=None):
        if not isinstance(ops, list):
            raise MemError("ops file must be a JSON list")

        def run():
            if batch is not None:
                done = self.meta.setdefault("batches_done", [])
                nxt = (max(done) if done else 0) + 1
                if batch != nxt:
                    raise MemError(f"batches are applied in order; next is {nxt}, got {batch}")
                if batch > self.meta.get("batches_total", 0):
                    raise MemError(f"no batch {batch}")
                self._batch = batch
            try:
                for i, o in enumerate(ops):
                    o = dict(o)
                    kind = o.pop("op", None)
                    try:
                        getattr(self, "_op_" + str(kind))(**o)
                    except (MemError, TypeError, AttributeError) as e:
                        raise MemError(f"op {i} ({kind}): {e}")
            finally:
                self._batch = None
            if batch is not None:
                self.meta["batches_done"].append(batch)
        return self.transaction(run)

    def _op_add_memory(self, **r): self.add_memory(r)
    def _op_update_memory(self, id, changes, evidence): self.update_memory(id, changes, evidence)
    def _op_merge_memories(self, keep, drop): self.merge_memories(keep, drop)
    def _op_assign(self, memory, cluster): self.assign_to_cluster(memory, cluster)
    def _op_unassign(self, memory, cluster): self.unassign(memory, cluster)
    def _op_add_cluster(self, name, description, id=None, memory_ids=()): self.add_cluster(name, description, id, memory_ids)
    def _op_update_cluster(self, id, **c): self.update_cluster(id, **c)
    def _op_merge_clusters(self, src, dst): self.merge_clusters(src, dst)
    def _op_flag(self, conv, msg, note): self.flag(conv, msg, note)


def _log(path, root, row):
    """Append to a local JSONL log that must live outside the memory directory."""
    p = Path(path).resolve()
    if Path(root).resolve() in p.parents:
        raise MemError("log must be outside the memory directory")
    _append(p, [{"at": now(), **row}])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", required=True, help="goals-only memory directory")
    ap.add_argument("--log", help="JSONL log for retrieval/update operations (outside --dir)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("init"); p.add_argument("--cutoff"); p.add_argument("--budget", type=int)
    p.add_argument("--build-model", help="model used for extraction/clustering (match the other condition)")
    p = sub.add_parser("apply"); p.add_argument("ops_file"); p.add_argument("--batch", type=int)
    p = sub.add_parser("search_clusters"); p.add_argument("query"); p.add_argument("-k", type=int)
    p = sub.add_parser("read_memories"); p.add_argument("ids", nargs="+")
    p = sub.add_parser("context"); p.add_argument("ids", nargs="*"); p.add_argument("--budget", type=int, required=True)
    p = sub.add_parser("add_memory"); p.add_argument("record_json")
    p = sub.add_parser("update_memory"); p.add_argument("id"); p.add_argument("changes_json"); p.add_argument("evidence_json")
    p = sub.add_parser("assign_to_cluster"); p.add_argument("memory_id"); p.add_argument("cluster_id")
    p = sub.add_parser("evidence"); p.add_argument("id")
    p = sub.add_parser("history"); p.add_argument("id")
    p = sub.add_parser("restore"); p.add_argument("id"); p.add_argument("rev", type=int)
    p = sub.add_parser("ack"); p.add_argument("target"); p.add_argument("--note", required=True)
    for n in ("index", "lint", "validate", "size", "render", "report", "migrate"):
        sub.add_parser(n)
    a = ap.parse_args(argv)
    s = Store(a.dir)
    try:
        if a.log and Path(a.dir).resolve() in Path(a.log).resolve().parents:
            raise MemError("log must be outside the memory directory")
        log = {}
        if a.cmd == "init":
            out = s.init(a.cutoff, a.budget, a.build_model) or "initialised"
        elif a.cmd == "apply":
            out = s.apply(json.loads(Path(a.ops_file).read_text()), a.batch) or "applied"
        elif a.cmd == "index":
            out = s.index()
        elif a.cmd == "search_clusters":
            out = s.search_clusters(a.query, a.k)
            log = {"clusters_listed": [c["id"] for c in out]}
        elif a.cmd == "read_memories":
            out = s.read_memories(a.ids)
            log = {"read": a.ids}
        elif a.cmd == "context":
            out = s.context(a.ids, a.budget)
            log = {k: out[k] for k in ("included", "dropped_over_budget", "skipped", "context_tokens", "budget_tokens")}
        elif a.cmd == "add_memory":
            out = s.transaction(lambda: s.add_memory(json.loads(a.record_json)))
            log = {"added": out}
        elif a.cmd == "update_memory":
            out = s.transaction(lambda: s.update_memory(a.id, json.loads(a.changes_json), json.loads(a.evidence_json)))
            log = {"updated": out}
        elif a.cmd == "assign_to_cluster":
            out = s.transaction(lambda: s.assign_to_cluster(a.memory_id, a.cluster_id)) or "assigned"
            log = {"assigned": [a.memory_id, a.cluster_id]}
        elif a.cmd == "evidence":
            out = s.evidence(a.id)
        elif a.cmd == "history":
            out = s.history(a.id)
        elif a.cmd == "restore":
            out = s.transaction(lambda: s.restore(a.id, a.rev)) or "restored"
            log = {"restored": [a.id, a.rev]}
        elif a.cmd == "ack":
            out = s.transaction(lambda: s.ack(a.target, a.note)) or "acknowledged"
        elif a.cmd == "lint":
            out = s.lint()
        elif a.cmd == "validate":
            out = s.validate()
            print(json.dumps(out or "ok", indent=2))
            return 1 if out else 0
        elif a.cmd == "size":
            out = s.sizes()
        elif a.cmd == "render":
            s._guard(); s.render(); out = "rendered"
        elif a.cmd == "report":
            out = s.report()
        elif a.cmd == "migrate":
            out = s.migrate()
        if a.log and log:
            _log(a.log, a.dir, {"mode": "eval" if s.readonly else "live", "cmd": a.cmd, **log})
    except MemError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
