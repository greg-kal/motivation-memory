import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

os.environ["MODEL_PROVIDER"] = "tinker"
from pipeline import conditions, offline, report, retrieve, tinker

ROOT = Path(__file__).resolve().parents[1]


class ControlsTest(unittest.TestCase):
    def test_derived_snapshot_preserves_non_rationales(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = ROOT / "examples/synthetic/memory"
            out = Path(tmp) / "derived"
            offline.derive(source, out)
            snap = retrieve.Snapshot(out)
            _, original = retrieve.eval_run.load_condition(source, "goals_rationale")
            self.assertTrue(all(r["type"] != "rationale" for r in snap.records.values()))
            self.assertEqual(snap.records, {k: v for k, v in original.items() if v["type"] != "rationale"})
            self.assertTrue(all(mid in snap.records for c in snap.clusters.values() for mid in c["memory_ids"]))

    def test_fill_budget_and_fingerprint(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = ROOT / "examples/synthetic/memory"
            retrieve.eval_run.snapshot(source, "goals_rationale", Path(tmp) / "snap")
            snap = retrieve.Snapshot(Path(tmp) / "snap")
            def call(stage, prompt):
                return '{"clusters": ["c_research_career"]}' if stage == "stage1" else '{"memory_ids": []}'
            ranked, _ = retrieve.retrieve(call, snap, "clustered", "research", 2000)
            filled, _ = retrieve.retrieve(call, snap, "clustered", "research", 2000, context_mode="fill_budget")
            self.assertEqual(ranked, [])
            self.assertTrue(filled)
            a = conditions.Settings()
            b = conditions.Settings(context_mode="fill_budget")
            self.assertNotEqual(a.fingerprint([]), b.fingerprint([]))

    def test_report_goal_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            snap = Path(tmp)
            (snap / "memories.json").write_text(json.dumps({"r": {"type": "rationale", "goal_ids": ["g"]}}))
            row = {"results": [{"condition": "E", "retrieval": {"snapshot": str(snap),
                   "included_ids": ["r", "g"], "context_tokens": 12}, "flags": []}]}
            self.assertEqual(report.summarize([row])["E"]["linked_goal_rate"], 1)

    def test_retrieval_templates_shared_with_cli(self):
        self.assertIs(retrieve.STAGE1, retrieve.eval_run.STAGE1)
        self.assertIs(retrieve.STAGE2, retrieve.eval_run.STAGE2)
        self.assertEqual(retrieve.SYSTEM_PROMPT, retrieve.eval_run.SYSTEM_PROMPT)
        self.assertEqual(retrieve.TEMPLATES_SHA, retrieve.eval_run.TEMPLATES_SHA)

    def test_anthropic_provider(self):
        with patch.dict(os.environ, {"MODEL_PROVIDER": "anthropic", "ANTHROPIC_API_KEY": "test-key"}):
            import importlib
            from unittest.mock import Mock
            client = Mock()
            with patch.dict("sys.modules", {"anthropic": SimpleNamespace(Anthropic=client)}):
                mod = importlib.reload(tinker)
                mod.make_client()
                client.assert_called_once_with(base_url="https://api.anthropic.com", api_key="test-key")
                fp = conditions.Settings().fingerprint([])
            importlib.reload(tinker)
        importlib.reload(tinker)
        self.assertNotEqual(fp, conditions.Settings().fingerprint([]))

    def test_degraded_router_reruns_once(self):
        try:
            from pipeline import router
        except ModuleNotFoundError as error:
            if error.name == "anthropic": self.skipTest("anthropic SDK not installed")
            raise
        with tempfile.TemporaryDirectory() as tmp:
            condition = conditions.Condition("b", "B", kind="control")
            calls = []
            def fake_run(*args):
                calls.append(1)
                return {"condition": "b", "answer": "ok", "error": None,
                        "flags": ["retrieval_degraded"] if len(calls) == 1 else [],
                        "calls": [], "retrieval": None, "usage": {}, "latency_s": 0, "served_by": []}
            path = Path(tmp) / "run.jsonl"
            with patch.object(router.runner, "run", side_effect=fake_run):
                router.Router(None, conditions.Settings(), [condition], path).ask("question")
            rows = [json.loads(line) for line in path.read_text().splitlines()]
            self.assertEqual(len(rows), 2)
            self.assertFalse(rows[0]["preference_eligible"])
            self.assertEqual(rows[1]["rerun_of"], rows[0]["id"])
            self.assertTrue(rows[1]["preference_eligible"])


if __name__ == "__main__": unittest.main()
