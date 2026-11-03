#!/usr/bin/env python3
"""Generate answers for the requested study conditions with one matched runner."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import warnings


def questions(path):
    rows=json.loads(Path(path).read_text())
    if not isinstance(rows,list) or not rows: raise ValueError('Expected a nonempty case array')
    seen=set();prompts=set()
    for r in rows:
        if not isinstance(r.get('id'),str) or not isinstance(r.get('question'),str) or not r['question'].strip():
            raise ValueError('Each case needs id and question')
        if r['id'] in seen or r['question'] in prompts: raise ValueError('Duplicate case ID or question')
        if re.search(r'\[[^\[\](){}*+/<>=`]+\]', r['question']):
            raise ValueError('Replace bracketed placeholders before running')
        if r.get('status') not in ('approved_development','frozen_held_out'):
            raise ValueError('Set every case status to approved_development or frozen_held_out after review')
        missing_rubric = not r.get('acceptable_behavior') or not r.get('success_criteria')
        if r.get('status') == 'frozen_held_out' and missing_rubric:
            raise ValueError('frozen_held_out case '+r['id']+' needs acceptable_behavior and success_criteria')
        if r.get('status') == 'approved_development' and missing_rubric:
            warnings.warn('approved_development case '+r['id']+' has incomplete rubric', stacklevel=2)
        seen.add(r['id']);prompts.add(r['question'])
    return rows


def snapshot_args(a, parser):
    if a.goals_only_snapshot and a.baseline_snapshot: parser.error('use only --goals-only-snapshot')
    if a.goals_rationale_snapshot and a.motivation_snapshot: parser.error('use only --goals-rationale-snapshot')
    goals_only=a.goals_only_snapshot or a.baseline_snapshot
    goals_rationale=a.goals_rationale_snapshot or a.motivation_snapshot
    if not goals_only or not goals_rationale:
        parser.error('--goals-only-snapshot and --goals-rationale-snapshot are required')
    if a.baseline_snapshot or a.motivation_snapshot:
        print('deprecated: use --goals-only-snapshot and --goals-rationale-snapshot', file=sys.stderr)
    return goals_only, goals_rationale


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cases',required=True)
    p.add_argument('--goals-only-snapshot')
    p.add_argument('--goals-rationale-snapshot')
    p.add_argument('--baseline-snapshot',help=argparse.SUPPRESS)
    p.add_argument('--motivation-snapshot',help=argparse.SUPPRESS)
    p.add_argument('--no-clustering-snapshot',help='Optional ablation from the goal-understanding store')
    p.add_argument('--include-no-memory',action='store_true',help='Also answer with no personal memory')
    p.add_argument('--model',required=True)
    p.add_argument('--budget',type=int,required=True)
    p.add_argument('--log',required=True,help='New empty log directory, outside memory stores')
    p.add_argument('--effort',choices=['low','medium','high','xhigh','max'])
    p.add_argument('--backend',choices=['tinker','claude-code'],default='tinker',
                   help='tinker (default): Tinker API via pipeline/tinker.py; claude-code: claude -p')
    a=p.parse_args()
    goals_only,goals_rationale=snapshot_args(a,p)
    try: rows=questions(a.cases)
    except (ValueError,OSError) as error: p.error(str(error))
    if a.budget<=0: p.error('budget must be positive')
    log=Path(a.log).expanduser().resolve()
    if log.exists() and any(log.iterdir()): p.error('Log directory must be empty; preserve partial runs before retrying')
    snapshots=[('goals_only',goals_only),('goals_rationale',goals_rationale)]
    if a.no_clustering_snapshot: snapshots.append(('no_clustering',a.no_clustering_snapshot))
    for condition,snap in snapshots:
        root=Path(snap).expanduser().resolve()
        if not (root/'FROZEN').exists(): p.error(condition+' snapshot is not frozen')
        if json.loads((root/'index.json').read_text()).get('condition')!=condition: p.error('Snapshot condition mismatch')
    runner=Path(__file__).resolve().parents[1]/'.claude/skills/baseline-shared/eval_run.py'
    conditions=([('no_memory',None)] if a.include_no_memory else [])+snapshots
    for r in rows:
        for condition,snapshot in conditions:
            cmd=[sys.executable,str(runner),'ask','--prompt',r['question'],'--model',a.model,
                 '--budget',str(a.budget),'--log',str(log),'--backend',a.backend]
            if snapshot is not None: cmd+=['--snapshot',str(Path(snapshot).expanduser())]
            else: cmd+=['--no-memory']
            if a.effort: cmd+=['--effort',a.effort]
            print('Generating',r['id'],condition,flush=True)
            subprocess.run(cmd,check=True,stdout=subprocess.DEVNULL)
            result=json.loads((log/(condition+'.jsonl')).read_text().splitlines()[-1])
            if result.get('degraded'):
                print('Rerunning degraded retrieval once:',r['id'],condition,flush=True)
                subprocess.run(cmd,check=True,stdout=subprocess.DEVNULL)
    print('Complete. Package these logs with evals/prepare_review.py.')


if __name__=='__main__': main()
