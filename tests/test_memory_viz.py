import json
import shutil
import tempfile
import unittest
from pathlib import Path

from evals import memory_viz

EXAMPLE = Path(__file__).parents[1] / 'examples/synthetic/memory'


class MemoryVizTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.memory = self.tmp / 'memory'
        shutil.copytree(EXAMPLE, self.memory)
        self.view = memory_viz.load_view(self.memory)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_view_links_memories_to_clusters_without_problems(self):
        self.assertEqual(self.view['problems'], [])
        self.assertEqual(set(self.view['memories']['m_0003']['clusters']), {'general', 'c_research_career'})
        self.assertEqual(self.view['memories']['m_0002']['goal_ids'], ['m_0001'])
        self.assertIn('excerpt', self.view['memories']['m_0001']['evidence'][0])

    def test_view_reports_orphans_and_unknown_members(self):
        index = json.loads((self.memory / 'index.json').read_text())
        index['clusters'][1]['members'] = ['m_0001', 'm_9999']
        index['clusters'][0]['members'] = []
        (self.memory / 'index.json').write_text(json.dumps(index))
        problems = memory_viz.load_view(self.memory)['problems']
        self.assertTrue(any('m_9999' in p for p in problems))
        self.assertTrue(any('m_0003 is in no cluster' in p for p in problems))

    def test_feedback_is_validated_and_saved_without_touching_memory(self):
        before = {p.name: p.read_bytes() for p in self.memory.glob('*.json')}
        store = memory_viz.FeedbackStore(self.tmp / 'fb', self.view, 'p01')
        body = memory_viz.empty_feedback(self.view)
        body['memories'] = {'m_0001': {'rating': 'partly', 'comment': 'Decided already'}, 'm_0002': {}}
        body['clusters'] = {'c_research_career': {'belongs_together': 'mostly', 'misplaced': ['m_0003']}}
        body['overall'] = {'rating': 4, 'missing': 'My startup goal'}
        store.save(body)
        saved = json.loads((self.tmp / 'fb/memory-feedback.json').read_text())
        self.assertEqual(saved['participant'], 'p01')
        self.assertEqual(set(saved['memories']), {'m_0001'})
        self.assertEqual(saved['clusters']['c_research_career']['misplaced'], ['m_0003'])
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.memory.glob('*.json')})

        for bad in [{'memories': {'m_9999': {'rating': 'accurate'}}},
                    {'memories': {'m_0001': {'rating': 'great'}}},
                    {'clusters': {'nope': {'belongs_together': 'yes'}}},
                    {'clusters': {'general': {'misplaced': ['m_9999']}}},
                    {'overall': {'rating': 9}},
                    {'memory_fingerprint': 'other'}]:
            with self.assertRaises(ValueError):
                store.save({**memory_viz.empty_feedback(self.view), **bad})

    def test_feedback_for_another_build_is_refused(self):
        memory_viz.FeedbackStore(self.tmp / 'fb', self.view).save(memory_viz.empty_feedback(self.view))
        mems = json.loads((self.memory / 'memories.json').read_text())
        mems['m_0001']['content'] = 'Changed.'
        (self.memory / 'memories.json').write_text(json.dumps(mems))
        with self.assertRaises(ValueError):
            memory_viz.FeedbackStore(self.tmp / 'fb', memory_viz.load_view(self.memory))

    def test_page_embeds_data_safely(self):
        mems = json.loads((self.memory / 'memories.json').read_text())
        mems['m_0001']['content'] = '</script><script>alert(1)</script>'
        (self.memory / 'memories.json').write_text(json.dumps(mems))
        page = memory_viz.render_page(memory_viz.load_view(self.memory))
        self.assertNotIn('</script><script>alert', page)
        self.assertNotIn('/*__MEMORY_DATA__*/null', page)
        self.assertIn('"mode": "static"', page)


if __name__ == '__main__':
    unittest.main()
