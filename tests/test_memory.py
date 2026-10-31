"""Checks for cutoff, evidence refs, overlapping clusters, updates, eval write protection.
Run: python3 -m unittest discover -s tests
"""
import hashlib, json, os, shutil, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHARED = ROOT / ".claude" / "skills" / "memory-shared"
sys.path.insert(0, str(SHARED))
import eval_run, parse_export  # noqa: E402
from mem import MemError, Store, main as memory_main  # noqa: E402

EXPORT = ROOT / "examples" / "synthetic" / "conversations.json"
OPS = ROOT / "examples" / "synthetic" / "ops.json"
CUTOFF = "2025-04-01"


def ev(conv, msg, date, **kw):
    return {"conv": conv, "msg": msg, "date": date, **kw}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.out = self.tmp / "mem"

    def build(self, cutoff=CUTOFF, apply=True):
        self.report = parse_export.parse(EXPORT, self.out, cutoff)
        s = Store(self.out)
        s.init(cutoff)
        if apply:
            s.apply(json.loads(OPS.read_text()))
        return Store(self.out)


class TestParse(Base):
    def test_cutoff_removes_later_messages_everywhere(self):
        self.build()
        blob = "".join(p.read_text() for p in (self.out / "archive").rglob("*.json"))
        self.assertNotIn("apply to PhD programs", blob)  # conv-D is after the cutoff
        self.assertEqual(self.report["dropped_after_cutoff"], 2)
        self.assertIn("apply to PhD programs", parse_export.parse(EXPORT, self.tmp / "all") and
                      "".join(p.read_text() for p in (self.tmp / "all" / "archive").rglob("batch_*.json")))

    def test_branches_selected_path_and_ambiguity_reported(self):
        self.build()
        batch = json.loads((self.out / "archive/batches/batch_0001.json").read_text())
        text = json.dumps(batch)
        self.assertNotIn("short literature review", text)  # excluded regenerated branch
        self.assertEqual(self.report["excluded_branches"][0]["excluded"], ["a2b"])
        self.assertEqual(self.report["ambiguous"][0]["conv"], "conv-E")
        self.assertNotIn("Plan my", text)  # ambiguous conversation skipped, not merged


class TestClaudeExport(Base):
    def write(self):
        d = self.tmp / "claude"
        (d / "design_chats").mkdir(parents=True)
        (d / "memories").mkdir()
        (d / "light_metadata-000").mkdir()

        def m(u, parent, sender, text, t, blocks=None, att=()):
            return {"uuid": u, "parent_message_uuid": parent, "sender": sender, "text": text, "created_at": t,
                    "content": blocks or [{"type": "text", "text": text}],
                    "attachments": [{"file_name": f, "extracted_content": "SECRET BODY"} for f in att]}
        root = "00000000-0000-4000-8000-000000000000"
        lin = {"uuid": "k1", "name": "linear", "created_at": "2025-01-10T10:00:00Z", "chat_messages": [
            m("k1a", root, "human", "I want a PhD.", "2025-01-10T10:00:00Z", att=["cv.pdf"]),
            m("k1b", "k1a", "assistant", "", "2025-01-10T10:00:05Z",
              [{"type": "thinking", "thinking": "PRIVATE"}, {"type": "tool_use", "name": "x"},
               {"type": "text", "text": "Sure."}])]}
        br = {"uuid": "k2", "name": "branched", "created_at": "2025-01-11T10:00:00Z", "chat_messages": [
            m("k2a", root, "human", "Plan v1", "2025-01-11T10:00:00Z"),
            m("k2b", root, "human", "Plan v2", "2025-01-11T10:05:00Z"),
            m("k2c", "k2b", "assistant", "ok", "2025-01-11T10:05:05Z")]}
        (d / "conversations.json").write_text(json.dumps([lin, br]))
        (d / "design_chats" / "x.json").write_text(json.dumps({"uuid": "d1", "title": "t", "created_at": "2025-01-12T00:00:00Z",
            "messages": [{"id": "dm1", "role": "user", "content": "Make it blue", "timestamp": "2025-01-12T00:00:01Z"}]}))
        (d / "memories" / "m.json").write_text(json.dumps({"conversations_memory": "ASSISTANT NOTE"}))
        (d / "light_metadata-000" / "users.json").write_text(json.dumps([{"email_address": "pii@example.com"}]))
        return d

    def test_claude_export_formats_skips_and_branch_policy(self):
        d = self.write()
        r = parse_export.parse(d, self.out)
        self.assertEqual({s["format"] for s in r["sources"]}, {"claude", "claude_design"})
        self.assertEqual([a["conv"] for a in r["ambiguous"]], ["k2"])  # no selected path recorded
        self.assertEqual({s["path"].rsplit("/", 1)[1] for s in r["skipped_sources"]}, {"memories", "light_metadata-000"})
        blob = "".join(p.read_text() for p in (self.out / "archive").rglob("*.json"))
        for leaked in ("PRIVATE", "SECRET BODY", "ASSISTANT NOTE", "pii@example.com", "Plan v"):
            self.assertNotIn(leaked, blob)
        self.assertIn("[attachment: cv.pdf]", blob)
        refs = json.loads((self.out / "archive/refs.json").read_text())
        self.assertEqual(refs["k1/k1a"]["role"], "user")
        self.assertEqual(refs["k1/k1b"]["role"], "assistant")
        r = parse_export.parse(d, self.tmp / "latest", claude_branches="latest")
        self.assertEqual(r["excluded_branches"][0]["kind"], "assumed_latest_branch")
        self.assertIn("k2/k2c", json.loads((self.tmp / "latest/archive/refs.json").read_text()))
        self.assertNotIn("k2/k2a", json.loads((self.tmp / "latest/archive/refs.json").read_text()))

    def test_claude_cutoff(self):
        r = parse_export.parse(self.write(), self.out, "2025-01-10T10:00:02Z")
        self.assertEqual(r["messages"], 1)


class TestEvidence(Base):
    def test_rejects_unknown_ref_wrong_date_assistant_only_and_bad_excerpt(self):
        s = self.build(apply=False)
        rec = {"content": "x", "type": "fact", "support": "explicit"}
        for bad in ([ev("conv-A", "zzz", "2025-01-10")],
                    [ev("conv-A", "a1", "2025-01-11")],
                    [ev("conv-A", "a2", "2025-01-10")],  # assistant message only
                    [ev("conv-A", "a1", "2025-01-10", excerpt="never said this")]):
            with self.assertRaises(MemError):
                s.add_memory({**rec, "evidence": bad})
        self.assertEqual(s.mem, {})

    def test_evidence_after_cutoff_rejected(self):
        parse_export.parse(EXPORT, self.out, None)  # archive contains conv-D
        s = Store(self.out)
        s.init(CUTOFF)
        with self.assertRaises(MemError):
            s.add_memory({"content": "x", "type": "fact", "support": "explicit",
                          "evidence": [ev("conv-D", "d1", "2025-06-01")]})

    def test_inferred_single_source_must_be_uncertain(self):
        s = self.build(apply=False)
        r = {"content": "x", "type": "preference", "support": "inferred",
             "evidence": [ev("conv-B", "b1", "2025-02-20")]}
        with self.assertRaises(MemError):
            s.add_memory({**r, "status": "active"})
        s.add_memory({**r, "status": "uncertain"})

    def test_valid_period_independent_of_evidence_time(self):
        s = self.build(apply=False)
        mid = s.add_memory({"content": "Will have a deadline.", "type": "constraint", "support": "explicit",
                            "valid_from": "2026-01-01", "evidence": [ev("conv-A", "a1", "2025-01-10")]})
        self.assertEqual(s.mem[mid]["last_supported_at"], "2025-01-10")
        self.assertEqual(s.mem[mid]["valid_from"], "2026-01-01")

    def test_rationale_goal_ids_must_reference_goals(self):
        s = self.build(apply=False)
        goal = s.add_memory({"content": "Is considering a PhD.", "type": "goal", "support": "explicit",
                             "evidence": [ev("conv-A", "a1", "2025-01-10")]})
        rationale = s.add_memory({"content": "Wants to test whether research is enjoyable.",
                                  "type": "rationale", "goal_ids": [goal], "support": "explicit",
                                  "evidence": [ev("conv-A", "a1", "2025-01-10")]})
        self.assertEqual(s.mem[rationale]["goal_ids"], [goal])
        for bad in (["m_9999"], [rationale], [goal, goal]):
            with self.assertRaises(MemError):
                s.add_memory({"content": "x", "type": "rationale", "goal_ids": bad, "support": "explicit",
                              "evidence": [ev("conv-A", "a1", "2025-01-10")]})
        with self.assertRaises(MemError):
            s.add_memory({"content": "x", "type": "fact", "goal_ids": [goal], "support": "explicit",
                          "evidence": [ev("conv-A", "a1", "2025-01-10")]})


class TestClusters(Base):
    def test_overlap_stores_memory_once(self):
        s = self.build()
        member_of = [c["id"] for c in s.idx["clusters"] if "m_0003" in c["members"]]
        self.assertEqual(sorted(member_of), ["c_research_career", "general"])
        self.assertEqual(len([m for m in s.mem if s.mem[m]["content"].startswith("Has about 8")]), 1)
        self.assertEqual(s.validate(), [])

    def test_unassigned_memory_goes_to_general_and_orphans_fail_validation(self):
        s = self.build(apply=False)
        mid = s.add_memory({"content": "x", "type": "fact", "support": "explicit",
                            "evidence": [ev("conv-A", "a1", "2025-01-10")]})
        self.assertIn(mid, s.idx["clusters"][0]["members"])

    def test_failed_batch_writes_nothing(self):
        s = self.build()
        before = (self.out / "memories.json").read_text()
        with self.assertRaises(MemError):
            s.apply([{"op": "add_memory", "content": "ok", "type": "fact", "support": "explicit",
                      "evidence": [ev("conv-A", "a1", "2025-01-10")]},
                     {"op": "assign", "memory": "m_9999", "cluster": "general"}])
        self.assertEqual((self.out / "memories.json").read_text(), before)
        self.assertEqual(len(Store(self.out).mem), 6)


class TestUpdates(Base):
    def test_supersede_keeps_history_and_is_restorable(self):
        s = self.build()
        new = s.transaction(lambda: s.add_memory({
            "content": "Has about 15 hours per week available.", "type": "constraint", "support": "explicit",
            "supersedes": ["m_0003"], "evidence": [ev("conv-B", "b1", "2025-02-20")]}))
        s = Store(self.out)
        self.assertEqual(s.mem["m_0003"]["status"], "superseded")
        self.assertEqual(s.mem["m_0003"]["revision"]["superseded_by"], new)
        self.assertEqual(s.mem[new]["revision"]["supersedes"], ["m_0003"])
        self.assertEqual(s.mem[new]["revision"]["evidence"], ["conv-B/b1"])
        self.assertIn("c_research_career", [c["id"] for c in s.idx["clusters"] if new in c["members"]])
        rev = s.history("m_0003")[0]
        self.assertEqual(rev["before"]["status"], "active")
        s.transaction(lambda: s.restore("m_0003", rev["rev"]))
        self.assertEqual(Store(self.out).mem["m_0003"]["status"], "active")

    def test_update_requires_evidence_and_limited_fields(self):
        s = self.build()
        with self.assertRaises(MemError):
            s.update_memory("m_0001", {"status": "completed"}, [])
        with self.assertRaises(MemError):
            s.update_memory("m_0001", {"type": "fact"}, [ev("conv-B", "b1", "2025-02-20")])
        with self.assertRaises(MemError):
            s.update_memory("m_0001", {"status": "superseded"}, [ev("conv-B", "b1", "2025-02-20")])
        s.transaction(lambda: s.update_memory("m_0001", {"status": "completed"}, [ev("conv-B", "b1", "2025-02-20")]))
        r = Store(self.out).mem["m_0001"]
        self.assertEqual((r["status"], r["last_supported_at"]), ("completed", "2025-02-20"))

    def test_conflict_is_flagged_not_resolved(self):
        s = self.build()
        s.transaction(lambda: s.update_memory("m_0004", {"conflicts_with": ["m_0006"]}, [ev("conv-B", "b1", "2025-02-20")]))
        s = Store(self.out)
        self.assertEqual({s.mem["m_0004"]["status"], s.mem["m_0006"]["status"]}, {"uncertain"})

    def test_reads_do_not_modify(self):
        s = self.build()
        digest = lambda: hashlib.sha256(b"".join(p.read_bytes() for p in sorted(self.out.rglob("*")) if p.is_file())).hexdigest()
        before = digest()
        s.read_memories(["m_0001", "m_0003"], with_evidence=True)
        s.search_clusters("should I do a PhD")
        s.sizes()
        self.assertEqual(digest(), before)

    def test_size_report_separates_three_parts(self):
        sz = self.build().sizes()
        for k in ("compact_memory_tokens", "index_and_metadata_tokens", "evidence_and_archive_tokens"):
            self.assertGreater(sz[k], 0)


class TestEvalMode(Base):
    def test_snapshot_is_frozen_isolated_and_refuses_writes(self):
        self.build()
        snap = self.tmp / "snap"
        eval_run.snapshot(self.out, snap)
        self.addCleanup(lambda: [p.chmod(0o700) for p in [snap, *snap.glob("*")]])
        self.assertEqual(sorted(p.name for p in snap.iterdir()), ["FROZEN", "index.json", "memories.json"])
        self.assertNotIn("excerpt", (snap / "memories.json").read_text())
        s = Store(snap)
        self.assertTrue(s.readonly)
        before = (snap / "memories.json").read_text()
        for call in (lambda: s.add_memory({"content": "x", "type": "fact", "support": "explicit",
                                           "evidence": [ev("live:1", "1", "2025-05-01", role="user")]}),
                     lambda: s.update_memory("m_0001", {"status": "completed"}, [ev("live:1", "1", "2025-05-01", role="user")]),
                     lambda: s.assign_to_cluster("m_0001", "general"),
                     lambda: s.init(), s.save,
                     lambda: s.apply([])):
            with self.assertRaises(MemError):
                call()
        self.assertEqual((snap / "memories.json").read_text(), before)
        self.assertEqual(len(s.read_memories(["m_0001"])), 1)  # reads still work

    def test_env_forces_readonly_without_marker(self):
        self.build()
        os.environ["MEMORY_MODE"] = "eval"
        self.addCleanup(os.environ.pop, "MEMORY_MODE", None)
        with self.assertRaises(MemError):
            Store(self.out).assign_to_cluster("m_0001", "general")


class TestLegacyMigration(Base):
    def legacy(self, name="legacy"):
        path = self.tmp / name
        shutil.copytree(ROOT / "tests" / "fixtures" / "legacy-motivation-store", path)
        return path

    @staticmethod
    def files(path):
        return {str(p.relative_to(path)): p.read_bytes() for p in path.rglob("*") if p.is_file()}

    def test_read_alias_and_cli_migration_are_idempotent(self):
        path = self.legacy()
        s = Store(path)
        self.assertEqual((s.mem["m_0002"]["type"], s.mem["m_0002"]["goal_ids"], s.meta["condition"]),
                         ("rationale", [], "goals_rationale"))
        self.assertEqual(memory_main(["--dir", str(path), "migrate"]), 0)
        stored = json.loads((path / "memories.json").read_text())
        self.assertEqual(stored["m_0002"]["type"], "rationale")
        revisions = [json.loads(line) for line in (path / "revisions.jsonl").read_text().splitlines()]
        self.assertEqual(revisions[-1]["before"]["type"], "motivation")
        before = self.files(path)
        self.assertEqual(memory_main(["--dir", str(path), "migrate"]), 0)
        self.assertEqual(self.files(path), before)

    def test_migration_refuses_frozen_and_eval_without_writes(self):
        frozen = self.legacy("frozen")
        (frozen / "FROZEN").write_text("frozen\n")
        before = self.files(frozen)
        self.assertNotEqual(memory_main(["--dir", str(frozen), "migrate"]), 0)
        self.assertEqual(self.files(frozen), before)

        evaluation = self.legacy("evaluation")
        before = self.files(evaluation)
        os.environ["MEMORY_MODE"] = "eval"
        try:
            self.assertNotEqual(memory_main(["--dir", str(evaluation), "migrate"]), 0)
        finally:
            os.environ.pop("MEMORY_MODE", None)
        self.assertEqual(self.files(evaluation), before)


class TestLive(Base):
    def test_live_evidence_must_be_user_message(self):
        s = self.build()
        rec = {"content": "Now has 15 hours per week.", "type": "constraint", "support": "explicit",
               "supersedes": ["m_0003"]}
        with self.assertRaises(MemError):
            s.add_memory({**rec, "evidence": [ev("live:s1", "u1", "2025-06-01", role="assistant")]})
        s.transaction(lambda: s.add_memory({**rec, "evidence": [ev("live:s1", "u1", "2025-06-01", role="user")]}))
        self.assertEqual(Store(self.out).validate(), [])


if __name__ == "__main__":
    unittest.main()
