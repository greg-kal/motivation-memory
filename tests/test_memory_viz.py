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

    def test_study_server_memory_tab_saves_into_study_folder(self):
        import io
        from types import SimpleNamespace as NS
        from evals import guided_server
        study = NS(memory=self.memory, out=self.tmp / 'study', state={'spec': {'participant': 'p01'}})
        store = guided_server.memory_store(study)
        self.assertEqual(store.path, self.tmp / 'study' / memory_viz.FEEDBACK_FILE)
        body = json.dumps({**memory_viz.empty_feedback(self.view), 'overall': {'rating': 5}}).encode()

        class Request:
            server = NS(server_port=1234)
            token, memory, path = 'tok', store, '/memory'
            headers = {'Host': '127.0.0.1:1234'}
            local_host = guided_server.Handler.local_host
            save_memory_feedback = guided_server.Handler.save_memory_feedback
            def send(self, status, body, kind=None, frame_ancestors=None):
                self.result = (status, body, frame_ancestors)
        request = Request()
        guided_server.Handler.do_GET(request)
        self.assertEqual((request.result[0], request.result[2]), (200, "'self'"))
        self.assertIn(b'"mode": "server"', request.result[1])
        request.path, request.rfile = '/api/feedback', io.BytesIO(body)
        request.headers = {**request.headers, 'Origin': 'http://127.0.0.1:1234', 'X-Feedback-Token': 'tok',
                           'Content-Length': str(len(body))}
        guided_server.Handler.do_POST(request)
        self.assertEqual(request.result[0], 200)
        self.assertEqual(json.loads(store.path.read_text())['participant'], 'p01')
        request.headers['X-Feedback-Token'] = 'wrong'
        guided_server.Handler.do_POST(request)
        self.assertEqual(request.result[0], 403)


if __name__ == '__main__':
    unittest.main()
