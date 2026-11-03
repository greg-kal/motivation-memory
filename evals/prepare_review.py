#!/usr/bin/env python3
"""Package matched runner logs into a blinded review bundle and a separate answer key."""
import argparse
import json
import random
import secrets
import sys
from pathlib import Path

ALIASES = {'baseline':'goals_only', 'motivation':'goals_rationale'}


def canonical_rows(rows):
    warned=False
    out=[]
    for row in rows:
        row=dict(row)
        if row.get('condition') in ALIASES:
            row['condition']=ALIASES[row['condition']]
            warned=True
        out.append(row)
    if warned:
        print('deprecated: legacy log conditions were read using current names',file=sys.stderr)
    return out


def prepare(cases, left, right, reviewer, rng=None):
    left, right = canonical_rows(left), canonical_rows(right)
    rng = rng or random.SystemRandom()
    if not cases or not isinstance(cases, list):
        raise ValueError('cases must be a non-empty list')
    def index(rows):
        result = {}
        for row in rows:
            prompt = row['request']
            if prompt in result:
                if not result[prompt].get('degraded') or result[prompt].get('_retried'):
                    raise ValueError('Duplicate request in logs; use one run per request per bundle')
                if result[prompt]['settings']['fingerprint'] != row['settings']['fingerprint']:
                    raise ValueError('Retry settings mismatch')
                row = dict(row)
                row['_retried'] = True
            result[prompt] = row
        return result
    sides = [index(left), index(right)]
    run_id = secrets.token_hex(8)
    bundle = {'version': 1, 'run_id': run_id, 'reviewer_id': reviewer, 'demo': False, 'cases': []}
    key = {'version': 1, 'run_id': run_id, 'cases': {}}
    seen = set()
    for case in cases:
        cid, prompt = case['id'], case['question']
        if cid in seen:
            raise ValueError('Duplicate case ID')
        seen.add(cid)
        rows = [side[prompt] for side in sides]
        if rows[0]['settings']['fingerprint'] != rows[1]['settings']['fingerprint']:
            raise ValueError('Model/settings mismatch for ' + cid)
        if rows[0]['budget_tokens'] != rows[1]['budget_tokens']:
            raise ValueError('Retrieval budget mismatch for ' + cid)
        if rows[0]['condition'] == rows[1]['condition']:
            raise ValueError('Expected two different conditions')
        if any(row.get('parse_errors') for row in rows):
            raise ValueError('Retrieval parse error for ' + cid)
        if any(row.get('degraded') for row in rows):
            raise ValueError('Degraded retrieval for ' + cid + '; exclude and rerun once')
        if any(not isinstance(row.get('answer'), str) or not row['answer'].strip() for row in rows):
            raise ValueError('Missing answer for ' + cid)
        rng.shuffle(rows)
        bundle['cases'].append({'id': cid, 'question': prompt,
                                'answers': {'A': rows[0]['answer'], 'B': rows[1]['answer']}})
        key['cases'][cid] = {'case': case, 'A': rows[0], 'B': rows[1]}
    rng.shuffle(bundle['cases'])
    return bundle, key


def read_logs(path):
    return [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cases', required=True)
    p.add_argument('--left-log', required=True)
    p.add_argument('--right-log', required=True)
    p.add_argument('--reviewer', required=True, help='Pseudonym; bundle must contain only this person’s cases')
    p.add_argument('--out', required=True)
    a = p.parse_args()
    bundle, key = prepare(json.loads(Path(a.cases).read_text()), read_logs(a.left_log), read_logs(a.right_log), a.reviewer)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for name in ('review.json', 'researcher-key.json'):
        if (out / name).exists():
            raise SystemExit('Refusing to overwrite existing review files')
    (out / 'review.json').write_text(json.dumps(bundle, indent=2))
    (out / 'researcher-key.json').write_text(json.dumps(key, indent=2))
    print('Created review.json for the participant; keep researcher-key.json separate.')


if __name__ == '__main__':
    main()
