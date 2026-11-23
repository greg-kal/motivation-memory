#!/usr/bin/env python3
"""Browse a built goals+rationales memory cluster by cluster and record the user's feedback on it.

Runs locally with no model calls. The memory folder is read, never modified. Feedback is saved to
`<out>/memory-feedback.json` (default: `<memory>/feedback/`), which contains personal text and must
stay private. `--static FILE` instead writes one self-contained HTML page whose feedback is kept in
that browser and downloaded as JSON.
"""
import argparse
import hashlib
import json
import os
import secrets
import tempfile
import threading
import webbrowser
from datetime import datetime, timezone
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

UI = Path(__file__).parent / 'memory_viz/index.html'
FEEDBACK_FILE = 'memory-feedback.json'
VERSION = 1

MEMORY_RATINGS = ('accurate', 'partly', 'wrong', 'outdated', 'unsure')
CLUSTER_FIT = ('yes', 'mostly', 'no')
NAME_FIT = ('yes', 'no')
TEXT_LIMIT = 4000
EVIDENCE_FIELDS = ('conv', 'msg', 'date', 'role', 'excerpt')
MEMORY_FIELDS = ('id', 'type', 'content', 'support', 'status', 'scope', 'goal_ids', 'valid_from',
                 'valid_until', 'last_supported_at')


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def fingerprint(root):
    h = hashlib.sha256()
    for name in ('memories.json', 'index.json'):
        h.update((Path(root) / name).read_bytes())
    return h.hexdigest()[:16]


def load_view(root):
    """Project a memory folder into the data the page displays."""
    root = Path(root).expanduser()
    try:
        memories = json.loads((root / 'memories.json').read_text())
        index = json.loads((root / 'index.json').read_text())
    except FileNotFoundError as error:
        raise ValueError(f'{root} is not a built memory folder (missing {Path(error.filename).name})')
    meta_path = root / 'meta.json'
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
    if not isinstance(memories, dict) or not isinstance(index.get('clusters'), list):
        raise ValueError('Unexpected memories.json/index.json format')

    out_memories, problems = {}, []
    for mid, rec in memories.items():
        row = {k: rec.get(k) for k in MEMORY_FIELDS if k in rec}
        row['id'] = mid
        row['evidence'] = [{k: e.get(k) for k in EVIDENCE_FIELDS if e.get(k) is not None}
                           for e in rec.get('evidence') or []]
        rev = rec.get('revision') or {}
        row['revision'] = {'supersedes': rev.get('supersedes') or [],
                           'superseded_by': rev.get('superseded_by'),
                           'conflicts_with': rev.get('conflicts_with') or []}
        row['clusters'] = []
        out_memories[mid] = row

    clusters = []
    for c in index['clusters']:
        members = [m for m in c.get('members', []) if m in out_memories]
        problems += [f"Cluster {c.get('id')} lists unknown memory {m}" for m in c.get('members', [])
                     if m not in out_memories]
        clusters.append({'id': c['id'], 'name': c.get('name') or c['id'],
                         'description': c.get('description', ''), 'status': c.get('status', 'active'),
                         'merged_into': c.get('merged_into'), 'members': members})
        for m in members:
            out_memories[m]['clusters'].append(c['id'])
    problems += [f'Memory {m} is in no cluster' for m, r in out_memories.items() if not r['clusters']]

    return {'version': VERSION, 'fingerprint': fingerprint(root), 'memory_name': root.name,
            'meta': {k: meta.get(k) for k in ('condition', 'cutoff', 'created') if k in meta},
            'clusters': clusters, 'memories': out_memories, 'problems': problems}


def empty_feedback(view, participant=None):
    return {'version': VERSION, 'memory_fingerprint': view['fingerprint'], 'participant': participant,
            'created': now(), 'updated': None, 'memories': {}, 'clusters': {},
            'overall': {'rating': None, 'missing': '', 'comment': ''}}


def _text(value, field):
    if value is None:
        return ''
    if not isinstance(value, str) or len(value) > TEXT_LIMIT:
        raise ValueError(f'{field} must be text under {TEXT_LIMIT} characters')
    return value


def _choice(value, allowed, field):
    if value in (None, ''):
        return None
    if value not in allowed:
        raise ValueError(f'{field} must be one of {", ".join(allowed)}')
    return value


def clean_feedback(body, view):
    """Validate a feedback document from the page against the memory it was given."""
    if not isinstance(body, dict):
        raise ValueError('Expected a feedback object')
    if body.get('memory_fingerprint') != view['fingerprint']:
        raise ValueError('Feedback belongs to a different memory build')
    cluster_ids = {c['id'] for c in view['clusters']}
    mems, clus = {}, {}
    for mid, row in (body.get('memories') or {}).items():
        if mid not in view['memories'] or not isinstance(row, dict):
            raise ValueError(f'Unknown memory {mid}')
        item = {'rating': _choice(row.get('rating'), MEMORY_RATINGS, 'rating'),
                'comment': _text(row.get('comment'), 'comment')}
        if item['rating'] or item['comment']:
            mems[mid] = {**item, 'updated': row.get('updated') if isinstance(row.get('updated'), str) else now()}
    for cid, row in (body.get('clusters') or {}).items():
        if cid not in cluster_ids or not isinstance(row, dict):
            raise ValueError(f'Unknown cluster {cid}')
        misplaced = row.get('misplaced') or []
        if not isinstance(misplaced, list) or any(m not in view['memories'] for m in misplaced):
            raise ValueError('misplaced must list memory IDs')
        item = {'belongs_together': _choice(row.get('belongs_together'), CLUSTER_FIT, 'belongs_together'),
                'name_fits': _choice(row.get('name_fits'), NAME_FIT, 'name_fits'),
                'suggested_name': _text(row.get('suggested_name'), 'suggested_name'),
                'misplaced': sorted(set(misplaced)),
                'comment': _text(row.get('comment'), 'comment')}
        if any(item.values()):
            clus[cid] = {**item, 'updated': row.get('updated') if isinstance(row.get('updated'), str) else now()}
    overall = body.get('overall') or {}
    rating = overall.get('rating')
    if rating is not None and (not isinstance(rating, int) or isinstance(rating, bool) or not 1 <= rating <= 5):
        raise ValueError('overall rating must be 1-5')
    return {'version': VERSION, 'memory_fingerprint': view['fingerprint'],
            'participant': body.get('participant') if isinstance(body.get('participant'), str) else None,
            'created': body.get('created') if isinstance(body.get('created'), str) else now(),
            'updated': now(), 'memories': mems, 'clusters': clus,
            'overall': {'rating': rating, 'missing': _text(overall.get('missing'), 'missing'),
                        'comment': _text(overall.get('comment'), 'comment')}}


class FeedbackStore:
    def __init__(self, out, view, participant=None):
        self.path = Path(out).expanduser() / FEEDBACK_FILE
        self.view, self.lock = view, threading.Lock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists():
            saved = json.loads(self.path.read_text())
            if saved.get('memory_fingerprint') != view['fingerprint']:
                raise ValueError(f'{self.path} holds feedback on a different memory build; use another --out')
            self.data = saved
        else:
            self.data = empty_feedback(view, participant)
        if participant and not self.data.get('participant'):
            self.data['participant'] = participant

    def save(self, body):
        with self.lock:
            clean = clean_feedback(body, self.view)
            clean['participant'] = self.data.get('participant') or clean['participant']
            clean['created'] = self.data.get('created') or clean['created']
            fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix='.feedback-')
            with os.fdopen(fd, 'w') as f:
                json.dump(clean, f, indent=1, ensure_ascii=False)
            os.replace(tmp, self.path)
            self.data = clean
            return clean


def render_page(view, feedback=None, token=None):
    """The page with data embedded. Without a token it runs standalone (browser-only saving)."""
    payload = {'view': view, 'feedback': feedback or empty_feedback(view), 'token': token,
               'mode': 'server' if token else 'static'}
    data = json.dumps(payload, ensure_ascii=False).replace('<', '\\u003c').replace('>', '\\u003e')
    return UI.read_text().replace('/*__MEMORY_DATA__*/null', data)


class Handler(BaseHTTPRequestHandler):
    def __init__(self, *args, store, token, **kwargs):
        self.store, self.token = store, token
        super().__init__(*args, **kwargs)

    def log_message(self, *args):
        pass  # requests carry personal text; keep it out of the terminal

    def send(self, status, body, kind='application/json'):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(status)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self' 'unsafe-inline'; "
                         "style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; connect-src 'self'")
        self.end_headers()
        self.wfile.write(data)

    def local_host(self):
        port = self.server.server_port
        return self.headers.get('Host') in (f'127.0.0.1:{port}', f'localhost:{port}')

    def do_GET(self):
        if not self.local_host():
            return self.send(403, {'error': 'Local access only'})
        if urlsplit(self.path).path == '/':
            page = render_page(self.store.view, self.store.data, self.token)
            return self.send(200, page.encode(), 'text/html; charset=utf-8')
        self.send(404, {'error': 'Not found'})

    def do_POST(self):
        if (not self.local_host() or self.headers.get('Origin') != f"http://{self.headers.get('Host')}"
                or not secrets.compare_digest(self.headers.get('X-Feedback-Token', ''), self.token)):
            return self.send(403, {'error': 'Request refused'})
        if urlsplit(self.path).path != '/api/feedback':
            return self.send(404, {'error': 'Not found'})
        try:
            n = int(self.headers.get('Content-Length', '0'))
            if n < 0 or n > 2_000_000:
                return self.send(413, {'error': 'Request too large'})
            saved = self.store.save(json.loads(self.rfile.read(n)))
        except (ValueError, json.JSONDecodeError) as error:
            return self.send(400, {'error': str(error)})
        self.send(200, {'ok': True, 'updated': saved['updated']})


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--memory', required=True, help='Built memory folder (contains memories.json, index.json)')
    p.add_argument('--out', help='Private folder for memory-feedback.json (default: <memory>/feedback)')
    p.add_argument('--participant', help='Coded participant ID recorded with the feedback')
    p.add_argument('--static', metavar='FILE', help='Write a standalone HTML page instead of serving')
    p.add_argument('--port', type=int, default=8790, help='Use 0 to choose an available port')
    p.add_argument('--no-browser', action='store_true')
    a = p.parse_args(argv)
    try:
        view = load_view(a.memory)
    except (ValueError, json.JSONDecodeError) as error:
        p.error(str(error))
    for problem in view['problems']:
        print('warning: ' + problem, flush=True)

    if a.static:
        target = Path(a.static).expanduser()
        target.write_text(render_page(view, empty_feedback(view, a.participant)))
        print(f'Wrote {target}. It contains personal memory text; keep it private.')
        return

    try:
        store = FeedbackStore(a.out or Path(a.memory).expanduser() / 'feedback', view, a.participant)
        token = secrets.token_urlsafe(24)
        server = ThreadingHTTPServer(('127.0.0.1', a.port), partial(Handler, store=store, token=token))
    except (OSError, ValueError) as error:
        p.error(str(error))
    with server:
        url = f'http://127.0.0.1:{server.server_port}/'
        n_active = sum(c['status'] == 'active' for c in view['clusters'])
        print(f"Memory browser: {url}  ({len(view['memories'])} memories, {n_active} active clusters)", flush=True)
        print(f'Feedback autosaves to {store.path} (private). Ctrl-C stops.', flush=True)
        if not a.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
