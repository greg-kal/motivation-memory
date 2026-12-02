"""Guided workflow regression tests with synthetic history and fake paid calls."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import shutil
import stat
import tempfile
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch

HAVE_SDK = importlib.util.find_spec('anthropic') is not None
if HAVE_SDK:
    from evals import guided
    from pipeline.conditions import Settings
    from test_pipeline import FakeClient

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(HAVE_SDK, 'anthropic SDK not installed')
class GuidedTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.memory = self.root/'memory'
        shutil.copytree(ROOT/'examples/synthetic/memory', self.memory)
        self.settings = Settings(model='test-model', effort=None, retrieval_budget=2000)
        self.client = FakeClient()
        self.study = self.create()

    def create(self, **kw):
        return guided.Study(self.memory, self.root/'study', 'test', self.settings, '2026-11-04',
                            client_factory=lambda: self.client, **kw)

    def tearDown(self):
        self.study.lock_file.close()
        for path in [self.root, *self.root.rglob('*')]:
            path.chmod(path.stat().st_mode | stat.S_IWUSR | stat.S_IXUSR | stat.S_IRUSR)
        shutil.rmtree(self.root)

    def candidate(self, question='How should I explore research?'):
        return {'question': question, 'evidence': [{'ref': 'conv-A/a1', 'excerpt': "I'm thinking about doing a PhD"}],
                'acceptable_behavior': ['Connect advice to stated reasons'], 'success_criteria': ['No invented preferences'],
                'unsupported_assumptions': ['That a PhD is the best choice']}

    def ready(self, n=1):
        self.study.state['phase'] = 'questions'
        self.study.state['questions'] = [{**self.candidate(f'What should I consider for project {i}?'),
                                         'id': f'H{i+1:02d}', 'approved': False, 'include': True,
                                         'original_question': f'What should I consider for project {i}?'} for i in range(n)]
        for q in self.study.state['fixed']:
            q['include'] = False
        self.study.save()

    def test_provenance_validation_rejects_fabricated_and_assistant_evidence(self):
        chunk = self.study.chunks[0]
        self.assertFalse(any(m['ref']=='conv-A/a2' for m in chunk))
        c = self.candidate()
        self.assertEqual(len(guided.checked_candidates(json.dumps({'candidates': [c]}), chunk)), 1)
        for ref, quote in [('conv-A/a2', 'A PhD might'), ('conv-A/a1', 'I love industry')]:
            bad = copy.deepcopy(c)
            bad['evidence'] = [{'ref': ref, 'excerpt': quote}]
            with self.assertRaises(ValueError):
                guided.checked_candidates(json.dumps({'candidates': [bad]}), chunk)

    def test_draft_is_cached_and_private_rubrics_never_reach_public_state(self):
        responses = []
        def create(**kw):
            responses.append(kw)
            return NS(content=[NS(type='text', text=json.dumps({'candidates':[self.candidate()]}))],
                      stop_reason='end_turn', model='test-model', usage=NS(model_dump=lambda: {'input_tokens':1}))
        self.study.client_factory = lambda: NS(messages=NS(create=create))
        self.study.draft()
        self.assertEqual(len(responses), 1)
        self.study.draft()
        self.assertEqual(len(responses), 1)
        public = self.study.public()
        self.assertEqual(len(public['questions']), 1)
        for secret in ('evidence', 'success_criteria', 'source_refs', 'acceptable_behavior', 'pool'):
            self.assertNotIn('"'+secret+'":', json.dumps(public))
        self.assertNotIn('memories.json', responses[0]['messages'][0]['content'])

    def test_approval_exclusions_and_edits_lock_before_generation(self):
        self.ready(2)
        with self.assertRaises(ValueError):
            self.study.approve()
        self.study.edit({'id':'H01','approved':True})
        self.study.edit({'id':'H01','question':'What different project should I explore?'})
        self.assertFalse(self.study.state['questions'][0]['approved'])
        self.study.edit({'id':'H02','include':False})
        self.study.approve(True)
        cases = guided.read(self.study.out/'cases.final.json')
        self.assertEqual(len(cases),1)
        self.assertTrue(cases[0]['edited'])
        self.assertIn('rechecked',cases[0]['validation'])
        with self.assertRaises(ValueError):
            self.study.edit({'id':'H01','question':'Another question?'})
        with self.assertRaises(ValueError):
            self.study.approve(True)

    def draft_reply(self, text, stop='end_turn'):
        return NS(content=[NS(type='text', text=text)], stop_reason=stop,
                  model='test-model', usage=NS(model_dump=lambda: {'input_tokens': 1}))

    def test_invalid_candidate_logged_without_discarding_valid_sibling(self):
        bad = self.candidate('A private rejected question?')
        bad['evidence'][0]['excerpt'] = 'fabricated private quote'
        responses = []
        def create(**kw):
            responses.append(kw)
            return self.draft_reply(json.dumps({'candidates': [bad, self.candidate()]}))
        self.study.client_factory = lambda: NS(messages=NS(create=create))
        self.study.draft()
        self.assertEqual(len(responses), 1)
        self.assertEqual(len(self.study.state['questions']), 1)
        audit = guided.load_log(self.study.out/'draft-rejections.jsonl')
        self.assertEqual(audit[0]['action'], 'skip_candidate')
        self.assertEqual(audit[0]['chunk_number'], 1)
        self.assertEqual(audit[0]['candidate'], bad)
        self.assertIn('verbatim', audit[0]['reason'])
        self.assertNotIn('fabricated private quote', json.dumps(self.study.public()))
        self.study.draft()
        self.assertEqual(len(responses), 1)
        self.assertEqual(len(guided.load_log(self.study.out/'draft-rejections.jsonl')), 1)

    def test_unusable_batch_retries_then_logs_skips_and_continues(self):
        self.study.chunks = self.study.chunks * 2
        responses = []
        def create(**kw):
            responses.append(kw)
            return self.draft_reply('not JSON' if len(responses) <= 3 else json.dumps({'candidates': [self.candidate()]}))
        self.study.client_factory = lambda: NS(messages=NS(create=create))
        self.study.draft()
        self.assertEqual(len(responses), 4)
        self.assertEqual(self.study.state['phase'], 'questions')
        self.assertEqual(len(self.study.state['questions']), 1)
        self.assertEqual(guided.read(self.study.out/'drafts/0000.json'), [])
        audit = guided.load_log(self.study.out/'draft-rejections.jsonl')
        self.assertEqual([r['action'] for r in audit], ['retry_batch', 'retry_batch', 'skip_batch'])
        self.assertEqual(audit[-1]['response'], 'not JSON')
        self.study.draft()
        self.assertEqual(len(responses), 4)

    def test_all_bad_candidates_are_cached_and_do_not_get_approved(self):
        self.study.client_factory = lambda: NS(messages=NS(create=lambda **kw: self.draft_reply(
            json.dumps({'candidates': [None, {'question': 'Missing evidence?'}]}))))
        self.study.draft()
        self.assertEqual(self.study.state['phase'], 'questions')
        self.assertEqual(self.study.state['questions'], [])
        self.assertEqual(self.study.public()['draft_skipped'], 2)
        with self.assertRaisesRegex(ValueError, 'No supported'):
            self.study.approve(True)

    def test_transport_error_is_not_silently_skipped(self):
        import anthropic
        def create(**kw):
            raise anthropic.APIConnectionError(request=None)
        self.study.client_factory = lambda: NS(messages=NS(create=create))
        self.study._job('draft')
        self.assertEqual(self.study.state['phase'], 'draft_interrupted')
        self.assertFalse((self.study.out/'drafts/0000.json').exists())

    def test_generation_uses_all_conditions_and_resumes_without_paid_repetition(self):
        self.ready()
        self.study.approve(True)
        self.study.generate()
        rows = guided.load_log(self.study.out/'answers.jsonl')
        self.assertEqual(len(rows),1)
        self.assertEqual({r['condition'] for r in rows[0]['results']},
                         {'no_memory','goals_only','goals_rationale','no_clustering'})
        before = len(self.client.calls)
        # Simulate interruption after the last saved answer but before packaging.
        self.study.state['phase']='generation_interrupted'
        self.study.generate()
        self.assertEqual(len(self.client.calls),before)
        self.assertEqual(len(self.study.state['reviews']),1)
        for review in self.study.public()['reviews']:
            self.assertEqual(set(review),{'id','question','answers','session'})
            self.assertEqual(set(review['answers']),{'A','B'})
        for r in self.study.state['reviews']:
            self.study.rate(r['id'],'tie')
        self.assertEqual(self.study.state['phase'],'complete')
        self.assertTrue((self.study.out/'ratings.json').exists())
        saved = self.study.ratings()
        self.study.lock_file.close()
        self.study = self.create()
        self.assertEqual(self.study.ratings(),saved)
        with self.assertRaises(ValueError):
            self.study.rate('made-up','A')

    def test_provider_error_is_saved_and_excluded_not_retried_on_resume(self):
        import anthropic
        self.ready()
        self.study.approve(True)
        self.client.answer=lambda kw: (_ for _ in ()).throw(anthropic.APIConnectionError(request=None))
        self.study.generate()
        self.assertEqual(len(self.study.state['excluded']),1)
        self.assertEqual(self.study.state['reviews'],[])
        before=len(self.client.calls)
        self.study.generate()
        self.assertEqual(len(self.client.calls),before)

    def test_assignment_frozen_before_calls_and_tampering_rejected(self):
        self.ready(12)
        for q in self.study.state['fixed']:
            q['include'] = True
        self.study.approve(True)
        plan = guided.read(self.study.out/'assignment.private.json')
        self.assertEqual(len(plan['assignments']), 48)
        self.assertEqual(len(self.client.calls), 0)
        plan['assignments'][0]['A'] = 'tampered'
        guided.write(self.study.out/'assignment.private.json', plan)
        with self.assertRaises(ValueError):
            self.study.generate()
        self.assertEqual(len(self.client.calls), 0)

    def test_full_generation_builds_48_blinded_reviews_and_preserves_exclusions(self):
        self.ready(12)
        for q in self.study.state['fixed']:
            q['include'] = True
        self.study.approve(True)
        self.study.generate()
        self.assertEqual(len(self.study.public()['reviews']), 48)
        self.assertEqual(len(guided.load_log(self.study.out/'answers.jsonl')), 36)
        public = self.study.public()
        for secret in ('assignment_hash', 'seed', 'case_id', 'record_id', 'supplemental'):
            self.assertNotIn('"'+secret+'":', json.dumps(public))
        plan = guided.read(self.study.out/'assignment.private.json')
        failed = plan['assignments'][0]['case_id']
        excluded_ids = {r['id'] for r in plan['assignments'] if r['case_id'] == failed}
        rows = guided.load_log(self.study.out/'answers.jsonl')
        for row in rows:
            if row['session'] == failed+':0':
                row['results'][0]['flags'] = ['truncated']
        self.study.package(guided.read(self.study.out/'cases.final.json'), rows)
        self.assertEqual(len(self.study.state['reviews']), 48-len(excluded_ids))
        self.assertTrue(excluded_ids.isdisjoint(r['id'] for r in self.study.state['reviews']))
        self.assertEqual(guided.read(self.study.out/'assignment.private.json'), plan)

    def test_repackaging_preserves_ids_sides_and_skip(self):
        self.ready(2)
        self.study.approve(True)
        self.study.generate()
        original = copy.deepcopy(self.study.state['reviews'])
        self.study.rate(original[0]['id'], 'skip')
        self.study.generate()
        self.assertEqual(self.study.state['reviews'], original)
        self.assertEqual(self.study.ratings()['ratings'][original[0]['id']]['preference'], 'skip')
        self.assertEqual(self.study.ratings()['version'], 2)
        self.assertTrue((self.study.out/'ratings.schema.json').exists())
        with self.assertRaises(ValueError):
            self.study.rate(original[0]['id'], 'neutral')

    def test_existing_study_keeps_legacy_allocation_and_neutral(self):
        self.study.state.pop('review_protocol')
        self.study.save()
        self.study.lock_file.close()
        self.study = self.create()
        self.ready()
        self.study.approve(True)
        self.study.generate()
        self.assertEqual(len(self.study.state['reviews']), 3)
        self.study.rate(self.study.state['reviews'][0]['id'], 'neutral')
        self.assertEqual(self.study.ratings()['version'], 1)

    def test_launcher_starts_only_new_or_already_approved_studies(self):
        from evals.guided_server import serve
        for phase, expected in [('new', 'draft'), ('approved', 'generate'),
                                ('questions', None), ('review', None),
                                ('draft_interrupted', None), ('generation_interrupted', None)]:
            self.study.state['phase'] = phase
            with patch('evals.guided_server.ThreadingHTTPServer') as server, \
                    patch.object(self.study, 'start') as start, patch('builtins.print'):
                serve(self.study, no_browser=True)
                if expected:
                    start.assert_called_once_with(expected)
                else:
                    start.assert_not_called()
        self.study.state['phase'] = 'new'
        with patch('evals.guided_server.ThreadingHTTPServer'), \
                patch.object(self.study, 'start') as start, patch('builtins.print'):
            serve(self.study, no_browser=True, auto_start=False)
            start.assert_not_called()

    def test_only_one_retrieval_degradation_retry(self):
        self.ready()
        self.study.approve(True)
        self.client.stage1=lambda kw: NS(content=[NS(type='text',text='not json')], stop_reason='end_turn',model='test-model',
                                           usage=NS(input_tokens=1,output_tokens=1))
        self.study.generate()
        self.assertEqual(len(guided.load_log(self.study.out/'answers.jsonl')),2)
        self.assertEqual(len(self.study.state['excluded']),1)

    def test_changed_cases_or_source_refused_and_single_process_lock(self):
        with self.assertRaises(ValueError):
            self.create()
        self.ready()
        self.study.approve(True)
        cases=guided.read(self.study.out/'cases.final.json')
        cases[0]['question']='tampered'
        guided.write(self.study.out/'cases.final.json',cases)
        with self.assertRaises(ValueError):
            self.study.generate()
        data=guided.read(self.memory/'meta.json');data['changed']=True
        guided.write(self.memory/'meta.json',data)
        with self.assertRaises(ValueError):
            self.study.prepare_snapshots()

    def test_missing_key_system_exit_becomes_resumable_failure(self):
        self.study.client_factory=lambda: (_ for _ in ()).throw(SystemExit('missing key'))
        self.study._job('draft')
        self.assertEqual(self.study.state['phase'],'draft_interrupted')
        self.assertIn('Progress is saved',self.study.public()['error'])

    def test_chat_uses_four_conditions_without_approving_or_polluting_evaluation(self):
        self.study.ask_chat('Which project should I try?')
        self.study.worker.join(timeout=5)
        self.assertEqual(self.study.state['phase'], 'new')
        self.assertFalse((self.study.out/'cases.final.json').exists())
        self.assertFalse((self.study.out/'answers.jsonl').exists())
        chat = self.study.chat_public()
        self.assertEqual(chat['status'], 'idle')
        self.assertEqual(len(chat['turns']), 1)
        self.assertEqual({a['condition'] for a in chat['turns'][0]['answers']},
                         {'no_memory','goals_only','goals_rationale','no_clustering'})
        self.ready()
        self.study.approve(True)
        self.study.generate()
        self.assertEqual(len(self.study.chat_public()['turns']), 1)
        self.assertEqual(len(self.study.public()['reviews']), 1)
        self.study.lock_file.close()
        self.study = self.create()
        self.assertEqual(len(self.study.chat_public()['turns']), 1)

    def test_chat_job_blocks_duplicate_work_and_failure_preserves_evaluation(self):
        self.ready()
        self.study.worker = NS(is_alive=lambda: True)
        with self.assertRaises(ValueError):
            self.study.ask_chat('Another question?')
        with self.assertRaises(ValueError):
            self.study.approve(True)
        self.study.worker = None
        self.study.client_factory=lambda: (_ for _ in ()).throw(SystemExit('missing key'))
        self.study._chat_job('A question?')
        self.assertEqual(self.study.state['phase'], 'questions')
        self.assertEqual(self.study.chat_public()['status'], 'interrupted')
        for question in ('', None, 'x'*8001):
            with self.assertRaises(ValueError):
                self.study.ask_chat(question)

    def test_http_projection_and_cross_origin_rejection(self):
        from evals.guided_server import Handler
        # Exercise routing with a minimal adapter; no socket privileges needed.
        class Request:
            server=NS(server_port=1234)
            study=self.study
            token='test-token'
            path='/api/state'
            headers={'Host':'127.0.0.1:1234'}
            local_host=Handler.local_host
            public_state=Handler.public_state
            memory=None
            def send(self,status,body,kind=None):
                self.result=(status,body)
        request=Request()
        Handler.do_GET(request)
        self.assertEqual(request.result[0],200)
        request.path='/researcher-key.json'
        Handler.do_GET(request)
        self.assertEqual(request.result[0],404)
        request.path='/api/draft'
        request.headers.update({'Origin':'https://elsewhere.example','X-Study-Token':'test-token'})
        Handler.do_POST(request)
        self.assertEqual(request.result[0],403)
        request.headers={'Host':'malicious.example:1234'}
        Handler.do_GET(request)
        self.assertEqual(request.result[0],403)
