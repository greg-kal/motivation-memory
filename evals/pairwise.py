"""Frozen, blinded allocation for the four-condition preference study."""
import itertools
import random

PROTOCOL = 'pairwise-48-v1'
CONDITIONS = ('no_memory', 'goals_only', 'goals_rationale', 'no_clustering')
PAIRS = list(itertools.combinations(CONDITIONS, 2))
PRIMARY = ('goals_only', 'goals_rationale')


def rating_schema(reviews):
    return {
        '$schema': 'https://json-schema.org/draft/2020-12/schema',
        'title': 'Pairwise preference export v2', 'type': 'object',
        'required': ['version', 'protocol', 'design', 'reviewer_id', 'run_id', 'total', 'ratings'],
        'additionalProperties': False,
        'properties': {'version': {'const': 2}, 'protocol': {'const': PROTOCOL},
            'design': {'enum': ['full-48', 'reduced-exploratory']},
            'reviewer_id': {'type': 'string'}, 'run_id': {'type': 'string'},
            'total': {'const': len(reviews)},
            'ratings': {'type': 'object', 'additionalProperties': False,
                'properties': {r['id']: {'type': 'object', 'additionalProperties': False,
                    'required': ['preference', 'reviewed_at'], 'properties': {
                        'preference': {'enum': ['A', 'B', 'tie', 'skip']},
                        'reviewed_at': {'type': 'string', 'format': 'date-time'}}} for r in reviews}}}}


def allocate(cases, seed):
    """48 judgments for 12 S/12 H/12 C; reduced sets use base comparisons only.

    Seed and full assignment remain private. Reduced sets are exploratory and do
    not claim full coverage. Assign before seeing outputs, never replace failures.
    """
    rng = random.Random(seed)
    groups = {c: [] for c in 'SHC'}
    ids = [q['id'] for q in cases]
    if len(ids) != len(set(ids)):
        raise ValueError('Duplicate question IDs')
    for cid in ids:
        if cid[:1] not in groups:
            raise ValueError('Expected S, H or C question IDs')
        groups[cid[0]].append(cid)
    full = all(len(g) == 12 for g in groups.values())
    assignments = []
    for category, ids in groups.items():
        rng.shuffle(ids)
        pairs = PAIRS.copy()
        rng.shuffle(pairs)
        # The two base occurrences of every pair have opposite answer positions.
        sides = {pair: rng.randrange(2) for pair in PAIRS}
        base = []
        for i, cid in enumerate(ids):
            pair = pairs[i % 6]
            cycle = i // 6
            left, right = pair if (sides[pair] + cycle) % 2 == 0 else pair[::-1]
            row = {'case_id': cid, 'category': category, 'session': cycle % 2 + 1,
                   'A': left, 'B': right, 'supplemental': False}
            base.append(row)
        assignments.extend(base)
        if full and category in 'SH':
            for session in (1, 2):
                eligible = [r for r in base if r['session'] == session
                            and {r['A'], r['B']} != set(PRIMARY)]
                for row in rng.sample(eligible, 3):
                    assignments.append({'case_id': row['case_id'], 'category': category,
                                        'session': 3-session, 'A': PRIMARY[0], 'B': PRIMARY[1],
                                        'supplemental': True})
            extra = [r for r in assignments if r['category'] == category and r['supplemental']]
            for row in rng.sample(extra, 3):
                row['A'], row['B'] = row['B'], row['A']
    rng.shuffle(assignments)
    # Randomize which of the two balanced blocks appears first.
    if rng.randrange(2):
        for row in assignments:
            row['session'] = 3-row['session']
    assignments.sort(key=lambda r: r['session'])
    for i, row in enumerate(assignments):
        row['id'] = f'comparison-{i+1:03d}'
    return {'version': 1, 'protocol': PROTOCOL, 'seed': seed,
            'design': 'full-48' if full else 'reduced-exploratory',
            'assignments': assignments}
