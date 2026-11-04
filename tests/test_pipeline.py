import json
import os
import random
import re
import shutil
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

try:
    import anthropic  # noqa: F401
    HAVE_SDK = True
except ImportError:
    HAVE_SDK = False

os.environ["MODEL_PROVIDER"] = "tinker"  # tests assume Tinker whatever .env says
from pipeline import conditions, retrieve  # noqa: E402
from pipeline.conditions import BASE_SYSTEM, MEMORY_LAYER, NO_MEMORIES  # noqa: E402

eval_run = retrieve.eval_run  # baseline-shared/eval_run.py, the condition-agnostic runner

QUESTION = "Can you suggest a research project for me?"


def resp(t, stop="end_turn"):
    return NS(content=[NS(type="thinking", thinking="...", signature=""), NS(type="text", text=t)],
              stop_reason=stop, model=conditions.tinker.DEFAULT_MODEL, _request_id="req_x",
              usage=NS(input_tokens=0, output_tokens=5, cache_creation_input_tokens=4, cache_read_input_tokens=6))


def stage(kw):
    user = kw["messages"][0]["content"]
    return "stage1" if "Step 1 of 3" in user else "stage2" if "Step 2 of 3" in user else "answer"


class FakeClient:
    """Answers retrieval stages from a script; records every request. Answer calls echo a fixed string."""
    def __init__(self, stage1=None, stage2=None, answer=None):
        self.calls = []
        self.stage1 = stage1 or (lambda kw: resp('{"clusters": ["c_research_career"]}'))
        self.stage2 = stage2 or self._all_candidates
        self.answer = answer or (lambda kw: resp("an answer"))
        self.messages = NS(create=self._create)  # Tinker: no beta namespace

    @staticmethod
    def _all_candidates(kw):
        ids = re.findall(r'"id": "(m_\d+)"', kw["messages"][0]["content"])
        return resp(json.dumps({"memory_ids": ids}))

    def _create(self, **kw):
        self.calls.append(kw)
        return {"stage1": self.stage1, "stage2": self.stage2, "answer": self.answer}[stage(kw)](kw)


def _unfreeze(path):
    for p in [path, *path.rglob("*")]:
        p.chmod(p.stat().st_mode | stat.S_IWUSR | stat.S_IXUSR | stat.S_IRUSR)


class Fixture(unittest.TestCase):
    """Real snapshots of the synthetic example stores, made with eval_run.snapshot."""

    @classmethod
    def setUpClass(cls):
        cls.root = Path(tempfile.mkdtemp())
        snaps = cls.root / "snaps"
        gr, go = ROOT / "examples/synthetic/memory", ROOT / "examples/baseline-synthetic/memory"
        eval_run.snapshot(gr, "goals_rationale", snaps / "goals_rationale")
        eval_run.snapshot(gr, "no_clustering", snaps / "no_clustering")
        eval_run.snapshot(go, "goals_only", snaps / "goals_only")

    @classmethod
    def tearDownClass(cls):
        _unfreeze(cls.root)
        shutil.rmtree(cls.root)

    def config(self, conds=None, **settings):
        conds = conds if conds is not None else [
            {"id": "no_memory", "kind": "control", "label": "B"},
            {"id": "goals_rationale", "label": "E", "mode": "clustered", "snapshot": "snaps/goals_rationale"},
            {"id": "no_clustering", "label": "A1", "mode": "flat", "snapshot": "snaps/no_clustering"},
            {"id": "goals_only", "label": "A2", "mode": "clustered", "snapshot": "snaps/goals_only"}]
        path = self.root / f"c{random.random()}.json"
        path.write_text(json.dumps({"settings": {"retrieval_budget": 2000, **settings}, "conditions": conds}))
        return conditions.load(path)


class ConfigTest(Fixture):
    def test_loads_four_conditions_control_first(self):
        _, conds = self.config()
        self.assertEqual([c.id for c in conds], ["no_memory", "goals_rationale", "no_clustering", "goals_only"])
        self.assertEqual([c.snap and c.snap.condition for c in conds],
                         [None, "goals_rationale", "no_clustering", "goals_only"])

    def test_mode_must_match_snapshot(self):
        with self.assertRaisesRegex(ValueError, "needs mode 'flat'"):
            self.config([{"id": "b", "kind": "control"},
                         {"id": "a1", "mode": "clustered", "snapshot": "snaps/no_clustering"}])
        with self.assertRaisesRegex(ValueError, "needs mode 'clustered'"):
            self.config([{"id": "b", "kind": "control"},
                         {"id": "e", "mode": "flat", "snapshot": "snaps/goals_rationale"}])

    def test_legacy_and_bad_config_refused(self):
        with self.assertRaisesRegex(ValueError, "replaced by `snapshot` \\+ `mode`"):
            self.config([{"id": "b", "kind": "control"}, {"id": "x", "memory_dir": "mem", "mode": "flat"}])
        with self.assertRaisesRegex(ValueError, "unknown settings"):
            self.config(max_tool_turns=3)
        with self.assertRaisesRegex(ValueError, "fallbacks was removed"):
            self.config(fallbacks=True)
        with self.assertRaisesRegex(ValueError, "not a frozen snapshot"):
            self.config([{"id": "b", "kind": "control"},
                         {"id": "e", "mode": "clustered", "snapshot": "../../examples/synthetic/memory"}])
        with self.assertRaisesRegex(ValueError, "retrieval_budget is required"):
            self.config(retrieval_budget=None)
        with self.assertRaisesRegex(ValueError, "control takes no snapshot"):
            self.config([{"id": "b", "kind": "control", "snapshot": "snaps/goals_only"}])

    def test_no_clustering_records_must_match_goals_rationale(self):
        other = self.root / "other_store"
        if not other.exists():
            shutil.copytree(ROOT / "examples/synthetic/memory", other)
            mem = json.loads((other / "memories.json").read_text())
            mem["m_0003"]["content"] = "Has about 2 hours per week available for a project."
            (other / "memories.json").write_text(json.dumps(mem))
            eval_run.snapshot(other, "no_clustering", self.root / "snaps" / "other_no_clustering")
        with self.assertRaisesRegex(ValueError, "no_clustering records differ"):
            self.config([{"id": "b", "kind": "control"},
                         {"id": "e", "mode": "clustered", "snapshot": "snaps/goals_rationale"},
                         {"id": "a1", "mode": "flat", "snapshot": "snaps/other_no_clustering"}])

    def test_unset_snapshot_skipped_and_fingerprint_covers_layer(self):
        s, conds = self.config([{"id": "b", "kind": "control"}, {"id": "e", "mode": "clustered", "snapshot": None}])
        self.assertFalse(conds[1].enabled)
        fp = s.fingerprint(conds)
        old = conditions.MEMORY_LAYER
        try:
            conditions.MEMORY_LAYER = old + " changed"
            self.assertNotEqual(fp, s.fingerprint(conds))
        finally:
            conditions.MEMORY_LAYER = old


class RetrieveTest(Fixture):
    def calls(self, snap, mode, budget=2000, k=None, s1='{"clusters": ["c_research_career"]}', s2=None):
        seen = []

        def call(stage_name, prompt):
            seen.append((stage_name, prompt))
            if stage_name == "stage1":
                return s1
            if s2 is not None:
                return s2
            return json.dumps({"memory_ids": re.findall(r'"id": "(m_\d+)"', prompt)})
        snap = retrieve.Snapshot(self.root / "snaps" / snap)
        return (*retrieve.retrieve(call, snap, mode, QUESTION, budget, k), seen)

    def test_budget_enforced_by_code(self):
        full, log, _ = self.calls("goals_rationale", "clustered")
        self.assertEqual(log["dropped_over_budget"], [])
        budget = retrieve.tok(full) // 2
        ctx, log, _ = self.calls("goals_rationale", "clustered", budget=budget)
        self.assertLessEqual(retrieve.tok(ctx), budget)
        self.assertEqual(log["context_tokens"], retrieve.tok(ctx))
        self.assertTrue(log["dropped_over_budget"])
        # greedy like eval_run.py: an over-budget record is skipped and later, smaller ones still fit
        self.assertEqual(sorted(log["included_ids"] + log["dropped_over_budget"]), sorted(log["selected_ids"]))
        ctx, log, _ = self.calls("goals_rationale", "clustered", budget=1)
        self.assertEqual((ctx, log["context_tokens"]), ([], 0))

    def test_flat_never_sees_clusters(self):
        ctx, log, seen = self.calls("no_clustering", "flat")
        self.assertEqual([s for s, _ in seen], ["stage2"])
        self.assertEqual(log["clusters"], [])
        self.assertEqual(log["candidate_ids"], sorted(retrieve.Snapshot(self.root / "snaps/no_clustering").records))
        for _, prompt in seen:
            self.assertNotIn("c_research_career", prompt)
            self.assertNotIn("Research career", prompt)
            self.assertNotIn("<clusters>", prompt)

    def test_clustered_candidates_and_general(self):
        _, log, seen = self.calls("goals_only", "clustered", s1='{"clusters": []}')
        self.assertEqual([s for s, _ in seen], ["stage1", "stage2"])
        self.assertEqual(log["candidate_ids"], ["m_0003", "m_0007"])  # general only
        _, log, _ = self.calls("goals_only", "clustered")
        self.assertEqual(log["candidate_ids"][:6], ["m_0001", "m_0002", "m_0003", "m_0004", "m_0005", "m_0006"])

    def test_max_clusters_and_fallbacks(self):
        _, log, _ = self.calls("goals_rationale", "clustered", k=1,
                               s1='{"clusters": ["general", "c_research_career", "nope"]}')
        self.assertEqual(log["clusters"], ["c_research_career"])
        _, log, seen = self.calls("goals_rationale", "clustered", s1="not json", s2="also not json")
        self.assertEqual(log["degraded"], ["stage1:lexical_fallback", "stage2:candidate_order_fallback"])
        self.assertEqual(log["retried"], ["stage1", "stage2"])
        self.assertEqual(len(seen), 4)
        self.assertEqual(log["selected_ids"], log["candidate_ids"])

    def test_rationales_keep_goal_ids(self):
        ctx, _, _ = self.calls("goals_rationale", "clustered")
        rat = [r for r in ctx if r["type"] == "rationale"]
        self.assertTrue(rat and all(r["goal_ids"] == ["m_0001"] for r in rat))


@unittest.skipUnless(HAVE_SDK, "anthropic SDK not installed (pip install -r pipeline/requirements.txt)")
class RunnerTest(Fixture):
    def run_one(self, cond, client, settings):
        from pipeline import runner
        return runner.run(client, settings, cond, QUESTION)

    def test_answer_calls_differ_only_by_memory_layer(self):
        settings, conds = self.config()
        answer_calls, counts = {}, {}
        for c in conds:
            client = FakeClient()
            out = self.run_one(c, client, settings)
            self.assertEqual(out["answer"], "an answer")
            counts[c.id] = [x["stage"] for x in out["calls"]]
            ans = [kw for kw in client.calls if stage(kw) == "answer"]
            self.assertEqual(len(ans), 1)
            answer_calls[c.id] = ans[0]
        self.assertEqual(counts, {"no_memory": ["answer"], "goals_rationale": ["stage1", "stage2", "answer"],
                                  "no_clustering": ["stage2", "answer"], "goals_only": ["stage1", "stage2", "answer"]})
        strip = lambda kw: {k: v for k, v in kw.items() if k != "system"}
        base = strip(answer_calls["no_memory"])
        self.assertEqual(base["messages"], [{"role": "user", "content": QUESTION}])
        self.assertNotIn("tools", base)
        self.assertEqual(answer_calls["no_memory"]["system"], BASE_SYSTEM)
        self.assertEqual(base["model"], "deepseek-ai/DeepSeek-V4.1-Flash-1017:peft:262144")
        self.assertNotIn("output_config", base)  # default reasoning; no unsupported effort parameter
        self.assertFalse({"betas", "fallbacks"} & set(base))
        prefix, suffix = MEMORY_LAYER.split("{memory}")
        for cid in ("goals_rationale", "no_clustering", "goals_only"):
            kw = answer_calls[cid]
            self.assertEqual(strip(kw), base, cid)
            self.assertTrue(kw["system"].startswith(BASE_SYSTEM + "\n\n" + prefix), cid)
            self.assertTrue(kw["system"].endswith(suffix), cid)
            self.assertNotIn("Research career", kw["system"])  # cluster names never reach the answer
            self.assertNotIn("c_research_career", kw["system"])

    def test_empty_layer_still_injected(self):
        settings, conds = self.config(retrieval_budget=1)
        client = FakeClient()
        out = self.run_one(conds[1], client, settings)
        system = [kw for kw in client.calls if stage(kw) == "answer"][0]["system"]
        self.assertIn(NO_MEMORIES, system)
        self.assertEqual(out["retrieval"]["included_ids"], [])

    def test_retrieval_calls_are_stateless_and_shared_prompt(self):
        settings, conds = self.config(model="thinkingmachines/Inkling", effort="high")
        client = FakeClient()
        self.run_one(conds[1], client, settings)
        for kw in client.calls:
            self.assertEqual(kw["model"], "thinkingmachines/Inkling")
            self.assertEqual(kw["output_config"], {"effort": "high"})
        for kw in client.calls[:2]:
            self.assertEqual(kw["system"], retrieve.SYSTEM_PROMPT)
            self.assertEqual(len(kw["messages"]), 1)
            self.assertNotIn("tools", kw)
            self.assertEqual(kw["model"], settings.model)

    def test_router_log_blind_view_and_errors(self):
        import anthropic
        from pipeline.router import Router, public_view
        settings, conds = self.config()

        def boom(kw):
            raise anthropic.APIConnectionError(request=None)
        client = FakeClient(answer=lambda kw: boom(kw) if kw["system"] == BASE_SYSTEM else resp("ok"))
        router = Router(client, settings, conds, self.root / "logs" / "l.jsonl", rng=random.Random(0))
        rec = router.ask(QUESTION)
        by = {r["condition"]: r for r in rec["results"]}
        self.assertTrue(by["no_memory"]["error"])
        self.assertEqual(by["goals_only"]["answer"], "ok")
        self.assertEqual(sorted(r["slot"] for r in rec["results"]), [1, 2, 3, 4])
        logged = json.loads((self.root / "logs" / "l.jsonl").read_text().splitlines()[-1])
        self.assertEqual(logged["results"][0]["slot"], 1)
        self.assertIn("included_ids", by["goals_rationale"]["retrieval"])
        view = json.dumps(public_view(rec, blind=True))
        for secret in ("no_memory", "goals_rationale", "no_clustering", "goals_only", "m_000", "retrieval"):
            self.assertNotIn(secret, view)
        with self.assertRaises(ValueError):
            router.ask("  ")


if __name__ == "__main__":
    unittest.main()
