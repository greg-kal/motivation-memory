"""Design invariants, independent of model APIs or participant data."""
from collections import Counter, defaultdict
import unittest

from evals.pairwise import allocate, PAIRS, PRIMARY, rating_schema


class PairwiseTest(unittest.TestCase):
    def test_full_design_over_multiple_randomizations(self):
        cases = [{'id': f'{c}{i:02d}'} for c in 'SHC' for i in range(1, 13)]
        for seed in range(100):
            plan = allocate(cases, seed)
            self.assertEqual(plan, allocate(cases, seed))
            rows = plan['assignments']
            self.assertEqual(len(rows), 48)
            self.assertEqual(Counter(r['session'] for r in rows), {1: 24, 2: 24})
            self.assertEqual(len({(r['case_id'], tuple(sorted((r['A'], r['B'])))) for r in rows}), 48)
            counts = Counter(tuple(sorted((r['A'], r['B']))) for r in rows)
            for pair in PAIRS:
                self.assertEqual(counts[tuple(sorted(pair))], 18 if pair == PRIMARY else 6)
            by_case = defaultdict(list)
            for r in rows:
                by_case[r['case_id']].append(r)
            self.assertEqual(len(by_case), 36)
            for occurrences in by_case.values():
                self.assertLessEqual(len(occurrences), 2)
                self.assertEqual(len({r['session'] for r in occurrences}), len(occurrences))
            for category in 'SHC':
                for pair in PAIRS:
                    selected = [r for r in rows if r['category'] == category and {r['A'], r['B']} == set(pair)]
                    n = 8 if pair == PRIMARY and category in 'SH' else 2
                    self.assertEqual(len(selected), n)
                    self.assertEqual(sum(r['A'] == pair[0] for r in selected), n // 2)

    def test_reduced_sets_are_explicit_and_have_no_extra_judgments(self):
        cases = [{'id': f'H{i:02d}'} for i in range(1, 6)]
        plan = allocate(cases, 1)
        self.assertEqual(plan['design'], 'reduced-exploratory')
        self.assertEqual(len(plan['assignments']), 5)
        self.assertTrue(all(not r['supplemental'] for r in plan['assignments']))
        with self.assertRaises(ValueError):
            allocate(cases + cases, 1)

    def test_schema_separates_ties_skips_and_unanswered(self):
        schema = rating_schema([{'id': 'comparison-001'}])
        ratings = schema['properties']['ratings']
        self.assertFalse(ratings['additionalProperties'])
        self.assertNotIn('required', ratings)  # Partial exports are valid.
        self.assertEqual(ratings['properties']['comparison-001']['properties']['preference']['enum'],
                         ['A', 'B', 'tie', 'skip'])
