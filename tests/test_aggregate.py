"""Synthetic integration checks; no participant data or paid calls."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

from evals import aggregate as agg
from evals.pairwise import allocate, PROTOCOL, CONDITIONS, PAIRS
from evals.statistics import fit, model, descriptive, score


class StatisticsTest(unittest.TestCase):
    def rows(self, repeats=10):
        rows = []
        for category in 'SHC':
            for a, b in PAIRS:
                for i in range(repeats):
                    left, right = (a, b) if i % 2 else (b, a)
                    # The last condition in the declared order is always preferred.
                    winner = max((a, b), key=CONDITIONS.index)
                    rows.append({'category': category, 'A': left, 'B': right,
                                 'outcome': 'A' if left == winner else 'B'})
        return rows

    def test_model_recovers_order_and_is_invariant_to_position_reversal(self):
        rows = self.rows()
        fitted = fit(rows)
        self.assertIsNotNone(fitted)
        self.assertEqual(sorted(range(4), key=lambda i: fitted['abilities'][i]), list(range(4)))
        flipped = [{**r, 'A': r['B'], 'B': r['A'], 'outcome': 'B' if r['outcome']=='A' else 'A'} for r in rows]
        other = fit(flipped)
        for x, y in zip(fitted['probabilities'], other['probabilities']):
            self.assertAlmostEqual(x, y, places=6)

    def test_symmetric_ties_have_no_fabricated_order_and_disconnected_refused(self):
        rows = [{**r, 'outcome': 'tie'} for r in self.rows(2)]
        self.assertTrue(all(abs(p-.5) < 1e-6 for p in fit(rows)['probabilities']))
        self.assertIsNone(fit(rows[:1]))
        result = model([rows, rows], 'SH', repetitions=10)
        for frequencies in result['rank_frequencies'].values():
            for v in frequencies:
                self.assertAlmostEqual(v, .25)
        self.assertEqual(model([rows], 'SH')['status'], 'insufficient_participants')

    def test_participants_equal_weight_and_skips_not_ties(self):
        def rows(outcome):
            return [{'category': c, 'A': 'goals_only', 'B': 'goals_rationale', 'outcome': outcome} for c in 'SH']
        participants = [rows('A')*50, rows('B')]
        result = next(r for r in descriptive(participants, 'SH') if r['left']=='goals_only' and r['right']=='goals_rationale')
        self.assertEqual(result['preference'], .5)
        self.assertEqual(result['participants'], 2)
        self.assertIsNone(score(rows('skip'), 'goals_only', 'goals_rationale', 'SH'))
        self.assertEqual(score(rows('tie'), 'goals_only', 'goals_rationale', 'SH'), .5)


class AggregateTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.path = self.study('p01')

    def tearDown(self):
        self.temp.cleanup()

    def study(self, person):
        path = self.root/person
        path.mkdir()
        spec = {k: 'test' for k in ('bank_hash', 'draft_prompt_hash', 'answer_prompt_hash', 'provider', 'endpoint')}
        spec.update(settings={'model': 'test'}, participant=person)
        cases = [{'id': f'{c}{i:02d}'} for c in 'SHC' for i in range(1, 13)]
        plan = allocate(cases, person)
        plan['cases_hash'] = agg.digest(cases)
        state = {'review_protocol': PROTOCOL, 'spec': spec, 'cases_hash': plan['cases_hash'],
                 'assignment_hash': agg.digest(plan), 'excluded': []}
        ratings = {'version': 2, 'protocol': PROTOCOL, 'design': 'full-48', 'reviewer_id': person,
                   'run_id': agg.digest(spec)+':'+plan['cases_hash']+':'+agg.digest(plan), 'total': 48,
                   'ratings': {r['id']: {'preference': 'tie', 'reviewed_at': '2026-11-04T00:00:00+00:00'} for r in plan['assignments']}}
        for name, data in [('state.json', state), ('ratings.json', ratings), ('assignment.private.json', plan),
                           ('researcher-key.json', {r['id']: {**r, 'record_id':'private-secret'} for r in plan['assignments']})]:
            agg.json_write(path/name, data)
        return path

    def test_versions_deduplication_privacy_and_actual_chart(self):
        out = self.root/'reports'
        link = agg.refresh([self.path, self.path], out, 'pilot', bootstrap=10)
        summary = agg.read(out/Path(link).parent/'summary.json')
        self.assertEqual(summary['completed_full_design_participants'], 1)
        self.assertEqual(summary['primary']['preference'], .5)
        self.assertIsNone(summary['primary']['interval_95'])
        svg = out/Path(link).parent/'goal_relevant.svg'
        ET.fromstring(svg.read_text())
        for file in (out/'versions').rglob('*'):
            if file.is_file():
                for secret in ('p01', 'private-secret', 'case_id', 'reviewer_id'):
                    self.assertNotIn(secret, file.read_text())
        self.assertEqual(link, agg.refresh([self.path], out, 'pilot', bootstrap=10))
        ratings = agg.read(self.path/'ratings.json')
        ratings['ratings']['comparison-001']['preference'] = 'A'
        agg.json_write(self.path/'ratings.json', ratings)
        self.assertNotEqual(link, agg.refresh([self.path], out, 'pilot', bootstrap=10))
        self.assertTrue((out/link).exists())

    def test_pending_does_not_make_fake_results_and_partial_excluded_from_inference(self):
        ratings = agg.read(self.path/'ratings.json')
        ratings['ratings'] = {'comparison-001': {'preference': 'skip'}}
        agg.json_write(self.path/'ratings.json', ratings)
        studies, pending, _ = agg.load_studies([self.path])
        report = agg.analyze(studies, pending, 'pilot', bootstrap=10)
        self.assertEqual(report['status'], 'interim')
        self.assertEqual(report['skips'], 1)
        self.assertEqual(report['completed_full_design_participants'], 0)
        (self.path/'ratings.json').unlink()
        self.assertIsNone(agg.refresh([self.path], self.root/'reports', 'pilot'))

    def test_incompatible_runs_and_forged_keys_rejected(self):
        other = self.study('p02')
        state = agg.read(other/'state.json')
        state['spec']['settings']['model'] = 'different'
        agg.json_write(other/'state.json', state)
        with self.assertRaisesRegex(ValueError, 'Incompatible'):
            agg.load_studies([self.path, other])
        key = agg.read(self.path/'researcher-key.json')
        key['comparison-001']['A'], key['comparison-001']['B'] = key['comparison-001']['B'], key['comparison-001']['A']
        agg.json_write(self.path/'researcher-key.json', key)
        with self.assertRaisesRegex(ValueError, 'differs'):
            agg.load_studies([self.path])

    def test_old_schema_cannot_merge(self):
        ratings = agg.read(self.path/'ratings.json')
        ratings['version'] = 1
        agg.json_write(self.path/'ratings.json', ratings)
        with self.assertRaisesRegex(ValueError, 'Unsupported'):
            agg.load_studies([self.path])
