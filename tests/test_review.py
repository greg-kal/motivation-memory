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
                                      'acceptable_behavior':['secret rubric']}], self.rows('baseline'),
                                     self.rows('motivation'), 'p01', random.Random(3))
        self.assertEqual(set(bundle['cases'][0]), {'id','question','answers'})
        self.assertNotIn('private', str(bundle))
        self.assertNotIn('fingerprint', str(bundle))
        for side in ['A','B']:
            self.assertEqual(bundle['cases'][0]['answers'][side], key['cases']['c1'][side]['answer'])
    def test_settings_budgets_and_parse_errors_checked(self):
        cases=[{'id':'c1','question':'Question?'}]
        for field,value in [('parse_errors',['stage1']),('budget_tokens',900),('settings',{'fingerprint':'other'})]:
            right=self.rows('motivation');right[0][field]=value
            with self.assertRaises(ValueError): module.prepare(cases,self.rows('baseline'),right,'p01')
        with self.assertRaises(ValueError): module.prepare(cases,self.rows('baseline')*2,self.rows('motivation'),'p01')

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
                             {'index.html','reviews/session.json'})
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
    def test_question_bank_has_twelve_items_per_set(self):
        import json
        rows=json.loads((Path(__file__).parents[1]/'evals/question_bank.draft.json').read_text())
        self.assertEqual([r['id'] for r in rows],
                         [f'S{i:02d}' for i in range(1,13)]+[f'H{i:02d}' for i in range(1,13)]+
                         [f'C{i:02d}' for i in range(1,13)])
        self.assertTrue(all(r['status']=='placeholder_not_runnable' for r in rows[12:24]))
        self.assertEqual(sum('[' in r['question'] for r in rows[:12]+rows[24:]),1)
