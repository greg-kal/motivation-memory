import importlib.util
import random
import unittest
from pathlib import Path
spec = importlib.util.spec_from_file_location('prepare_review', Path(__file__).parents[1] / 'evals/prepare_review.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

class ReviewTest(unittest.TestCase):
    def rows(self, condition):
        return [{'request':'Question?', 'answer':'Answer ' + condition, 'condition':condition,
                 'settings':{'fingerprint':'matched'}, 'budget_tokens':800, 'parse_errors':[]}]
    def test_blinding_keeps_private_material_separate(self):
        bundle, key = module.prepare([{'id':'c1','question':'Question?','source_refs':['private'],
                                      'acceptable_behavior':['secret rubric']}], self.rows('goals_only'),
                                     self.rows('goals_rationale'), 'p01', random.Random(3))
        self.assertEqual(set(bundle['cases'][0]), {'id','question','answers'})
        self.assertNotIn('private', str(bundle))
        self.assertNotIn('fingerprint', str(bundle))
        for side in ['A','B']:
            self.assertEqual(bundle['cases'][0]['answers'][side], key['cases']['c1'][side]['answer'])
    def test_settings_budgets_and_parse_errors_checked(self):
        cases=[{'id':'c1','question':'Question?'}]
        for field,value in [('parse_errors',['stage1']),('budget_tokens',900),('settings',{'fingerprint':'other'})]:
            right=self.rows('goals_rationale');right[0][field]=value
            with self.assertRaises(ValueError): module.prepare(cases,self.rows('goals_only'),right,'p01')
        with self.assertRaises(ValueError): module.prepare(cases,self.rows('goals_only')*2,self.rows('goals_rationale'),'p01')

    def test_legacy_log_conditions_are_accepted(self):
        _, key = module.prepare([{'id':'c1','question':'Question?'}], self.rows('baseline'),
                                self.rows('motivation'), 'p01', random.Random(3))
        self.assertEqual({key['cases']['c1']['A']['condition'],key['cases']['c1']['B']['condition']},
                         {'goals_only','goals_rationale'})

class LocalWorkflowTest(unittest.TestCase):
    def load(self,name):
        s=importlib.util.spec_from_file_location(name,Path(__file__).parents[1]/'evals'/(name+'.py'))
        m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
    def test_local_server_copies_only_blinded_projection(self):
        import tempfile,json
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); source=root/'private';source.mkdir();site=root/'site';site.mkdir()
            (source/'researcher-key.json').write_text('secret condition labels')
            review={'version':1,'run_id':'r','reviewer_id':'p','secret':'not for reviewer','cases':[
                {'id':'c','question':'Q?','answers':{'A':'one','B':'two'},'rubric':'private'}]}
            (source/'review.json').write_text(json.dumps(review))
            route=self.load('serve_review').prepare_site(site,source/'review.json')
            self.assertEqual(route,'/?review=session')
            self.assertEqual({str(p.relative_to(site)) for p in site.rglob('*') if p.is_file()},
                             {'index.html','answer-markdown.js','reviews/session.json'})
            result=json.loads((site/'reviews/session.json').read_text())
            self.assertNotIn('secret',result);self.assertNotIn('rubric',result['cases'][0])
    def test_answer_generation_rejects_unreviewed_or_placeholder_cases(self):
        import tempfile,json
        module=self.load('run_answers')
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'cases.json'
            for status,question in [('pending','Question?'),('approved_development','What about [activity]?')]:
                p.write_text(json.dumps([{'id':'c','status':status,'question':question}]))
                with self.assertRaises(ValueError):module.questions(p)
            p.write_text(json.dumps([{'id':'c','status':'approved_development','question':'Question?'}]))
            self.assertEqual(len(module.questions(p)),1)
            p.write_text(json.dumps([{'id':'c','status':'approved_development',
                                      'question':'What does `[x * 2 for x in range(4)]` return?'}]))
            self.assertEqual(len(module.questions(p)),1)
            p.write_text(json.dumps([{'id':'c','status':'frozen_held_out','question':'Question?',
                                      'acceptable_behavior':[],'success_criteria':[]}]))
            with self.assertRaises(ValueError):module.questions(p)
            p.write_text(json.dumps([{'id':'c','status':'frozen_held_out','question':'Question?',
                                      'acceptable_behavior':['grounded'],'success_criteria':['use rationale']}]))
            self.assertEqual(len(module.questions(p)),1)
    def test_question_bank_has_twelve_items_per_set(self):
        import json
        rows=json.loads((Path(__file__).parents[1]/'evals/question_bank.draft.json').read_text())
        self.assertEqual([r['id'] for r in rows],
                         [f'S{i:02d}' for i in range(1,13)]+[f'H{i:02d}' for i in range(1,13)]+
                         [f'C{i:02d}' for i in range(1,13)])
        self.assertTrue(all(r['status']=='placeholder_not_runnable' for r in rows[12:24]))
        self.assertEqual(sum('[' in r['question'] for r in rows[:12]+rows[24:]),1)
        self.assertTrue(all(r.get('construct_fit') in {'in_scope','beyond_construct'} for r in rows[:24]))
        self.assertTrue(all(isinstance(r.get('construct_note'),str) and r['construct_note'] for r in rows[:24]))
        self.assertTrue(all(r['construct_fit']=='in_scope' for r in rows[:24]))
        self.assertTrue(all(r['status']=='draft_fixed_prompt' for r in rows[:12]))
        self.assertTrue(all('[' in r['question'] for r in rows[12:24]))
        for name in ('evals/question_bank.draft.md',):
            text=(Path(__file__).parents[1]/name).read_text()
            self.assertTrue(all(r['question'] in text for r in rows), name)
        self.assertTrue(all('success_criteria' in r for r in rows))

    def test_deprecated_cli_flags_resolve_to_current_inputs(self):
        import argparse
        from types import SimpleNamespace
        init=self.load('init_participant'); run=self.load('run_answers'); parser=argparse.ArgumentParser()
        memories=SimpleNamespace(goals_rationale_memory=None,goals_only_memory=None,
                                 motivation_memory='old-rationale',baseline_memory='old-goals')
        snapshots=SimpleNamespace(goals_rationale_snapshot=None,goals_only_snapshot=None,
                                  motivation_snapshot='old-rationale-snap',baseline_snapshot='old-goals-snap')
        self.assertEqual(init.memory_args(memories,parser),('old-rationale','old-goals'))
        self.assertEqual(run.snapshot_args(snapshots,parser),('old-goals-snap','old-rationale-snap'))
