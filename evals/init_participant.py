#!/usr/bin/env python3
"""Create a private participant workspace and audit supplied stores without model calls."""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path


def audit(path):
    root = Path(path).expanduser().resolve()
    memories = json.loads((root / 'memories.json').read_text())
    index = json.loads((root / 'index.json').read_text())
    meta = json.loads((root / 'meta.json').read_text())
    dates = sorted(e.get('date', e.get('stated_at', '')) for r in memories.values() for e in r.get('evidence', []) if e.get('date', e.get('stated_at')))
    return {'path': str(root), 'records': len(memories), 'clusters': len(index['clusters']),
            'cutoff': meta.get('cutoff'), 'budget_tokens': meta.get('budget_tokens'),
            'evidence_first': dates[0] if dates else None, 'evidence_last': dates[-1] if dates else None,
            'sha256': {name: hashlib.sha256((root/name).read_bytes()).hexdigest()
                       for name in ('memories.json', 'index.json', 'meta.json')}}


def memory_args(a, parser):
    if a.goals_rationale_memory and a.motivation_memory:
        parser.error('use only --goals-rationale-memory')
    if a.goals_only_memory and a.baseline_memory:
        parser.error('use only --goals-only-memory')
    goals_rationale=a.goals_rationale_memory or a.motivation_memory
    goals_only=a.goals_only_memory or a.baseline_memory
    if not goals_rationale:
        parser.error('--goals-rationale-memory is required')
    if a.motivation_memory or a.baseline_memory:
        print('deprecated: use --goals-rationale-memory and --goals-only-memory', file=sys.stderr)
    return goals_rationale, goals_only


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--participant', required=True)
    p.add_argument('--out', help='New participant workspace path (default: evals/private/PARTICIPANT)')
    p.add_argument('--goals-rationale-memory')
    p.add_argument('--goals-only-memory')
    p.add_argument('--motivation-memory', help=argparse.SUPPRESS)
    p.add_argument('--baseline-memory', help=argparse.SUPPRESS)
    a=p.parse_args()
    if not re.fullmatch(r'[a-zA-Z0-9_-]+', a.participant):
        p.error('participant must be a pseudonym containing letters, numbers, underscores or hyphens')
    goals_rationale,goals_only=memory_args(a,p)
    root=Path(a.out).expanduser().resolve() if a.out else Path(__file__).resolve().parent/'private'/a.participant
    if root.exists():
        p.error('participant directory already exists; refusing to overwrite')
    stores={'goals_rationale':audit(goals_rationale)}
    if goals_only: stores['goals_only']=audit(goals_only)
    warnings=[]
    for name,store in stores.items():
        if store['cutoff'] is None: warnings.append(name+': no explicit build cutoff; not a historical replay')
        if store['budget_tokens'] is None: warnings.append(name+': no persistent-memory budget configured')
    if 'goals_only' not in stores: warnings.append('goals-only memory missing; paired answers cannot yet be generated')
    elif any(stores['goals_only'][k]!=stores['goals_rationale'][k] for k in ['cutoff','budget_tokens']):
        warnings.append('conditions have mismatched cutoff or configured budget')
    root.mkdir(parents=True)
    for name in ['labels','logs','snapshots','review','ratings']: (root/name).mkdir()
    (root/'participant.json').write_text(json.dumps({'participant':a.participant,'status':'development_draft',
        'stores':stores,'warnings':warnings,'note':'Local audit only; no raw histories copied and no model calls made.'},indent=2))
    bank=json.loads((Path(__file__).parent/'question_bank.draft.json').read_text())
    (root/'labels/cases.draft.json').write_text(json.dumps(bank,indent=2))
    print(str(root))
    for warning in warnings: print('NOTE:',warning)


if __name__=='__main__': main()
