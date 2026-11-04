import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ["MODEL_PROVIDER"] = "tinker"  # tests assume Tinker whatever .env says
from pipeline import ingest  # noqa: E402
from pipeline.ingest import Build, IngestError, Settings, translate  # noqa: E402

CHATGPT = ROOT / "examples" / "synthetic" / "conversations.json"


def reply(obj, stop="end_turn"):
    # Tinker replies can lead with a thinking block (empty signature); only text blocks are read
    return NS(content=[NS(type="thinking", thinking="...", signature=""),
                       NS(type="text", text=obj if isinstance(obj, str) else json.dumps(obj))], stop_reason=stop,
              model=ingest.tinker.DEFAULT_MODEL, _request_id="req_x",
              # as Tinker reports it: prompt tokens in the cache fields, input_tokens = 0
              usage=NS(input_tokens=0, output_tokens=20, cache_read_input_tokens=60,
                       cache_creation_input_tokens=40))


class _Stream:
    def __init__(self, resp):
        self.resp = resp

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def get_final_message(self):
        return self.resp


class FakeClient:
    """Routes each streamed request to `extract(batch_no, kw)` or `consolidate(batch_no, kw)`."""
    def __init__(self, extract, consolidate):
        self.extract, self.consolidate, self.calls = extract, consolidate, []
        self.messages = NS(stream=self._stream)  # no beta namespace and no batches: Tinker has neither

    def _stream(self, **kw):
        self.calls.append(kw)
        return _Stream(self.route(kw))

    def route(self, kw):
        system = kw["system"]
        first = kw["messages"][0]["content"]
        if "This call reads one batch" in system:
            return self.extract(json.loads(first)["batch"], kw)
        n = int(first.split('<candidates batch="')[1].split('"')[0])
        return self.consolidate(n, kw)


def ev(conv, msg, excerpt):
    return [{"conv": conv, "msg": msg, "excerpt": excerpt}]


def cand(key, type_, content, evidence, support="explicit", status="active", goal_keys=None, scope=("career",)):
    c = {"key": key, "content": content, "type": type_, "support": support, "status": status, "scope": list(scope),
         "valid_from": None, "valid_until": None, "evidence": evidence}
    if goal_keys is not None:
        c["goal_keys"] = goal_keys
    return c


def nulls(**kw):
    base = dict.fromkeys(("id", "name", "description", "status", "into", "memory", "cluster"))
    return {**base, **kw}


GR_EXTRACT = {
    1: {"candidates": [
        cand("c1", "goal", "Is considering doing a PhD.", ev("conv-A", "a1", "I'm thinking about doing a PhD"), goal_keys=[]),
        cand("c2", "rationale", "Wants to find out whether independent research is enjoyable before committing to a PhD.",
             ev("conv-A", "a1", "I want to see if I actually enjoy independent research first"), goal_keys=["c1"]),
        cand("c3", "constraint", "Has about 8 hours per week available for a project.",
             ev("conv-A", "a3", "I can only spare about 8 hours a week"), goal_keys=[]),
        cand("c4", "preference", "Wants regular supervision.",
             ev("conv-B", "b1", "I'd want   regular supervision"), goal_keys=[]),  # whitespace differs: still verbatim
        cand("c5", "preference", "Prefers prestige.", ev("conv-A", "a2", "worth considering for the prestige"),
             goal_keys=[]),  # assistant words only: dropped by code
        cand("c6", "event", "Probably dislikes feedback-free work.", ev("conv-B", "b1", "NOT IN THE MESSAGE"),
             support="inferred", goal_keys=[]),
    ]},
    2: {"candidates": [
        cand("c1", "constraint", "Has about 15 hours per week available.", ev("conv-D", "d1", "I now have 15 hours a week"),
             goal_keys=[]),
        cand("c2", "goal", "Plans to apply to PhD programs this fall.",
             ev("conv-D", "d1", "I've decided to apply to PhD programs this fall"), goal_keys=[]),
        cand("c3", "goal", "Is considering a PhD.", ev("conv-D", "d1", "PhD programs"), goal_keys=[]),
        cand("c4", "fact", "Uses pandas in a research notebook.", ev("conv-C", "c1", "my research notebook"),
             goal_keys=[], scope=["tools"]),
    ]},
}


def gr_consolidate(n, kw):
    if n == 1:
        return reply({
            "decisions": [
                {"key": "c1", "action": "add", "target": None, "supersedes": [], "clusters": ["c_research_career"], "goal_ids": [], "reason": ""},
                {"key": "c2", "action": "add", "target": None, "supersedes": [], "clusters": ["c_research_career"], "goal_ids": [], "reason": ""},
                {"key": "c3", "action": "add", "target": None, "supersedes": [], "clusters": ["general", "c_research_career"], "goal_ids": [], "reason": ""},
                {"key": "c4", "action": "add", "target": None, "supersedes": [], "clusters": ["c_research_career"], "goal_ids": [], "reason": ""},
                {"key": "c6", "action": "add", "target": None, "supersedes": [], "clusters": [], "goal_ids": [], "reason": ""}],
            "memory_updates": [],
            "cluster_ops": [nulls(op="add_cluster", id="c_research_career", name="Research career",
                                  description="Deciding whether to pursue a PhD.")]})
    return reply({
        "decisions": [
            {"key": "c1", "action": "add", "target": None, "supersedes": ["m_0003"], "clusters": [], "goal_ids": [], "reason": "explicit change"},
            {"key": "c2", "action": "add", "target": None, "supersedes": [], "clusters": ["c_research_career"], "goal_ids": [], "reason": ""},
            {"key": "c3", "action": "merge_into", "target": "m_0001", "supersedes": [], "clusters": [], "goal_ids": [], "reason": "repeat"},
            {"key": "c4", "action": "add", "target": None, "supersedes": [], "clusters": [], "goal_ids": [], "reason": ""}],
        "memory_updates": [{"id": "m_0005", "status": "uncertain", "content": None, "evidence_key": "c2"}],
        "cluster_ops": []})


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.out = self.tmp / "out"
        self.logs = []

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def build(self, client, condition="goals_rationale", **kw):
        s = Settings(condition=condition, batch_size=2, **kw)
        return Build(client, s, self.out, log=self.logs.append)


class GoalsRationaleTest(Base):
    def client(self):
        return FakeClient(lambda n, kw: reply(GR_EXTRACT[n]), gr_consolidate)

    def test_end_to_end_chatgpt_export(self):
        client = self.client()
        out = self.build(client).run([str(CHATGPT)], workers=2)
        self.assertEqual(out["validation"], "ok")
        st = ingest.mem.Store(self.out)
        m = st.mem
        self.assertEqual(m["m_0002"]["type"], "rationale")
        self.assertEqual(m["m_0002"]["goal_ids"], ["m_0001"])  # goal_keys resolved to the goal's new id
        self.assertEqual(m["m_0003"]["status"], "superseded")  # 8 hours -> 15 hours
        new = [r["id"] for r in m.values() if r["content"].startswith("Has about 15 hours")][0]
        self.assertEqual(m["m_0003"]["revision"]["superseded_by"], new)  # goals are added first, so not m_0006
        clusters = {c["id"]: c["members"] for c in st.idx["clusters"]}
        self.assertIn(new, clusters["c_research_career"])  # supersede inherits clusters
        merged = [r for r in m.values() if r["content"] == "Is considering a PhD."][0]
        self.assertEqual(merged["revision"]["superseded_by"], "m_0001")
        self.assertIn("conv-D", {e["conv"] for e in m["m_0001"]["evidence"]})  # merge carried evidence
        self.assertEqual(m["m_0005"]["status"], "uncertain")  # inferred, one conversation (code-enforced)
        self.assertNotIn("excerpt", m["m_0005"]["evidence"][0])  # non-verbatim excerpt dropped
        self.assertEqual(m["m_0004"]["evidence"][0]["excerpt"], "I'd want regular supervision")
        self.assertEqual(st.meta["batches_done"], [1, 2])
        ext = json.loads((self.out / "ingest/extract/batch_0001.json").read_text())
        self.assertNotIn("c5", [c["key"] for c in ext["candidates"]])
        self.assertTrue(any("c5: no user-message evidence" in n for n in ext["notes"]))
        self.assertTrue((self.out / "ops/batch_0002.json").exists())
        self.assertEqual(out["calls"], 4)
        # requests: default DeepSeek model/reasoning, schema in the prompt, rules verbatim
        kw = client.calls[0]
        self.assertEqual(kw["model"], ingest.tinker.DEFAULT_MODEL)
        self.assertEqual(kw["model"], "deepseek-ai/DeepSeek-V4.1-Flash-1017:peft:262144")
        self.assertNotIn("output_config", kw)
        self.assertFalse({"betas", "fallbacks"} & set(kw))
        self.assertIn(json.dumps(ingest.extract_schema("goals_rationale"), indent=1), kw["system"])
        skill = (ingest.SKILLS / "memory-build/SKILL.md").read_text()
        self.assertIn(ingest._section(skill, "Extraction rules"), kw["system"])
        self.assertNotIn("fallback_ran", (self.out / "ingest/calls.jsonl").read_text())
        u = out["usage"]
        self.assertEqual(u["cache_creation_input_tokens"] + u["cache_read_input_tokens"], 400)  # prompt tokens kept

    def test_repair_loop_feeds_back_store_errors(self):
        bad = {"decisions": [{"key": k, "action": "add", "target": None, "supersedes": [], "clusters": ["c_nope"],
                              "goal_ids": [], "reason": ""} for k in ("c1", "c2", "c3", "c4", "c6")],
               "memory_updates": [], "cluster_ops": []}
        seen = []

        def consolidate(n, kw):
            seen.append(kw["messages"])
            if n == 1 and len(seen) == 1:
                return reply(bad)
            return gr_consolidate(n, kw)
        out = self.build(FakeClient(lambda n, kw: reply(GR_EXTRACT[n]), consolidate)).run([str(CHATGPT)])
        self.assertEqual(out["validation"], "ok")
        retry = seen[1]
        self.assertEqual(len(retry), 3)
        self.assertIn("c_nope", retry[2]["content"])
        self.assertEqual([b["type"] for b in retry[1]["content"]], ["text"])  # thinking blocks are not resent
        self.assertTrue(any("rejected" in l for l in self.logs))

    def test_gives_up_and_resumes(self):
        calls = {"n": 0}

        def consolidate(n, kw):
            if n == 2:
                calls["n"] += 1
                return reply("not json")
            return gr_consolidate(n, kw)
        b = self.build(FakeClient(lambda n, kw: reply(GR_EXTRACT[n]), consolidate))
        with self.assertRaisesRegex(IngestError, "batch 2: still rejected after 2"):
            b.run([str(CHATGPT)])
        self.assertEqual(calls["n"], 3)
        self.assertEqual(ingest.mem.Store(self.out).meta["batches_done"], [1])
        extract_calls = []
        client = FakeClient(lambda n, kw: extract_calls.append(n) or reply(GR_EXTRACT[n]), gr_consolidate)
        out = self.build(client).run([str(CHATGPT)])  # resume: extraction is cached, batch 1 not redone
        self.assertEqual((out["validation"], extract_calls, len(client.calls)), ("ok", [], 1))

    def test_resume_refuses_changed_settings(self):
        b = self.build(FakeClient(lambda n, kw: reply(GR_EXTRACT[n]), gr_consolidate))
        b.prepare([str(CHATGPT)])
        with self.assertRaisesRegex(IngestError, "different settings"):
            self.build(FakeClient(None, None), effort="max").prepare([str(CHATGPT)])

    def test_translate_rejects_inconsistent_plans(self):
        self.build(FakeClient(None, None)).prepare([str(CHATGPT)])
        st = ingest.mem.Store(self.out)
        ext = {"candidates": [cand("c1", "goal", "x", [{"conv": "conv-A", "msg": "a1",
                                                       "time": "2025-01-10T10:00:00+00:00", "role": "user"}])]}
        plan = lambda **d: {"decisions": [{"key": "c1", "action": "add", "target": None, "supersedes": [],
                                           "clusters": [], "goal_ids": [], "reason": "", **d}],
                            "memory_updates": [], "cluster_ops": []}
        for p, msg in ((plan(action="merge_into", target="m_0042"), "not an active memory"),
                       (plan(supersedes=["m_0042"]), "not an active memory"),
                       (plan(clusters=["c_missing"]), "do not exist"),
                       ({"decisions": [], "memory_updates": [], "cluster_ops": []}, "no decision")):
            with self.assertRaisesRegex(IngestError, msg):
                translate("goals_rationale", st, ext, p)
        ops = translate("goals_rationale", st, ext, plan())
        self.assertEqual(ops[0]["evidence"][0]["date"], "2025-01-10T10:00:00+00:00")
        # a goal candidate's key in goal_ids (instead of goal_keys) resolves to the new goal's id
        e = [{"conv": "conv-A", "msg": "a1", "time": "2025-01-10T10:00:00+00:00", "role": "user"}]
        ext2 = {"candidates": [cand("c1", "goal", "x", e), {**cand("c2", "rationale", "y", e), "goal_keys": []}]}
        dec = lambda k, **d: {"key": k, "action": "add", "target": None, "supersedes": [], "clusters": [],
                              "goal_ids": [], "reason": "", **d}
        ops = translate("goals_rationale", st, ext2, {"decisions": [dec("c1"), dec("c2", goal_ids=["c1"])],
                                                      "memory_updates": [], "cluster_ops": []})
        adds = [o for o in ops if o["op"] == "add_memory"]
        self.assertEqual([o["type"] for o in adds], ["goal", "rationale"])
        self.assertEqual(len(adds[1]["goal_ids"]), 1)
        self.assertRegex(adds[1]["goal_ids"][0], r"^m_\d{4}$")  # resolved to the new goal's id, not "c1"


class ExtractionRepairTest(Base):
    def test_invalid_extraction_reply_is_sent_back(self):
        seen = []

        def extract(n, kw):
            seen.append((n, kw["messages"]))
            if n == 1 and sum(1 for b, _ in seen if b == 1) == 1:
                return reply({"candidates": [{"key": "c1"}]})  # missing required fields
            return reply("Here you go:\n```json\n" + json.dumps(GR_EXTRACT[n]) + "\n```")
        out = self.build(FakeClient(extract, gr_consolidate)).run([str(CHATGPT)])
        self.assertEqual(out["validation"], "ok")
        retry = [m for b, m in seen if b == 1][1]
        self.assertEqual(len(retry), 3)
        self.assertIn("missing", retry[2]["content"])

    def test_extraction_gives_up_after_repairs(self):
        b = self.build(FakeClient(lambda n, kw: reply("no json here"), gr_consolidate))
        with self.assertRaisesRegex(IngestError, "extraction: .*no JSON object"):
            b.run([str(CHATGPT)], max_repairs=1)


class TinkerHelpersTest(unittest.TestCase):
    def test_parse_and_validate(self):
        t = ingest.tinker
        self.assertEqual(t.parse_json('```json\n{"a": 1}\n```'), {"a": 1})
        self.assertEqual(t.parse_json('Sure. {"a": [1, 2]} done'), {"a": [1, 2]})
        schema = ingest.consolidate_schema("goals_rationale")
        ok = {"decisions": [], "memory_updates": [], "cluster_ops": []}
        self.assertIs(t.validate(ok, schema), ok)
        for bad, msg in (({**ok, "extra": 1}, "unexpected"), ({"decisions": []}, "missing"),
                         ({**ok, "decisions": [{"key": "c1", "action": "nope"}]}, "missing|not one of")):
            with self.assertRaisesRegex(t.SchemaError, msg):
                t.validate(bad, schema)

    def test_client_points_at_tinker(self):
        import os
        from unittest import mock
        try:
            import anthropic  # noqa: F401
        except ImportError:
            self.skipTest("anthropic SDK not installed")
        with mock.patch.dict(os.environ, {"TINKER_API_KEY": "tk-test", "ANTHROPIC_API_KEY": "sk-should-not-be-used"}):
            c = ingest.tinker.make_client()
        self.assertEqual(str(c.base_url).rstrip("/"), ingest.tinker.BASE_URL)
        self.assertEqual(c.api_key, "tk-test")
        missing = self.tmp_path("none.env")
        with mock.patch.dict(os.environ, {}, clear=True), mock.patch.object(ingest.tinker, "ENV_FILE", missing), \
                self.assertRaises(SystemExit):
            ingest.tinker.make_client()
        env = self.tmp_path(".env")
        env.write_text('# comment\nOTHER=1\nexport TINKER_API_KEY="tk-file"\n')
        with mock.patch.dict(os.environ, {}, clear=True), mock.patch.object(ingest.tinker, "ENV_FILE", env):
            self.assertEqual(ingest.tinker.make_client().api_key, "tk-file")
        t = ingest.tinker  # anthropic provider: Claude API endpoint and key, shell ANTHROPIC_BASE_URL ignored
        url, _, key_env = t._PROVIDERS["anthropic"]
        with mock.patch.object(t, "BASE_URL", url), mock.patch.object(t, "KEY_ENV", key_env), \
                mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-test", "ANTHROPIC_BASE_URL": "http://elsewhere"}):
            c = t.make_client()
        self.assertEqual(str(c.base_url).rstrip("/"), "https://api.anthropic.com")
        self.assertEqual(c.api_key, "sk-test")

    def tmp_path(self, name):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d)
        return d / name


class GoalsOnlyClaudeExportTest(Base):
    def write_claude_export(self):
        root = "00000000-0000-4000-8000-000000000000"

        def m(u, parent, sender, text, t):
            return {"uuid": u, "parent_message_uuid": parent, "sender": sender, "text": text, "created_at": t,
                    "content": [{"type": "text", "text": text}], "attachments": []}
        convs = [{"uuid": "k1", "name": "phd", "created_at": "2025-01-10T10:00:00Z", "chat_messages": [
            m("k1a", root, "human", "I'm thinking about doing a PhD but I want to see if I enjoy research first.",
              "2025-01-10T10:00:00Z"),
            m("k1b", "k1a", "assistant", "Try a small project.", "2025-01-10T10:00:05Z")]}]
        d = self.tmp / "claude-export"
        d.mkdir()
        (d / "conversations.json").write_text(json.dumps(convs))
        return d

    def test_goals_only_build_with_flags(self):
        def extract(n, kw):
            self.assertNotIn("goal_keys", kw["system"])
            return reply({"candidates": [cand("c1", "goal", "Is considering doing a PhD.",
                                              ev("k1", "k1a", "I'm thinking about doing a PhD"))],
                          "flags": [{"conv": "k1", "msg": "k1a", "note": "outcome + reason; reason not kept"},
                                    {"conv": "k9", "msg": "nope", "note": "not in batch"}]})

        def consolidate(n, kw):
            return reply({"decisions": [{"key": "c1", "action": "add", "target": None, "supersedes": [],
                                         "clusters": ["c_phd"], "reason": ""}], "memory_updates": [],
                          "cluster_ops": [nulls(op="add_cluster", id="c_phd", name="Research career",
                                                description="Deciding whether to pursue a PhD.")]})
        out = self.build(FakeClient(extract, consolidate), condition="goals_only").run([str(self.write_claude_export())])
        self.assertEqual(out["validation"], "ok")
        st = ingest.bmem.Store(self.out)
        self.assertEqual(st.mem["m_0001"]["evidence"][0]["stated_at"][:10], "2025-01-10")
        self.assertNotIn("excerpt", st.mem["m_0001"]["evidence"][0])  # goals-only keeps excerpts in the archive
        self.assertEqual(st.meta["batches_done"], [1])
        self.assertEqual(st.meta["build_model"], ingest.tinker.DEFAULT_MODEL)
        amb = (self.out / "archive/ambiguities.jsonl").read_text()
        self.assertIn("outcome + reason", amb)
        self.assertNotIn("not in batch", amb)
        self.assertEqual(out["unacknowledged_boundary_flags"], 0)
        skill = (ingest.SKILLS / "build-baseline-memory/SKILL.md").read_text()
        self.assertIn("Goals-only boundary", ingest.prompts("goals_only")["extract"])
        self.assertIn(ingest._section(skill, "Goals-only boundary"), ingest.prompts("goals_only")["consolidate"])


if __name__ == "__main__":
    unittest.main()
