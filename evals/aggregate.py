"""Local aggregate reports. Run --help; no provider calls, uploads, or messages.

A separate watcher works with an already-running evaluation process. Reports
contain aggregates only; inputs and participant-level data remain private.
"""
import argparse
import csv
import hashlib
import html
import io
import json
import os
from pathlib import Path
import time
from datetime import datetime, timezone

from .pairwise import PROTOCOL, CONDITIONS
from .statistics import descriptive, model, primary_sign_test

from . import feedback_analysis, memory_viz

VERSION = 'aggregate-3'
SUBMISSION_FORMAT = 'memory-study-submission-v1'
ROOT = Path(__file__).resolve().parents[1]


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(value)
    temp.replace(path)


def json_write(path, obj):
    write(path, json.dumps(obj, indent=2, allow_nan=False)+'\n')


def ratings_fingerprint(ratings):
    identity = {k: ratings[k] for k in ('version', 'protocol', 'design', 'reviewer_id', 'run_id', 'total')}
    choices = {cid: row['preference'] for cid, row in ratings['ratings'].items()}
    return digest({'identity': identity, 'choices': choices})


def load_studies(paths, *, bundles=(), ratings_by_run=None):
    studies, seen, people, signature = [], {}, {}, None
    pending = 0
    paths = dict.fromkeys(Path(p).expanduser().resolve() for p in paths)
    sources = [(path, None) for path in paths] + [(None, bundle) for bundle in bundles]
    for path, bundle in sources:
        exported = path is None or path.is_file()
        if exported:
            if path is not None:
                bundle = read(path)
            if bundle.get('format') != SUBMISSION_FORMAT:
                raise ValueError('Unsupported submission file.')
            state, comparable = bundle['run'], bundle['settings_fingerprint']
            person, spec_hash = state['participant'], state['spec_hash']
        else:
            state = read(path/'state.json')
            if state.get('review_protocol') != PROTOCOL:
                raise ValueError('Legacy ratings require a separate analysis; do not merge Neutral with ties.')
            spec = state['spec']
            comparable = digest({k: spec[k] for k in ('bank_hash', 'draft_prompt_hash', 'settings',
                                                       'answer_prompt_hash', 'provider', 'endpoint')})
            person, spec_hash = spec['participant'], digest(spec)
        if signature is not None and comparable != signature:
            raise ValueError('Incompatible models, settings or prompts; analyze separately.')
        signature = comparable
        expected = spec_hash+':'+state.get('cases_hash', '')+':'+state.get('assignment_hash', '')
        if exported:
            ratings, key, plan = bundle['ratings'], bundle['key'], bundle['assignment']
            if bundle['memory_feedback']['participant'] != person:
                raise ValueError('Feedback participant mismatch.')
        else:
            local_ratings = path/'ratings.json'
            ratings = read(local_ratings) if local_ratings.exists() else (ratings_by_run or {}).get(expected)
            if ratings is None:
                pending += 1
                continue
            key, plan = read(path/'researcher-key.json'), read(path/'assignment.private.json')
        if ratings.get('version') != 2 or ratings.get('protocol') != PROTOCOL:
            raise ValueError('Unsupported rating schema/protocol.')
        if digest(plan) != state['assignment_hash'] or plan['cases_hash'] != state['cases_hash']:
            raise ValueError('Frozen assignment does not match study state.')
        if ratings['run_id'] != expected or ratings['reviewer_id'] != person:
            raise ValueError('Ratings do not match the participant/run key.')
        if ratings['design'] != plan['design']:
            raise ValueError('Design mismatch.')
        assigned = {r['id']: r for r in plan['assignments']}
        if ratings['total'] != len(key) or not set(ratings['ratings']).issubset(key):
            raise ValueError('Rating IDs/count do not match the researcher key.')
        types = {}
        if exported:
            feedback = bundle['memory_feedback']
            types = bundle.get('memory_types', {})
        else:
            source = path / memory_viz.FEEDBACK_FILE
            feedback = read(source) if source.exists() else None
            snapshot = path/'snapshots'/'goals_rationale'
            roots = [snapshot]
            if spec.get('memory'):
                roots.append(Path(spec['memory']))
            for root in roots:
                if feedback and all((root/name).is_file() for name in ('memories.json', 'index.json')):
                    if memory_viz.fingerprint(root) == feedback['memory_fingerprint']:
                        types = feedback_analysis.rated_types(feedback, read(root/'memories.json'))
                        break
        if feedback and feedback.get('participant') not in (None, person):
            raise ValueError('Feedback participant mismatch.')
        content_hash = digest({'ratings': ratings, 'key': key, 'feedback': feedback, 'types': types})
        rid, person = ratings['run_id'], ratings['reviewer_id']
        if rid in seen:
            if seen[rid] != content_hash:
                raise ValueError('Conflicting copies of a run; choose the authoritative study folder.')
            continue
        if person in people:
            raise ValueError('Multiple runs for one participant; select one run before aggregating.')
        seen[rid], people[person] = content_hash, rid
        rows = []
        for cid, k in key.items():
            if cid not in assigned or any(k.get(f) != assigned[cid][f] for f in ('case_id', 'category', 'A', 'B', 'session')):
                raise ValueError('Researcher key differs from the frozen assignment.')
            if k['A'] not in CONDITIONS or k['B'] not in CONDITIONS or k['A'] == k['B'] or k['category'] not in 'SHC':
                raise ValueError('Invalid pair/category.')
            if cid not in ratings['ratings']:
                continue
            outcome = ratings['ratings'][cid]['preference']
            if outcome not in ('A', 'B', 'tie', 'skip'):
                raise ValueError('Unknown outcome; ties and missing must remain distinct.')
            rows.append({f: k[f] for f in ('A', 'B', 'category')} | {'outcome': outcome})
        # Reliability is reported from the final attempt for each question.
        final = {}
        log = None if exported else path/'answers.jsonl'
        if log is not None and log.exists():
            for line in log.read_text().splitlines():
                r = json.loads(line)
                if r.get('session'):
                    final[r['session'].rsplit(':', 1)[0]] = r
        reliability = {c: {'attempted': 0, 'failed': 0} for c in CONDITIONS}
        for r in final.values():
            for answer in r['results']:
                c = answer['condition']
                if c in reliability:
                    reliability[c]['attempted'] += 1
                    reliability[c]['failed'] += bool(answer['error'] or answer['flags'] or not answer['answer'].strip())
        excluded_count = bundle['excluded_count'] if exported else len(state.get('excluded', []))
        if exported:
            reliability = bundle['reliability']
        studies.append({'rows': rows, 'complete': len(rows) == len(key) and bool(key),
                        'design': ratings['design'], 'planned': len(assigned),
                        'eligible': len(key), 'excluded_questions': excluded_count,
                        'run_id': rid, 'ratings_fingerprint': ratings_fingerprint(ratings),
                        'reliability': reliability, 'hash': content_hash, 'feedback': feedback, 'types': types, 'person': person})
    return studies, pending, signature


def analyze(studies, pending, cohort, bootstrap=200):
    complete = [s for s in studies if s['complete'] and s['design'] == 'full-48']
    participants = [s['rows'] for s in complete]
    result = {
        'analysis_version': VERSION, 'protocol': PROTOCOL, 'cohort': cohort,
        'status': 'interim' if pending or any(not s['complete'] for s in studies) else 'complete_registered_batch',
        'registered_studies': len(studies)+pending, 'studies_waiting_for_ratings': pending,
        'completed_full_design_participants': len(complete),
        'reduced_design_studies': sum(s['design'] != 'full-48' for s in studies),
        'eligible_judgments': sum(s['eligible'] for s in studies),
        'submitted_judgments': sum(len(s['rows']) for s in studies),
        'unanswered_judgments': sum(s['eligible']-len(s['rows']) for s in studies),
        'skips': sum(r['outcome']=='skip' for s in studies for r in s['rows']),
        'ties': sum(r['outcome']=='tie' for s in studies for r in s['rows']),
        'excluded_questions': sum(s['excluded_questions'] for s in studies),
        'excluded_judgments': sum(s['planned']-s['eligible'] for s in studies),
        'methods': {
            'descriptive': 'Completed full-design participants only; equal participant and S/H category weights. Skip is missing; tie scores 0.5. A participant missing an entire pair/category is omitted from that pair estimate.',
            'intervals': '95% percentile participant bootstrap, 1000 resamples, seed 731. No interval below two participants; small-cohort intervals are unstable and exploratory.',
            'model': 'Exploratory penalized Davidson paired-comparison model per category, four centered abilities, side effect and tie parameter. Normal(0,2) penalty for abilities/log tie; Normal(0,1) for side. Equal-category standardized predictions; observed judgments enter the likelihood equally. Not a hierarchical Bayesian model or confirmatory analysis.',
            'model_uncertainty': 'Resample whole participants; refit each category. Rank frequencies use equal-category mean abilities and reflect resampling stability, not posterior probabilities. Missing observations can be informative.',
            'scope': 'Researcher pilots and new participants must be analyzed separately. Reduced designs are completion diagnostics only. Repeated interim viewing is not a stopping rule. Reports exclude personal text and identifiers, but small aggregates are not guaranteed anonymous.'},
        'failures': {c: {k: sum(s['reliability'][c][k] for s in studies) for k in ('attempted', 'failed')} for c in CONDITIONS},
        'categories': {}}
    for label, categories in [('goal_relevant', 'SH'), ('controls', 'C')]:
        result['categories'][label] = {'descriptive': descriptive(participants, categories),
                                      'model': model(participants, categories, repetitions=bootstrap)}
    primary = next(r for r in result['categories']['goal_relevant']['descriptive']
                   if r['left'] == 'goals_only' and r['right'] == 'goals_rationale')
    # Orient the primary effect toward rationale retention.
    result['primary'] = {'contrast': 'goals_rationale versus goals_only',
                         'participants': primary['participants'],
                         'preference': None if primary['preference'] is None else 1-primary['preference'],
                         'interval_95': None if primary['interval_95'] is None else [1-primary['interval_95'][1], 1-primary['interval_95'][0]]}
    result['primary']['sign_test'] = primary_sign_test(participants)
    result['memory_feedback'], _ = feedback_analysis.summarize(complete)
    return result


LABELS = {'no_memory': 'No memory', 'goals_only': 'Goals only',
          'goals_rationale': 'Goals + rationales', 'no_clustering': 'No clustering'}


def svg(rows, title):
    rows = [r for r in rows if r['preference'] is not None]
    if not rows:
        return None
    height = 105+len(rows)*50
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="940" height="{height}" viewBox="0 0 940 {height}">',
             '<rect width="100%" height="100%" fill="white"/>',
             f'<text x="20" y="25" font-family="sans-serif" font-size="18">{html.escape(title)}</text>',
             f'<line x1="620" y1="40" x2="620" y2="{height-50}" stroke="#bbb" stroke-dasharray="4 4"/>']
    for i, row in enumerate(rows):
        y = 65+i*50
        text = LABELS[row['left']]+' vs '+LABELS[row['right']]
        parts.append(f'<text x="20" y="{y+5}" font-family="sans-serif" font-size="14">{html.escape(text)}</text>')
        if row.get('interval_95'):
            lo, hi = [420+400*v for v in row['interval_95']]
            parts.append(f'<line x1="{lo}" x2="{hi}" y1="{y}" y2="{y}" stroke="#35628a" stroke-width="3"/>')
        x = 420+400*row['preference']
        parts.append(f'<circle cx="{x}" cy="{y}" r="5" fill="#35628a"/>')
        parts.append(f'<text x="835" y="{y+5}" font-family="sans-serif" font-size="13">{row["preference"]:.1%}</text>')
    parts += [f'<text x="420" y="{height-28}" font-family="sans-serif" font-size="12">0%</text>',
              f'<text x="802" y="{height-28}" font-family="sans-serif" font-size="12">100%</text>',
              f'<text x="420" y="{height-8}" font-family="sans-serif" font-size="12">Preference for first-listed architecture (ties = ½)</text>', '</svg>']
    return '\n'.join(parts)


def outcome_chart(rows, title):
    """Raw counts preserve ties, skips and the different allocation per matchup."""
    colors = ['#537c78', '#c5cbd3', '#946d9f', '#dda448']
    fields = ['wins', 'ties', 'losses', 'skips']
    maximum = max(sum(row[k] for k in fields) for row in rows)
    if not maximum:
        return None
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="900" height="290" viewBox="0 0 900 290" font-family="sans-serif">',
             '<rect width="100%" height="100%" fill="white"/>',
             f'<text x="12" y="24" font-size="19">{html.escape(title)}</text>']
    for i, (color, label) in enumerate(zip(colors, ['First wins', 'Tie', 'Second wins', 'Skip'])):
        x = 12 + 140*i
        parts.append(f'<rect x="{x}" y="39" width="12" height="12" fill="{color}"/><text x="{x+18}" y="50">{label}</text>')
    for i, row in enumerate(rows):
        y = 70 + 35*i
        label = LABELS[row['left']] + ' vs ' + LABELS[row['right']]
        parts.append(f'<text x="12" y="{y+16}">{label}</text>')
        x = 320
        for key, color in zip(fields, colors):
            width = 500 * row[key] / maximum
            if width:
                parts.append(f'<rect x="{x}" y="{y}" width="{width}" height="22" fill="{color}"/>')
                if width >= 22:
                    parts.append(f'<text x="{x+width/2}" y="{y+16}" text-anchor="middle" fill="{"white" if key in ("wins","losses") else "black"}">{row[key]}</text>')
            x += width
        total = sum(row[k] for k in fields)
        parts.append(f'<text x="{x+8}" y="{y+16}">n={total}</text>')
    return ''.join(parts) + '</svg>'


def render(report, folder):
    sections = ['<!doctype html><meta charset="utf-8"><title>Aggregate memory study</title>',
                '<style>body{font:16px/1.6 system-ui;max-width:1000px;margin:40px auto;padding:0 24px;color:#222}img{max-width:100%}td,th{padding:8px;text-align:left;border-bottom:1px solid #ddd}table{border-collapse:collapse}small{color:#666}</style>',
                '<h1>Aggregate memory study</h1>',
                f'<p>{html.escape(report["cohort"])} · {html.escape(report["status"])} · {report["completed_full_design_participants"]} completed full-design participants</p>',
                f'<p>{report["submitted_judgments"]} submitted judgments; {report["unanswered_judgments"]} unanswered; {report["skips"]} skipped; {report["ties"]} ties. {report["excluded_questions"]} questions excluded.</p>',
                '<p>Exploratory local report. Small-cohort uncertainty is unstable; a rank is not evidence of a confirmed difference.</p>']
    primary = report['primary']
    if primary['preference'] is not None:
        uncertainty = ('; 95% exploratory interval '+ '–'.join(f'{v:.1%}' for v in primary['interval_95'])) if primary['interval_95'] else '; no population interval with one participant'
        sections.append(f'<h2>Primary contrast: retaining goal rationales</h2><p>{primary["preference"]:.1%} tie-adjusted preference for goals + rationales over goals only, equally weighting S/H and {primary["participants"]} participants{uncertainty}.</p>')
    signs = primary['sign_test']
    if signs['two_sided_p'] is not None:
        sections.append(f'<p>Primary direction across participants: {signs["above"]} favored rationales, {signs["below"]} favored goals only, {signs["neutral"]} neutral, {signs["missing"]} undefined. Two-sided exact sign test p = {signs["two_sided_p"]:.4g}. Tests equal direction probabilities among independent participants with non-neutral scores.</p>')
    feedback = report['memory_feedback']
    sections.append(f'<h2>Did the memory reflect participants accurately?</h2><p>{feedback["respondents"]} completed full-design participants provided feedback. Each person contributes equally to the fully accurate share within each type. Participants chose which items to rate.</p>')
    sections.append('<table><tr><th>Memory type</th><th>People</th><th>Rated items</th><th>Fully accurate share</th></tr>')
    for kind, row in feedback['accuracy'].items():
        share = '—' if row['accurate_share'] is None else format(row['accurate_share'], '.1%')
        sections.append(f'<tr><td>{kind}</td><td>{row["participants"]}</td><td>{row["rated"]}</td><td>{share}</td></tr>')
    sections.append('</table>')
    for label, counts in [('Cluster members belong together', feedback['clusters']['belongs_together']),
                          ('Cluster name fits', feedback['clusters']['name_fits']), ('Overall memory rating (1–5)', feedback['overall'])]:
        values = ', '.join(f'{key} ({count})' for key, count in sorted(counts.items()))
        sections.append(f'<p>{label}: {values or "No ratings"}.</p>')
    sections.append(f'<p>{feedback["comments"]} written responses available for private thematic review.</p>')
    allrows = []
    for name, category in report['categories'].items():
        rows = category['descriptive']
        title = ('Goal-relevant' if name == 'goal_relevant' else 'Control')+' pairwise preferences'
        counts = outcome_chart(rows, title + ' by observed outcome')
        if counts:
            write(folder/(name+'-counts.svg'), counts)
            sections.append(f'<h2>{title} by outcome</h2><img src="{name}-counts.svg" alt="{title} by outcome"><p>Bar length counts judgments. The design assigns extra comparisons to goals only versus goals + rationales.</p>')
        chart = svg(rows, title)
        if chart:
            write(folder/(name+'.svg'), chart)
            sections.append(f'<h2>{title}</h2><img src="{name}.svg" alt="{title}">')
            sections.append('<p><small>Source: registered local rating exports in this report version. Completed full-design participants only; equal participant/category weights. Bars: 95% participant-bootstrap intervals when at least two people contribute. Comparison labels form the vertical axis.</small></p>')
        for row in rows:
            allrows.append({'category': name, **row})
        fitted = category['model']
        if fitted['status'] == 'exploratory':
            chart = svg(fitted['pairs'], title+' — exploratory model')
            write(folder/(name+'-model.svg'), chart)
            sections.append(f'<h2>Exploratory model: {name.replace("_", " ")}</h2><img src="{name}-model.svg" alt="Model estimates">')
            sections.append('<p><small>Penalized Davidson model, equal category weight, side-standardized predictions. Bars: whole-participant bootstrap, not Bayesian credible intervals. Source: same registered batch.</small></p>')
            if fitted['rank_frequencies']:
                sections.append('<h3>Bootstrap rank frequencies</h3><table><tr><th>Architecture</th><th>1st</th><th>2nd</th><th>3rd</th><th>4th</th></tr>')
                for c, frequencies in fitted['rank_frequencies'].items():
                    sections.append('<tr><td>'+LABELS[c]+'</td>'+''.join(f'<td>{v:.1%}</td>' for v in frequencies)+'</tr>')
                sections.append('</table><p><small>Resampling stability of mean category abilities; not probabilities that an architecture truly holds a rank.</small></p>')
    sections.append('<h2>Methods and limits</h2>')
    sections.extend('<p>'+html.escape(v)+'</p>' for v in report['methods'].values())
    sections.append('<h2>Answer failures</h2><ul>')
    sections.extend(f'<li>{LABELS[c]}: {v["failed"]} / {v["attempted"]} final question attempts failed or were flagged.</li>' for c, v in report['failures'].items())
    sections.append('</ul>')
    write(folder/'report.html', '\n'.join(sections))
    out = io.StringIO()
    fields = list(allrows[0]) if allrows else []
    if fields:
        writer = csv.DictWriter(out, fields)
        writer.writeheader()
        writer.writerows(allrows)
        write(folder/'pairwise.csv', out.getvalue())


def refresh(paths, out, cohort, bootstrap=200):
    studies, pending, signature = load_studies(paths)
    if not any(s['rows'] for s in studies):
        return None  # No fabricated graph or result before a participant rates.
    fingerprint = digest({'version': VERSION, 'studies': sorted(s['hash'] for s in studies),
                          'pending': pending, 'cohort': cohort, 'bootstrap': bootstrap})
    latest = out/'latest.json'
    if latest.exists() and read(latest).get('fingerprint') == fingerprint:
        return read(latest)['report']
    report = analyze(studies, pending, cohort, bootstrap)
    report.update(generated_at=datetime.now(timezone.utc).isoformat(),
                  batch_fingerprint=fingerprint, settings_fingerprint=signature, bootstrap_repetitions=bootstrap)
    folder = out/'versions'/fingerprint[:16]
    folder.mkdir(parents=True, exist_ok=True)
    _, comments = feedback_analysis.summarize([s for s in studies if s['complete'] and s['design'] == 'full-48'])
    json_write(out/'private-coding'/fingerprint[:16]/'comments.json', comments)
    json_write(folder/'summary.json', report)
    render(report, folder)
    # Only point at complete reports. Prior versions remain available.
    relative = f'versions/{fingerprint[:16]}/report.html'
    json_write(latest, {'fingerprint': fingerprint, 'report': relative})
    write(out/'index.html', '<!doctype html><meta charset="utf-8"><title>Latest study report</title>'
          +f'<p><a href="{relative}">Open latest {html.escape(cohort)} aggregate report</a></p>')
    return relative


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--study', action='append', required=True, help='Guided study folder or submitted JSON file; repeat for more participants in the same cohort')
    p.add_argument('--cohort', choices=['pilot', 'new-participants'], required=True)
    p.add_argument('--out', required=True)
    p.add_argument('--watch', action='store_true', help='Refresh on saved rating changes every 10 seconds')
    p.add_argument('--bootstrap', type=int, default=200)
    a = p.parse_args()
    if a.bootstrap < 100:
        p.error('Use at least 100 model bootstrap resamples.')
    out = Path(a.out).expanduser().resolve()
    studies = [Path(s).expanduser().resolve() for s in a.study]
    if any(out == s or out in s.parents or s in out.parents for s in studies):
        p.error('Keep reports in a separate directory from input studies.')
    if (out == ROOT or ROOT in out.parents) and ROOT/'evals/private' not in out.parents:
        p.error('Save reports under evals/private or outside the repository.')
    out.mkdir(parents=True, exist_ok=True)
    import fcntl
    with (out/'watcher.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            p.error('Another reporter is using this output directory.')
        config = {'studies': [str(s) for s in studies], 'cohort': a.cohort}
        if (out/'inputs.private.json').exists() and read(out/'inputs.private.json')['cohort'] != a.cohort:
            p.error('Use separate report directories for pilot and new participants.')
        json_write(out/'inputs.private.json', config)
        (out/'watcher.pid').write_text(str(os.getpid()))
        print('Watching saved ratings.' if a.watch else 'Building report.', flush=True)
        previous = None
        try:
            while True:
                try:
                    current = refresh(studies, out, a.cohort, a.bootstrap)
                    json_write(out/'status.json', {'status': 'ready' if current else 'waiting_for_ratings',
                                                  'checked_at': datetime.now(timezone.utc).isoformat()})
                    if current != previous:
                        print('Report saved: '+str(out/current), flush=True)
                        previous = current
                except (ValueError, OSError, KeyError, TypeError) as e:
                    # Do not expose participant fields or paths through exception messages.
                    json_write(out/'status.json', {'status': 'blocked', 'error_type': type(e).__name__})
                    if not a.watch:
                        raise
                    print('Report not updated: input validation/read failed. Previous report retained.', flush=True)
                if not a.watch:
                    break
                time.sleep(10)
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
