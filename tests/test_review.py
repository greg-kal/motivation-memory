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
