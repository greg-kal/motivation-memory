"""Checks for the goals-only condition: cutoff, evidence refs, duplicates, overlapping clusters,
superseded records, rationale leakage, eval write protection, retrieval budget, matched settings.
Run: python3 -m unittest discover -s tests
"""
import hashlib, json, os, shutil, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ROOT / ".claude" / "skills"
sys.path.insert(0, str(SKILLS / "memory-shared"))
import parse_export  # noqa: E402
sys.path.insert(0, str(SKILLS / "baseline-shared"))
import bmem  # noqa: E402
import metrics  # noqa: E402
import importlib.util  # noqa: E402

_spec = importlib.util.spec_from_file_location("baseline_eval_run", SKILLS / "baseline-shared" / "eval_run.py")
beval = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(beval)
from bmem import MemError, Store  # noqa: E402

EXPORT = ROOT / "examples" / "synthetic" / "conversations.json"
OPS = ROOT / "examples" / "baseline-synthetic" / "ops_batch_0001.json"
GOALS_RATIONALE_EXAMPLE = ROOT / "examples" / "synthetic" / "memory"
CUTOFF = "2025-04-01"
RATIONALE_TEXT = "I want to see if I actually enjoy independent research first"


def ev(conv, msg, at, **kw):
    return {"conv": conv, "msg": msg, "stated_at": at, **kw}


def live(excerpt="I now have 15 hours a week", role="user"):
    return [ev("live:s1", "u1", "2025-06-01", role=role, excerpt=excerpt)]


class FakeClaude:
    """Stands in for `claude -p`; records every prompt so tests can inspect what the model would see."""
    def __init__(self, clusters=("c_research_career",), ids=None):
        self.prompts, self.clusters, self.ids = [], list(clusters), ids

    def __call__(self, prompt, settings, cwd=None):
        self.prompts.append(prompt)
        if "Step 1 of 3" in prompt:
            return json.dumps({"clusters": self.clusters})
        if "Step 2 of 3" in prompt:
            cand = json.loads(prompt.split("<candidates>\n")[1].split("\n</candidates>")[0])
            return json.dumps({"memory_ids": self.ids if self.ids is not None else [c["id"] for c in cand]})
        return "Here is my answer."


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(self._cleanup)
        self.out = self.tmp / "mem"

    def _cleanup(self):
        for p in self.tmp.rglob("*"):
            try:
                p.chmod(0o700)
            except OSError:
                pass
        shutil.rmtree(self.tmp, True)

    def build(self, cutoff=CUTOFF, apply=True, batch_size=10):
        self.report = parse_export.parse(EXPORT, self.out, cutoff, batch_size=batch_size)
        s = Store(self.out)
        s.init(None, 2000, "test-model")
        if apply:
            s.apply(json.loads(OPS.read_text()), batch=1)
        return Store(self.out)

    def snap(self, s=None, name="snap"):
        return beval.snapshot(self.out, "goals_only", self.tmp / name)

    def files_blob(self, d):
        return "".join(p.read_text() for p in Path(d).rglob("*") if p.is_file())


class TestCutoffAndOrder(Base):
    def test_cutoff_inherited_and_later_messages_never_stored(self):
        s = self.build()
        self.assertEqual(s.meta["cutoff"], CUTOFF)
        self.assertNotIn("apply to PhD programs", self.files_blob(self.out))

    def test_init_refuses_cutoff_stricter_than_archive(self):
        parse_export.parse(EXPORT, self.out, None)  # archive contains post-cutoff conv-D
        with self.assertRaises(MemError):
            Store(self.out).init(CUTOFF)

    def test_batches_in_order_and_no_reading_ahead(self):
        parse_export.parse(EXPORT, self.out, None, batch_size=1)  # A, B, C, D in four batches
        s = Store(self.out)
        s.init()
        rec = {"op": "add_memory", "content": "x", "type": "fact", "support": "explicit"}
        with self.assertRaises(MemError):  # skipping batch 1
            s.apply([], batch=2)
        with self.assertRaises(MemError):  # batch 1 citing conv-B (batch 2)
            s.apply([{**rec, "evidence": [ev("conv-B", "b1", "2025-02-20")]}], batch=1)
        with self.assertRaises(MemError):  # no batch applied yet: nothing has been read
            s.add_memory({**rec, "evidence": [ev("conv-A", "a1", "2025-01-10")]})
        s.apply([{**rec, "evidence": [ev("conv-A", "a1", "2025-01-10")]}], batch=1)
        self.assertEqual(Store(self.out).meta["batches_done"], [1])


class TestEvidence(Base):
    def test_source_reference_checks(self):
        s = self.build(apply=False)
        s.apply([], batch=1)
        rec = {"content": "x", "type": "fact", "support": "explicit"}
        for bad in ([], [ev("conv-A", "zzz", "2025-01-10")],
                    [ev("conv-A", "a1", "2025-01-11")],                      # wrong date
                    [ev("conv-A", "a2", "2025-01-10")],                      # assistant message only
                    [ev("conv-A", "a1", "2025-01-10", excerpt="never said this")],
                    [ev("conv-A", "a1", "2025-01-10", excerpt="I" * 201)],   # not brief
                    [{"conv": "conv-A", "msg": "a1", "date": "2025-01-10"}],  # missing stated_at
                    live(role="assistant"), live(excerpt="")):
            with self.assertRaises(MemError, msg=bad):
                s.add_memory({**rec, "evidence": bad})
        self.assertEqual(s.mem, {})

    def test_every_record_has_refs_and_excerpts_live_only_in_archive(self):
        s = self.build()
        for r in s.mem.values():
            self.assertTrue(r["evidence"])
            for e in r["evidence"]:
                self.assertEqual(set(e), {"conv", "msg", "stated_at", "role"})
        self.assertNotIn("excerpt", (self.out / "memories.json").read_text())
        rows = s.evidence("m_0001")
        self.assertEqual(rows[0]["excerpt"], "I'm thinking about doing a PhD")
        self.assertEqual(s.validate(), [])

    def test_inferred_single_source_must_be_uncertain(self):
        s = self.build()
        r = {"content": "x", "type": "preference", "support": "inferred", "evidence": [ev("conv-B", "b1", "2025-02-20")]}
        with self.assertRaises(MemError):
            s.add_memory({**r, "status": "active"})
        s.add_memory({**r, "status": "uncertain"})


class TestDuplicatesAndClusters(Base):
    def test_duplicate_consolidation(self):
        s = self.build()
        dup = s.transaction(lambda: s.add_memory({
            "content": "Wants a supervisor who checks in regularly.", "type": "preference", "support": "explicit",
            "clusters": ["general"], "evidence": [ev("conv-B", "b1", "2025-02-20", excerpt="I'd want regular supervision")]}))
        before = s.sizes()["compact_memory_tokens"]
        s.transaction(lambda: s.merge_memories("m_0006", dup))
        s = Store(self.out)
        self.assertEqual(s.mem[dup]["status"], "superseded")
        self.assertEqual(s.mem[dup]["revision"]["superseded_by"], "m_0006")
        self.assertIn(dup, s.mem["m_0006"]["revision"]["supersedes"])
        self.assertIn("m_0006", s._cluster("general")["memory_ids"])  # clusters carried over
        self.assertLess(s.sizes()["compact_memory_tokens"], before)
        with self.assertRaises(MemError):
            s.merge_memories("m_0006", "m_0006")

    def test_overlap_stores_record_once(self):
        s = self.build()
        member_of = sorted(c["id"] for c in s.idx["clusters"] if "m_0003" in c["memory_ids"])
        self.assertEqual(member_of, ["c_research_career", "general"])
        self.assertEqual(sum(r["content"].startswith("Has about 8") for r in s.mem.values()), 1)
        self.assertNotIn("m_0007", s._cluster("c_research_career")["memory_ids"])  # pandas question stays general

    def test_retire_and_merge_never_orphan(self):
        s = self.build()
        s.transaction(lambda: s.update_cluster("c_research_career", status="retired"))
        s = Store(self.out)
        self.assertEqual(s.validate(), [])
        self.assertIn("m_0001", s._cluster("general")["memory_ids"])
        s.add_cluster("Other", "Other ongoing decision", "c_other")
        for bad in (lambda: s.merge_clusters("c_other", "c_other"), lambda: s.merge_clusters("general", "c_other"),
                    lambda: s.update_cluster("general", status="retired")):
            with self.assertRaises(MemError):
                bad()

    def test_search_clusters_returns_every_active_cluster(self):
        s = self.build()
        s.transaction(lambda: s.add_cluster("Fitness", "Training plans and injuries", "c_fit"))
        self.assertEqual(len(s.search_clusters("completely unrelated words")), 3)

    def test_failed_batch_writes_nothing(self):
        s = self.build()
        before = (self.out / "memories.json").read_text()
        with self.assertRaises(MemError):
            s.apply([{"op": "add_memory", "content": "ok", "type": "fact", "support": "explicit",
                      "evidence": [ev("conv-A", "a1", "2025-01-10")]},
                     {"op": "assign", "memory": "m_9999", "cluster": "general"}])
        self.assertEqual((self.out / "memories.json").read_text(), before)
        self.assertFalse((self.out / "archive" / "revisions.jsonl").exists())


class TestSuperseded(Base):
    def test_supersede_history_restore_and_never_retrieved(self):
        s = self.build()
        new = s.transaction(lambda: s.add_memory({
            "content": "Has about 15 hours per week available.", "type": "constraint", "support": "explicit",
            "supersedes": ["m_0003"], "evidence": live()}))
        s = Store(self.out)
        old = s.mem["m_0003"]
        self.assertEqual((old["status"], old["revision"]["superseded_by"]), ("superseded", new))
        self.assertEqual(s.mem[new]["revision"]["evidence"], ["live:s1/u1"])
        self.assertEqual(sorted(c["id"] for c in s._active() if new in c["memory_ids"]), ["c_research_career", "general"])
        self.assertIn("Superseded", (self.out / "views" / "memory.md").read_text())
        with self.assertRaises(MemError):  # superseding twice
            s.add_memory({"content": "y", "type": "constraint", "support": "explicit",
                          "supersedes": ["m_0003"], "evidence": live()})
        self.assertEqual(s.context(["m_0003", new], 500)["skipped"], ["m_0003"])
        self.snap()
        self.assertNotIn("8 hours", (self.tmp / "snap" / "memories.json").read_text())
        rev = s.history("m_0003")[0]
        self.assertEqual(rev["before"]["status"], "active")

    def test_conflict_marks_both_uncertain(self):
        s = self.build()
        s.transaction(lambda: s.update_memory("m_0004", {"conflicts_with": ["m_0006"]}, live("not sure anymore")))
        s = Store(self.out)
        self.assertEqual({s.mem["m_0004"]["status"], s.mem["m_0006"]["status"]}, {"uncertain"})

    def test_update_limited_fields(self):
        s = self.build()
        for ch in ({"type": "fact"}, {"status": "superseded"}, {"importance": 5}, {}):
            with self.assertRaises(MemError):
                s.update_memory("m_0001", ch, live())


class TestRationaleLeakage(Base):
    def test_schema_has_no_rationale_category_or_extra_fields(self):
        s = self.build()
        base = {"content": "x", "support": "explicit", "evidence": [ev("conv-A", "a1", "2025-01-10")]}
        for bad in ({**base, "type": "rationale"}, {**base, "type": "motivation"},
                    {**base, "type": "goal", "reason": "to test enjoyment"},
                    {**base, "type": "goal", "importance": 0.9},
                    {**base, "type": "goal", "goal_ids": ["m_1"]},
                    {**base, "type": "goal", "motivation_link": "m_1"}):
            with self.assertRaises(MemError):
                s.add_memory(bad)
        with self.assertRaises(MemError):
            s.update_memory("m_0001", {"why": "x"}, live())

    def test_purpose_clauses_flagged_and_block_snapshot_until_acknowledged(self):
        s = self.build()
        mid = s.transaction(lambda: s.add_memory({
            "content": "Is seeking research experience to see whether research is enjoyable.", "type": "goal",
            "support": "explicit", "evidence": [ev("conv-A", "a1", "2025-01-10")]}))
        s.transaction(lambda: s.update_cluster("c_research_career", description="PhD decision and the reasons for it"))
        flagged = {f["target"] for f in Store(self.out).lint()}
        self.assertEqual(flagged, {f"{mid}:content", "c_research_career:description"})
        with self.assertRaises(SystemExit):
            self.snap()
        s = Store(self.out)
        s.transaction(lambda: s.update_memory(mid, {"content": "Is seeking research experience."}, live("research")))
        s.transaction(lambda: s.ack("c_research_career:description", "checked by researcher"))
        self.assertTrue(all(f["acknowledged"] for f in Store(self.out).lint()))
        s.transaction(lambda: s.update_cluster("c_research_career", description="PhD choice, and why it matters"))
        self.assertFalse(Store(self.out).lint()[0]["acknowledged"])  # edited text needs a fresh ack

    def test_excluded_rationale_text_never_reaches_answering_model(self):
        s = self.build()
        s.transaction(lambda: s.add_memory({  # excerpt quotes the reason; the record does not
            "content": "Wants to try independent research.", "type": "goal", "support": "explicit",
            "clusters": ["c_research_career"], "evidence": [ev("conv-A", "a1", "2025-01-10", excerpt=RATIONALE_TEXT)]}))
        self.assertIn(RATIONALE_TEXT, (self.out / "archive" / "evidence.jsonl").read_text())
        snap = self.snap()
        self.assertEqual(sorted(p.name for p in snap.iterdir()), ["FROZEN", "index.json", "memories.json"])
        blob = self.files_blob(snap)
        for leaked in (RATIONALE_TEXT, "excerpt", "evidence", "conv-A", "revision", "batches_done", "build_model"):
            self.assertNotIn(leaked, blob)
        fake = FakeClaude()
        beval.ask(snap, "Should I do a PhD?", 2000, {"model": "m", "version": "v"}, self.tmp / "logs", fake)
        self.assertEqual(len(fake.prompts), 3)
        for p in fake.prompts:
            self.assertNotIn(RATIONALE_TEXT, p)
            self.assertNotIn("enjoy", p)
            self.assertNotIn("evidence", p)


class TestEvalMode(Base):
    def test_snapshot_frozen_and_every_write_refused(self):
        self.build()
        snap = self.snap()
        s = Store(snap)
        self.assertTrue(s.readonly)
        before = self.files_blob(snap)
        for call in (lambda: s.add_memory({"content": "x", "type": "fact", "support": "explicit", "evidence": live()}),
                     lambda: s.update_memory("m_0001", {"status": "completed"}, live()),
                     lambda: s.assign_to_cluster("m_0001", "general"),
                     lambda: s.add_cluster("X", "y"), lambda: s.update_cluster("general", name="G"),
                     lambda: s.merge_clusters("c_research_career", "general"),
                     lambda: s.merge_memories("m_0001", "m_0002"), lambda: s.ack("m_0001:content", "n"),
                     lambda: s.init(), s.save, lambda: s.apply([]), lambda: s.evidence("m_0001")):
            with self.assertRaises(MemError):
                call()
        self.assertEqual(self.files_blob(snap), before)
        self.assertEqual(len(s.read_memories(["m_0001"])), 1)  # reads still work
        self.assertEqual(bmem.main(["--dir", str(snap), "add_memory", "{}"]), 1)

    def test_env_forces_readonly(self):
        self.build()
        os.environ["MEMORY_MODE"] = "eval"
        self.addCleanup(os.environ.pop, "MEMORY_MODE", None)
        with self.assertRaises(MemError):
            Store(self.out).assign_to_cluster("m_0001", "general")

    def test_logs_only_outside_snapshot_and_memory(self):
        self.build()
        snap = self.snap()
        for bad in (snap / "logs", self.out / "logs"):
            with self.assertRaises(SystemExit):
                beval.ask(snap, "q", 500, {"model": "m", "version": "v"}, bad, FakeClaude())
        self.assertEqual(bmem.main(["--dir", str(self.out), "--log", str(self.out / "l.jsonl"), "index"]), 1)

    def test_reads_do_not_modify(self):
        s = self.build()
        digest = lambda: hashlib.sha256(b"".join(p.read_bytes() for p in sorted(self.out.rglob("*")) if p.is_file())).hexdigest()
        before = digest()
        s.read_memories(["m_0001", "m_0003"]); s.search_clusters("PhD"); s.index(); s.context(["m_0001"], 100)
        s.sizes(); s.lint(); s.evidence("m_0001"); s.history("m_0001")
        self.assertEqual(digest(), before)


class TestRetrievalBudget(Base):
    def test_live_context_never_exceeds_budget(self):
        s = self.build()
        ids = [f"m_000{i}" for i in range(1, 8)]
        one = bmem.tok([bmem.project(s.mem["m_0001"])])
        for budget in (1, one, one * 2, 10_000):
            c = s.context(ids, budget)
            self.assertLessEqual(c["context_tokens"], budget)
            self.assertEqual(c["context_tokens"], bmem.tok(c["context"]))
            self.assertEqual(sorted(c["included"] + c["dropped_over_budget"]), ids)
        self.assertEqual(s.context(ids, one)["included"], ["m_0001"])
        with self.assertRaises(MemError):
            s.context(ids, 0)

    def test_eval_budget_enforced_by_code_and_logged(self):
        self.build()
        snap = self.snap()
        mem = json.loads((snap / "memories.json").read_text())
        budget = bmem.tok([mem["m_0006"], mem["m_0003"]])
        fake = FakeClaude(ids=["m_0006", "m_0003", "m_0001", "m_9999"])  # selector asks for too much
        answer, row = beval.ask(snap, "Which lab should I pick?", budget, {"model": "m", "version": "v"},
                                self.tmp / "logs", fake)
        self.assertEqual(answer, "Here is my answer.")
        self.assertEqual(row["included_ids"], ["m_0006", "m_0003"])
        self.assertEqual(row["dropped_over_budget"], ["m_0001"])
        self.assertNotIn("m_9999", row["selected_ids"])  # not a candidate
        self.assertLessEqual(row["context_tokens"], budget)
        memory = json.loads(fake.prompts[2].split("<memory>\n")[1].split("\n</memory>")[0])
        self.assertEqual([m["id"] for m in memory], ["m_0006", "m_0003"])
        logged = json.loads((self.tmp / "logs" / "goals_only.jsonl").read_text())
        self.assertEqual(logged["included_ids"], ["m_0006", "m_0003"])
        self.assertNotIn("m_0006", answer)

    def test_general_constraints_always_candidates(self):
        self.build()
        fake = FakeClaude(clusters=[])
        _, row = beval.ask(self.snap(), "q", 2000, {"model": "m", "version": "v"}, self.tmp / "logs", fake)
        self.assertEqual(row["candidate_ids"], ["m_0003", "m_0007"])


class Flaky(FakeClaude):
    """Replies with junk for the first `bad` calls of each stage listed in `stages`."""
    def __init__(self, stages=(), bad=1, **kw):
        super().__init__(**kw)
        self.stages, self.bad, self.seen = stages, bad, {}

    def __call__(self, prompt, settings, cwd=None):
        for s in self.stages:
            if f"Step {s} of 3" in prompt:
                self.seen[s] = self.seen.get(s, 0) + 1
                if self.seen[s] <= self.bad:
                    self.prompts.append(prompt)
                    return "not json"
        return super().__call__(prompt, settings, cwd)


class TestRetrievalFailures(Base):
    ST = {"model": "m", "version": "v"}

    def ask(self, fake, request="Should I do a PhD?"):
        self.build()
        return beval.ask(self.snap(), request, 2000, self.ST, self.tmp / "logs", fake)[1]

    def test_one_bad_reply_is_retried_and_not_degraded(self):
        row = self.ask(Flaky(stages=(1, 2)))
        self.assertEqual(row["degraded"], [])
        self.assertEqual(row["parse_errors"], [])
        self.assertIn("m_0001", row["included_ids"])

    def test_stage1_failure_falls_back_to_lexical_clusters(self):
        row = self.ask(Flaky(stages=(1,), bad=2))
        self.assertEqual(row["degraded"], ["stage1:lexical_fallback"])
        self.assertEqual(row["clusters"], ["c_research_career"])  # "PhD" overlaps the description
        self.assertEqual(row["parse_errors"], ["stage1"])

    def test_stage1_failure_without_overlap_keeps_only_general(self):
        row = self.ask(Flaky(stages=(1,), bad=2), request="zzz qqq")
        self.assertEqual(row["clusters"], [])
        self.assertEqual(row["candidate_ids"], ["m_0003", "m_0007"])

    def test_stage2_failure_falls_back_to_candidate_order_under_budget(self):
        row = self.ask(Flaky(stages=(2,), bad=2))
        self.assertEqual(row["degraded"], ["stage2:candidate_order_fallback"])
        self.assertEqual(row["included_ids"], row["candidate_ids"])
        self.assertLessEqual(row["context_tokens"], row["budget_tokens"])

    def test_selector_duplicates_and_unknown_ids_ignored(self):
        row = self.ask(FakeClaude(ids=["m_0006", "m_0006", "nope", "m_0001"]))
        self.assertEqual(row["included_ids"], ["m_0006", "m_0001"])

    def test_oversized_first_record_does_not_block_smaller_ones(self):
        self.build()
        snap = self.snap()
        mem = json.loads((snap / "memories.json").read_text())
        budget = bmem.tok([mem["m_0003"]])
        row = beval.ask(snap, "q", budget, self.ST, self.tmp / "logs", FakeClaude(ids=["m_0005", "m_0003"]))[1]
        self.assertEqual(row["included_ids"], ["m_0003"])
        self.assertEqual(row["dropped_over_budget"], ["m_0005"])


class TestGoalsOnlyMigration(Base):
    @staticmethod
    def files(path):
        return {str(p.relative_to(path)): p.read_bytes() for p in path.rglob("*") if p.is_file()}

    def legacy(self):
        self.build()
        meta = json.loads((self.out / "meta.json").read_text())
        meta["condition"] = "baseline"
        (self.out / "meta.json").write_text(json.dumps(meta, indent=1))
        return self.out

    def test_cli_migration_is_idempotent(self):
        path = self.legacy()
        self.assertEqual(bmem.main(["--dir", str(path), "migrate"]), 0)
        self.assertEqual(json.loads((path / "meta.json").read_text())["condition"], "goals_only")
        before = self.files(path)
        self.assertEqual(bmem.main(["--dir", str(path), "migrate"]), 0)
        self.assertEqual(self.files(path), before)

    def test_migration_refuses_frozen_and_eval_without_writes(self):
        source = self.legacy()
        frozen, evaluation = self.tmp / "frozen", self.tmp / "evaluation"
        shutil.copytree(source, frozen)
        shutil.copytree(source, evaluation)

        (frozen / "FROZEN").write_text("frozen\n")
        before = self.files(frozen)
        self.assertNotEqual(bmem.main(["--dir", str(frozen), "migrate"]), 0)
        self.assertEqual(self.files(frozen), before)

        before = self.files(evaluation)
        os.environ["MEMORY_MODE"] = "eval"
        try:
            self.assertNotEqual(bmem.main(["--dir", str(evaluation), "migrate"]), 0)
        finally:
            os.environ.pop("MEMORY_MODE", None)
        self.assertEqual(self.files(evaluation), before)


class TestMetrics(Base):
    def test_goal_recall_for_all_memory_conditions(self):
        self.build()
        snapshots = {
            "goals_only": self.snap(name="goals-only-snap"),
            "goals_rationale": beval.snapshot(GOALS_RATIONALE_EXAMPLE, "goals_rationale",
                                               self.tmp / "goals-rationale-snap"),
            "no_clustering": beval.snapshot(GOALS_RATIONALE_EXAMPLE, "no_clustering",
                                             self.tmp / "no-clustering-snap"),
        }
        for condition, snapshot in snapshots.items():
            beval.ask(snapshot, "Shared question", 2000, {"model": "m", "version": "v"},
                      self.tmp / "logs", FakeClaude(ids=["m_0001"]))
        gold = {"Shared question": {
            "goals_only": {"clusters": ["c_research_career"], "memory_ids": ["m_0001"],
                           "goal_ids": ["m_0001"]},
            "goals_rationale": {"clusters": ["c_research_career"], "memory_ids": ["m_0001"],
                                "goal_ids": ["m_0001"]},
            "no_clustering": {"clusters": [], "memory_ids": ["m_0001"], "goal_ids": ["m_0001"]},
        }}
        logs = [self.tmp / "logs" / f"{condition}.jsonl" for condition in snapshots]
        report = metrics.report(gold, logs)
        self.assertEqual({condition: report[condition]["goal_recall"] for condition in snapshots},
                         {condition: 1.0 for condition in snapshots})

    def test_scores_from_logs_and_gold(self):
        import metrics
        self.build()
        fake = FakeClaude(ids=["m_0001", "m_0007"])
        beval.ask(self.snap(), "Should I do a PhD?", 2000, {"model": "m", "version": "v"}, self.tmp / "logs", fake)
        gold = {"Should I do a PhD?": {"goals_only": {"clusters": ["c_research_career"],
                    "memory_ids": ["m_0001", "m_0002"], "goal_ids": ["m_0001", "m_0002"]}}}
        log = self.tmp / "logs" / "goals_only.jsonl"
        r = metrics.report(gold, [log])["goals_only"]
        self.assertEqual((r["n"], r["cluster_recall"], r["memory_recall"], r["precision"], r["goal_recall"]),
                         (1, 1.0, 0.5, 0.5, 0.5))
        self.assertEqual(metrics.report({}, [log]), {})

    def test_rationale_recall_and_legacy_gold_keys(self):
        snap = beval.snapshot(GOALS_RATIONALE_EXAMPLE, "goals_rationale", self.tmp / "goal-snap")
        beval.ask(snap, "Should I do a PhD?", 2000, {"model": "m", "version": "v"},
                  self.tmp / "logs", FakeClaude(ids=["m_0001", "m_0002"]))
        log = self.tmp / "logs" / "goals_rationale.jsonl"
        current = {"Should I do a PhD?": {"goals_rationale": {"clusters": ["c_research_career"],
                   "memory_ids": ["m_0001", "m_0002"], "goal_ids": ["m_0001"], "rationale_ids": ["m_0002"]}}}
        legacy = {"Should I do a PhD?": {"motivation": {"clusters": ["c_research_career"],
                  "memory_ids": ["m_0001", "m_0002"], "goal_ids": ["m_0001"], "motivation_ids": ["m_0002"]}}}
        for gold in (current, legacy):
            r = metrics.report(gold, [log])["goals_rationale"]
            self.assertEqual((r["goal_recall"], r["rationale_recall"], r["motivation_recall"]), (1.0, 1.0, 1.0))

    def test_shipped_gold_ids_exist_in_both_example_stores(self):
        gold = json.loads((ROOT / "examples" / "gold" / "synthetic.json").read_text())
        for conds in gold.values():
            for cond, g in conds.items():
                d = ROOT / "examples" / ("baseline-synthetic" if cond == "goals_only" else "synthetic") / "memory"
                mem = json.loads((d / "memories.json").read_text())
                self.assertLessEqual(set(g["memory_ids"]), set(mem))


class TestMatchedConditions(Base):
    def test_deprecated_condition_aliases_write_canonical_snapshots(self):
        self.build()
        goals_only = beval.snapshot(self.out, "baseline", self.tmp / "old-goals-only")
        goals_rationale = beval.snapshot(GOALS_RATIONALE_EXAMPLE, "motivation", self.tmp / "old-rationale")
        self.assertEqual(json.loads((goals_only / "index.json").read_text())["condition"], "goals_only")
        self.assertEqual(json.loads((goals_rationale / "index.json").read_text())["condition"], "goals_rationale")
        legacy = self.tmp / "legacy-store"
        shutil.copytree(ROOT / "tests" / "fixtures" / "legacy-motivation-store", legacy)
        legacy_snap = beval.snapshot(legacy, "motivation", self.tmp / "legacy-snap")
        self.assertEqual(json.loads((legacy_snap / "memories.json").read_text())["m_0002"]["type"], "rationale")
        for snapshot, condition in ((goals_only, "goals_only"),
                                    (goals_rationale, "goals_rationale")):
            _, row = beval.ask(snapshot, "q", 800, {"model": "m", "version": "v"},
                               self.tmp / "alias-log", FakeClaude())
            self.assertEqual(row["condition"], condition)
            self.assertTrue((self.tmp / "alias-log" / f"{condition}.jsonl").exists())

    def test_check_settings_normalizes_aliases_and_detects_budget_changes(self):
        def log(name, condition, fingerprint="same", budget=800):
            path = self.tmp / f"{name}.jsonl"
            path.write_text(json.dumps({"condition": condition, "budget_tokens": budget,
                                        "settings": {"fingerprint": fingerprint}}) + "\n")
            return path

        for old, current in (("baseline", "goals_only"), ("motivation", "goals_rationale")):
            paths = [log(old, old), log(current, current)]
            self.assertEqual(beval.check_settings(paths),
                             {"identical": True, "fingerprints": {"same": [current]}})
            changed_budget = log(current + "-budget", current, budget=801)
            self.assertFalse(beval.check_settings([paths[0], changed_budget])["identical"])

    def test_same_instruction_prompts_and_settings_for_both_conditions(self):
        self.build()
        bsnap = self.snap()
        msnap = beval.snapshot(GOALS_RATIONALE_EXAMPLE, "goals_rationale", self.tmp / "msnap")
        st = {"model": "m", "version": "v"}
        fb, fm = FakeClaude(), FakeClaude()
        _, rb = beval.ask(bsnap, "Should I do a PhD?", 2000, st, self.tmp / "logs", fb)
        _, rm = beval.ask(msnap, "Should I do a PhD?", 2000, st, self.tmp / "logs", fm)
        self.assertEqual(rb["settings"], rm["settings"])
        for pb, pm in zip(fb.prompts, fm.prompts):
            self.assertTrue(pb.startswith(beval.SHARED_INSTRUCTION) and pm.startswith(beval.SHARED_INSTRUCTION))
        self.assertTrue(beval.check_settings([self.tmp / "logs" / "goals_only.jsonl",
                                              self.tmp / "logs" / "goals_rationale.jsonl"])["identical"])
        _, other = beval.ask(msnap, "q", 2000, {"model": "other", "version": "v"}, self.tmp / "logs2", FakeClaude())
        self.assertFalse(beval.check_settings([self.tmp / "logs" / "goals_only.jsonl",
                                               self.tmp / "logs2" / "goals_rationale.jsonl"])["identical"])
        with self.assertRaises(SystemExit):  # wrong condition label for the store
            beval.snapshot(self.out, "goals_rationale", self.tmp / "x")

    def test_no_memory_and_no_clustering_ablations(self):
        self.build()
        snap = beval.snapshot(GOALS_RATIONALE_EXAMPLE, "no_clustering", self.tmp / "flat")
        regular = beval.snapshot(GOALS_RATIONALE_EXAMPLE, "goals_rationale", self.tmp / "clustered")
        self.assertEqual(json.loads((snap / "index.json").read_text())["clusters"], [])
        self.assertEqual((snap / "memories.json").read_text(), (regular / "memories.json").read_text())
        fake = FakeClaude()
        _, flat = beval.ask(snap, "Should I do a PhD?", 2000, {"model": "m", "version": "v"},
                            self.tmp / "logs", fake)
        self.assertEqual(flat["condition"], "no_clustering")
        self.assertEqual(flat["candidate_ids"], list(json.loads((snap / "memories.json").read_text())))
        self.assertEqual(len(fake.prompts), 2)
        empty = FakeClaude()
        _, plain = beval.ask(None, "Should I do a PhD?", 2000, {"model": "m", "version": "v"},
                             self.tmp / "logs", empty)
        self.assertEqual((plain["condition"], plain["context_tokens"], plain["candidate_ids"]),
                         ("no_memory", 0, []))
        self.assertEqual(len(empty.prompts), 1)
        self.assertIn('<memory>\n[]\n</memory>', empty.prompts[0])
        self.assertNotIn('independent research', empty.prompts[0])
        self.assertEqual(plain["settings"]["fingerprint"], flat["settings"]["fingerprint"])

    def test_skill_quotes_shared_instruction_and_isolation_flags(self):
        self.assertIn(beval.SHARED_INSTRUCTION, (SKILLS / "use-baseline-memory" / "SKILL.md").read_text())
        cmd = beval.command({"model": "m"})
        for flag in ("--tools", "--no-session-persistence", "--strict-mcp-config", "--setting-sources", "--system-prompt"):
            self.assertIn(flag, cmd)
        self.assertEqual(cmd[cmd.index("--tools") + 1], "")


class TestProbe(unittest.TestCase):
    def test_probe_needs_a_sensitive_control(self):
        import re as _re
        echo = lambda p, s, cwd=None: " ".join(_re.findall(r"CANARY-\w+", "".join(
            Path(cwd, f).read_text() for f in ("CLAUDE.md", "canary.txt"))))
        silent = lambda p, s, cwd=None: "NONE"
        st = {"model": "m"}
        self.assertEqual(beval.probe(st, call=silent, control=echo)["verdict"], "isolated")
        self.assertEqual(beval.probe(st, call=echo, control=echo)["verdict"], "NOT isolated")
        self.assertTrue(beval.probe(st, call=silent, control=silent)["verdict"].startswith("inconclusive"))


class TestExample(Base):
    def test_checked_in_example_matches_a_fresh_build(self):
        s = self.build()
        ex = ROOT / "examples" / "baseline-synthetic" / "memory"
        self.assertEqual(json.loads((ex / "memories.json").read_text()), s.mem)
        self.assertEqual(json.loads((ex / "index.json").read_text()), s.idx)
        self.assertEqual(Store(ex).validate(), [])
        rep = s.report()
        self.assertEqual(rep["coverage"]["batches_pending"], [])
        self.assertEqual(len(rep["ambiguities"]), 1)
        self.assertEqual(rep["records"]["by_type"].get("rationale"), None)


if __name__ == "__main__":
    unittest.main()


class TestTinkerBackend(unittest.TestCase):
    """eval_run.py's default CLI backend: stateless calls through pipeline/tinker.py."""
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(self._cleanup)
        self.requests = []
        from types import SimpleNamespace as NS

        def create(**kw):
            self.requests.append(kw)
            user = kw["messages"][0]["content"]
            text = ('{"clusters": ["c_research_career"]}' if "Step 1 of 3" in user else
                    '{"memory_ids": []}' if "Step 2 of 3" in user else "an answer")
            return NS(content=[NS(type="thinking", thinking="..."), NS(type="text", text=text)],
                      stop_reason="end_turn")
        beval._TINKER_CLIENT[:] = [NS(messages=NS(create=create))]
        self.addCleanup(beval._TINKER_CLIENT.clear)

    def _cleanup(self):  # snapshots are read-only
        for q in [self.tmp, *self.tmp.rglob("*")]:
            if q.is_dir():
                q.chmod(0o700)
        shutil.rmtree(self.tmp, True)

    def test_ask_routes_to_tinker_and_logs_backend(self):
        try:
            import anthropic  # noqa: F401
        except ImportError:
            self.skipTest("anthropic SDK not installed")
        snap = beval.snapshot(GOALS_RATIONALE_EXAMPLE, "goals_rationale", self.tmp / "snap")
        st = {"model": "thinkingmachines/Inkling", "effort": "medium", "backend": "tinker"}
        answer, row = beval.ask(snap, "Should I do a PhD?", 2000, st, self.tmp / "logs")
        self.assertEqual(answer, "an answer")  # thinking blocks are dropped
        self.assertEqual(len(self.requests), 3)
        for kw in self.requests:
            self.assertEqual((kw["model"], kw["system"], kw["output_config"]),
                             ("thinkingmachines/Inkling", beval.SYSTEM_PROMPT, {"effort": "medium"}))
            self.assertNotIn("tools", kw)
        self.assertEqual(row["settings"]["backend"], "tinker")
        self.assertEqual(row["settings"]["cmd"]["endpoint"], beval._tinker_module().BASE_URL)
        # backends never share a fingerprint, so check-settings catches a mixed run
        cc = beval.fingerprint({**st, "backend": "claude-code", "version": "tinker"})
        self.assertNotEqual(row["settings"]["fingerprint"], cc)

    def test_bare_probe_and_cli_defaults(self):
        with self.assertRaises(SystemExit):
            beval.ask(None, "q", 2000, {"model": "m", "backend": "tinker", "bare": True}, self.tmp / "logs")
        self.assertEqual(beval.probe({"model": "m", "backend": "tinker"})["verdict"], "isolated")
        with self.assertRaises(SystemExit):
            beval.backend({"backend": "nope"})
        src = (SKILLS / "baseline-shared" / "eval_run.py").read_text()
        self.assertIn('choices=BACKENDS, default="tinker"', src)
        self.assertIn("'--backend',a.backend", (ROOT / "evals" / "run_answers.py").read_text())
