"""Build memory, then automatically open question approval and evaluation.

python -m pipeline.study --export ~/Downloads/conversations.json \
    --memory ~/memory-study/p01 --participant p01
Omit --export to evaluate a completed memory without rebuilding it.
"""
import argparse
from pathlib import Path
import re

from pipeline import ingest
from evals import guided


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--export', nargs='+', help='Conversation export(s); omit for an existing completed memory')
    p.add_argument('--memory', required=True, help='Memory build output, separate from the study folder')
    p.add_argument('--participant', required=True, help='Stable coded participant ID, e.g. p01')
    p.add_argument('--study-dir', help='Private evaluation folder; default: evals/private/PARTICIPANT/guided')
    p.add_argument('--model', help='Override the build/answer model; otherwise inherit defaults or existing build model')
    p.add_argument('--effort', choices=['none', 'low', 'medium', 'high', 'xhigh', 'max'])
    p.add_argument('--workers', type=int, default=4, help='Parallel memory extraction calls')
    p.add_argument('--cutoff', help='Optional history cutoff for a new build')
    p.add_argument('--retrieval-budget', type=int, default=2000)
    p.add_argument('--port', type=int, default=0)
    p.add_argument('--no-browser', action='store_true')
    a = p.parse_args(argv)
    if not re.fullmatch(r'[A-Za-z0-9_-]+', a.participant):
        p.error('Use a coded ID with letters, numbers, underscores or hyphens')
    if a.workers < 1 or a.retrieval_budget < 1:
        p.error('workers and retrieval-budget must be positive')
    if a.cutoff and not a.export:
        p.error('--cutoff applies to building from --export, not an existing memory')
    memory = Path(a.memory).expanduser().resolve()
    study = Path(a.study_dir).expanduser().resolve() if a.study_dir else guided.ROOT/'evals/private'/a.participant/'guided'
    if memory == study or memory in study.parents or study in memory.parents:
        p.error('Memory and evaluation folders must be separate')
    if guided.ROOT == study or guided.ROOT in study.parents:
        if guided.ROOT/'evals/private' not in study.parents:
            p.error('Study folder must be under evals/private or outside the repository')
    shared = []
    for flag, value in [('--model', a.model), ('--effort', a.effort)]:
        if value is not None:
            shared += [flag, value]
    if a.export:
        build = ['--export', *a.export, '--out', str(memory), '--condition', 'goals_rationale',
                 '--workers', str(a.workers), *shared]
        if a.cutoff:
            build += ['--cutoff', a.cutoff]
        print('Building memory. On success, question drafting and the local evaluation app start automatically.', flush=True)
        status = ingest.main(build)
        if status != 0:
            return status
    else:
        required = ['memories.json', 'index.json', 'meta.json', 'archive/batches']
        if not all((memory/name).exists() for name in required):
            p.error('Memory is missing required files; supply --export to build it first')
    print('Opening evaluation. Question drafting uses API credits; answers wait for approval.', flush=True)
    guided.main(['--memory', str(memory), '--participant', a.participant, '--out', str(study),
                 '--budget', str(a.retrieval_budget), '--port', str(a.port),
                 *shared, *(['--no-browser'] if a.no_browser else [])])
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
