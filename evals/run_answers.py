#!/usr/bin/env python3
"""Generate one answer per finalized case per condition using the existing matched runner."""
import argparse
import json
from pathlib import Path
import subprocess
import sys


def questions(path):
    rows=json.loads(Path(path).read_text())
    if not isinstance(rows,list) or not rows: raise ValueError('Expected a nonempty case array')
    seen=set();prompts=set()
    for r in rows:
        if not isinstance(r.get('id'),str) or not isinstance(r.get('question'),str) or not r['question'].strip():
            raise ValueError('Each case needs id and question')
        if r['id'] in seen or r['question'] in prompts: raise ValueError('Duplicate case ID or question')
        if '[' in r['question'] or ']' in r['question']: raise ValueError('Replace bracketed placeholders before running')
        if r.get('status') not in ('approved_development','frozen_held_out'):
            raise ValueError('Set every case status to approved_development or frozen_held_out after review')
        seen.add(r['id']);prompts.add(r['question'])
    return rows


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cases',required=True)
    p.add_argument('--baseline-snapshot',required=True)
    p.add_argument('--motivation-snapshot',required=True)
    p.add_argument('--model',required=True)
    p.add_argument('--budget',type=int,required=True)
    p.add_argument('--log',required=True,help='New empty log directory, outside memory stores')
    p.add_argument('--effort',choices=['low','medium','high','xhigh','max'])
    a=p.parse_args()
    try: rows=questions(a.cases)
    except (ValueError,OSError) as error: p.error(str(error))
    if a.budget<=0: p.error('budget must be positive')
    log=Path(a.log).expanduser().resolve()
    if log.exists() and any(log.iterdir()): p.error('Log directory must be empty; preserve partial runs before retrying')
    for condition,snap in [('baseline',a.baseline_snapshot),('motivation',a.motivation_snapshot)]:
        root=Path(snap).expanduser().resolve()
        if not (root/'FROZEN').exists(): p.error(condition+' snapshot is not frozen')
        if json.loads((root/'index.json').read_text()).get('condition')!=condition: p.error('Snapshot condition mismatch')
    runner=Path(__file__).resolve().parents[1]/'.claude/skills/baseline-shared/eval_run.py'
    for r in rows:
        for condition,snapshot in [('baseline',a.baseline_snapshot),('motivation',a.motivation_snapshot)]:
            cmd=[sys.executable,str(runner),'ask','--snapshot',str(Path(snapshot).expanduser()),
                 '--prompt',r['question'],'--model',a.model,'--budget',str(a.budget),'--log',str(log)]
            if a.effort: cmd+=['--effort',a.effort]
            print('Generating',r['id'],condition,flush=True)
            subprocess.run(cmd,check=True,stdout=subprocess.DEVNULL)
    print('Complete. Package these logs with evals/prepare_review.py.')


if __name__=='__main__': main()
