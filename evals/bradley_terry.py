"""Offline analysis of guided study ZIPs, exports, and original run folders."""
import argparse
from collections import Counter, defaultdict
from html import escape
import json
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from .aggregate import LABELS, ROOT, SUBMISSION_FORMAT, json_write, load_studies, ratings_fingerprint, read, write
from .pairwise import PAIRS, PRIMARY, PROTOCOL
from .statistics import descriptive, fit, mean, score

MAX_EXPORT_BYTES = 16 * 1024 * 1024


def archive_documents(path):
    with ZipFile(path) as archive:
        for member in archive.infolist():
            name = Path(member.filename)
            if member.is_dir() or name.suffix.lower() != '.json' or '__MACOSX' in name.parts:
                continue
            if member.file_size > MAX_EXPORT_BYTES:
                raise ValueError(f'ZIP member exceeds the export size limit: {member.filename}')
            # Read by member rather than extracting archive-controlled paths.
            source = f'{path.name}/{member.filename}'
            try:
                data = json.loads(archive.read(member))
            except (UnicodeError, ValueError, RuntimeError) as error:
                raise ValueError(f'Cannot read JSON in {source}: {error}') from error
            yield source, data


def collect(archives, paths):
    folders, documents = [], []
    for path in paths:
        if path.is_dir():
            folders.append(path)
        else:
            documents.append((path.name, read(path)))
    for archive in archives:
        documents.extend(archive_documents(archive))

    exports, runs = defaultdict(list), {}
    rating_copies = Counter()
    ignored = pending = 0

    def register(studies, settings, source, has_ratings=True):
        for run in studies:
            run_id = run['run_id']
            rating_copies[run_id] += int(has_ratings)
            previous = runs.get(run_id)
            if previous:
                if (previous['settings'] != settings
                        or previous['ratings_fingerprint'] != run['ratings_fingerprint']):
                    raise ValueError(f'Conflicting copies of the same run: {source}')
            else:
                runs[run_id] = {**run, 'settings': settings, 'label': f'Run {len(runs) + 1}', 'source': source}

    for source, data in documents:
        if isinstance(data, dict) and data.get('format') == SUBMISSION_FORMAT:
            studies, _, settings = load_studies([], bundles=[data])
            register(studies, settings, source)
        elif isinstance(data, dict) and data.get('protocol') == PROTOCOL and 'run_id' in data:
            exports[data['run_id']].append((source, data))
        else:
            ignored += 1

    ratings = {run_id: copies[0][1] for run_id, copies in exports.items()}
    for folder in folders:
        studies, waiting, settings = load_studies([folder], ratings_by_run=ratings)
        register(studies, settings, str(folder), has_ratings=(folder/'ratings.json').is_file())
        pending += waiting

    unmatched = []
    for run_id, copies in exports.items():
        if run_id not in runs:
            unmatched.extend(source for source, _ in copies)
            continue
        for source, data in copies:
            if ratings_fingerprint(data) != runs[run_id]['ratings_fingerprint']:
                raise ValueError(f'Conflicting ratings for the same run: {source}')
        rating_copies[run_id] += len(copies)
    duplicates = sum(count - 1 for count in rating_copies.values())
    return list(runs.values()), unmatched, {'ignored_documents': ignored, 'pending_folders': pending,
                                             'duplicate_copies': duplicates}


def estimate(runs, label):
    groups = [run['rows'] for run in runs]
    rows = [row for group in groups for row in group]
    models, extended = {}, []
    for category in 'SHC':
        sub = [row for row in rows if row['category'] == category]
        fitted = fit(sub)
        if fitted is None:
            fitted = fit(sub, max_iterations=20000)
            if fitted is not None:
                extended.append(category)
        models[category] = fitted

    observed = {c: descriptive(groups, c, repetitions=0) for c in ('S', 'H', 'SH', 'C')}
    matchups = []
    for index, (first, second) in enumerate(PAIRS):
        fitted = {c: model['probabilities'][index] if model else None for c, model in models.items()}
        fitted['SH'] = mean([fitted[c] for c in 'SH']) if all(models[c] for c in 'SH') else None
        counts = {c: {k: values[index][k] for k in ('wins', 'losses', 'ties', 'skips')}
                  for c, values in observed.items()}
        matchups.append({'first': first, 'second': second, 'fitted': fitted, 'observed': counts})

    rationale = matchups[PAIRS.index(PRIMARY)]['fitted']['SH']
    scores = [score(group, 'goals_rationale', 'goals_only', 'SH') for group in groups]
    return {'label': label, 'runs': [run['label'] for run in runs],
            'design': runs[0]['design'], 'settings': runs[0]['settings'],
            'judgments': len(rows), 'skips': sum(row['outcome'] == 'skip' for row in rows),
            'excluded': sum(run['planned'] - run['eligible'] for run in runs),
            'extended_fit_categories': extended,
            'category_counts': dict(Counter(row['category'] for row in rows if row['outcome'] != 'skip')),
            'rationale_observed': mean([value for value in scores if value is not None]),
            'rationale_fitted': None if rationale is None else 1 - rationale,
            'matchups': matchups}


def analyze(runs, pool):
    full = defaultdict(list)
    fitted, notes = [], []
    for run in runs:
        if not run['complete']:
            notes.append(f"{run['label']} is incomplete and contributes no fitted estimates.")
            continue
        fitted.append(estimate([run], run['label']))
        if run['design'] == 'full-48':
            full[run['settings']].append(run)

    pooled = []
    if pool:
        for index, shared in enumerate(full.values(), start=1):
            if len(shared) < 2:
                continue
            if len({run['person'] for run in shared}) != len(shared):
                notes.append(f'Settings group {index} has repeated participant labels. Select one full run per person to pool.')
                continue
            pooled.append(estimate(shared, f'Settings group {index}'))
    return pooled, fitted, notes


def render(report):
    def percent(value):
        return '—' if value is None else f'{100 * value + 1e-12:.1f}%'

    def counts(observed):
        return ' / '.join(str(observed[k]) for k in ('wins', 'losses', 'ties', 'skips'))

    sections = ['<!doctype html><html lang="en"><meta charset="utf-8">',
                '<meta name="viewport" content="width=device-width, initial-scale=1">',
                '<title>Memory study Bradley–Terry analysis</title>',
                '<style>body{margin:2rem auto;padding:0 1rem;max-width:74rem;font:16px/1.5 system-ui,sans-serif}'
                'table{border-collapse:collapse;width:100%}th,td{padding:.4rem;text-align:left;border-bottom:1px solid #ddd}'
                'thead{background:#eee}details,article{margin:1rem 0}</style>',
                '<h1>Memory study Bradley–Terry analysis</h1>',
                f'<p>{report["keyed_runs"]} keyed runs supplied {report["submitted_judgments"]} recorded judgments. '
                f'{report["unmatched_exports"]} ratings exports lack a matching study key. '
                f'{report["duplicate_copies"]} duplicate copies were omitted. '
                f'{report["ignored_documents"]} unrelated documents were skipped. '
                f'{report["pending_folders"]} folders are awaiting ratings.</p>',
                '<p>The Davidson model accounts for ties and answer position. S denotes shared goal questions, '
                'H denotes personalized history, and C denotes controls. S/H estimates give the two categories equal weight. '
                'Percentages in the tables are for the first condition listed. Observed counts are wins, losses, ties, and skips.</p>',
                '<p>Incomplete runs contribute completion counts. Reduced designs have individual fits. '
                'A dash indicates an unavailable estimate. Results are exploratory point estimates.</p>']
    sections.extend(f'<p>{escape(note)}</p>' for note in report['notes'])
    for title, fits in [('Combined full-design runs', report['pooled']), ('Individual runs', report['individual'])]:
        sections.append(f'<h2>{title}</h2>')
        if not fits:
            sections.append('<p>No fitted estimates in this section.</p>')
        for fitted in fits:
            name = escape(fitted['label'])
            design = escape(fitted['design'])
            categories = escape(', '.join(f'{key} {fitted["category_counts"].get(key, 0)}' for key in 'SHC'))
            sections.append(f'<article><h3>{name}</h3><p>{design} · {", ".join(fitted["runs"])} · '
                            f'{fitted["judgments"]} judgments · {fitted["excluded"]} excluded comparisons. '
                            f'Fitted judgment counts are {categories}.</p>'
                            '<p>Goals + rationales versus goals only on S/H. '
                            f'{percent(fitted["rationale_observed"])} observed and {percent(fitted["rationale_fitted"])} fitted.</p>')
            if fitted['extended_fit_categories']:
                categories = escape(', '.join(fitted['extended_fit_categories']))
                sections.append(f'<p>The fit used a higher iteration cap for {categories}.</p>')
            sections.append('<table><thead><tr><th scope="col">Matchup</th><th scope="col">S/H observed</th>'
                            '<th scope="col">S fitted</th><th scope="col">H fitted</th><th scope="col">S/H fitted</th>'
                            '<th scope="col">C observed</th><th scope="col">C fitted</th></tr></thead><tbody>')
            for row in fitted['matchups']:
                first, second = LABELS[row['first']], LABELS[row['second']]
                fields = [counts(row['observed']['SH']), *(percent(row['fitted'][key]) for key in ('S', 'H', 'SH')),
                          counts(row['observed']['C']), percent(row['fitted']['C'])]
                sections.append(f'<tr><th scope="row">{first} vs {second}</th>'
                                + ''.join(f'<td>{value}</td>' for value in fields) + '</tr>')
            sections.append('</tbody></table></article>')
    return '\n'.join(sections + ['</html>'])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', action='append', type=Path, default=[], help='Study ZIP. Repeat for multiple ZIPs.')
    parser.add_argument('--study', action='append', type=Path, default=[],
                        help='Original study folder, full submission JSON, or ratings export. Repeat as needed.')
    parser.add_argument('--pool-compatible', action='store_true',
                        help='Pool complete full-design runs with matching settings. Supply only one research cohort.')
    parser.add_argument('--out', type=Path, default=ROOT/'evals/private/reports/bradley-terry')
    args = parser.parse_args(argv)
    if not (args.archive or args.study):
        parser.error('Provide at least one --archive or --study.')
    paths = list(dict.fromkeys(path.expanduser().resolve() for path in args.study))
    archives = list(dict.fromkeys(path.expanduser().resolve() for path in args.archive))
    out = args.out.expanduser().resolve()
    if out.is_relative_to(ROOT) and not out.is_relative_to(ROOT/'evals/private'):
        parser.error('Save reports under evals/private or outside the repository.')
    if any(out.is_relative_to(path) for path in paths if path.is_dir()):
        parser.error('Save reports outside the original study folders.')
    if any(out/name in paths+archives for name in ('summary.json', 'report.html')):
        parser.error('Choose a report directory that will not overwrite an input.')

    try:
        runs, unmatched, diagnostics = collect(archives, paths)
        pooled, individual, notes = analyze(runs, args.pool_compatible)
        report = {**diagnostics, 'protocol': PROTOCOL, 'keyed_runs': len(runs),
                  'unmatched_exports': len(unmatched), 'submitted_judgments': sum(len(run['rows']) for run in runs),
                  'pooled': pooled, 'individual': individual, 'notes': notes}
        json_write(out/'summary.json', report)
        write(out/'report.html', render(report))
    except (OSError, ValueError, TypeError, KeyError, AttributeError, BadZipFile) as error:
        parser.exit(1, f'Bradley–Terry analysis failed: {error}\n')
    for source in unmatched:
        print(f'Missing matching study key: {source}')
    for run in runs:
        print(f'{run["label"]}: {run["source"]}')
    print(f'Report saved to {out/"report.html"}')
    if not individual:
        parser.exit(1, 'No completed keyed runs were available to fit.\n')


if __name__ == '__main__':
    main()
