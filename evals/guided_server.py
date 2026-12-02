"""Loopback-only HTTP adapter; never exposes workspace files or private evidence."""
import json
import secrets
import webbrowser
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from evals import memory_viz, submission
from evals.guided import Study, write, read

UI = Path(__file__).parent/'guided/index.html'
CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
       "frame-ancestors {}; connect-src 'self'")


class Handler(BaseHTTPRequestHandler):
    def __init__(self, *args, study, token, memory=None, **kwargs):
        self.study, self.token, self.memory = study, token, memory
        super().__init__(*args, **kwargs)

    def send(self, status, body, kind='application/json', frame_ancestors="'none'"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(status)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy', CSP.format(frame_ancestors))
        self.end_headers()
        self.wfile.write(data)

    def local_host(self):
        port = self.server.server_port
        return self.headers.get('Host') in (f'127.0.0.1:{port}', f'localhost:{port}')

    def do_GET(self):
        if not self.local_host():
            return self.send(403, {'error': 'Local access only'})
        route = urlsplit(self.path).path
        if route == '/':
            return self.send(200, UI.read_bytes().replace(b'__CSRF_TOKEN__', self.token.encode()), 'text/html; charset=utf-8')
        if route == '/answer-markdown.js':
            script = UI.parent.parent/'review/answer-markdown.js'
            return self.send(200, script.read_bytes(), 'text/javascript; charset=utf-8')
        if route == '/api/state':
            return self.send(200, self.public_state())
        if route == '/api/submission' and isinstance(self.study, Study):
            try:
                with self.study.lock:
                    data = submission.bundle(self.study, self.memory)
                return self.send(200, data)
            except ValueError as e:
                return self.send(400, {'error': str(e)})
        if route == '/api/ratings':
            return self.send(200, self.study.ratings())
        if route == '/api/chat':
            return self.send(200, self.study.chat_public())
        if route == '/memory':
            store = getattr(self, 'memory', None)
            if store is None:
                return self.send(200, MEMORY_UNAVAILABLE, 'text/html; charset=utf-8', "'self'")
            page = memory_viz.render_page(store.view, store.data, self.token)
            # Framed only by the study page itself (the Memory tab).
            return self.send(200, page.encode(), 'text/html; charset=utf-8', "'self'")
        self.send(404, {'error': 'Not found'})

    def public_state(self):
        state = self.study.public()
        if isinstance(self.study, Study) and state.get('review_protocol') == submission.aggregate.PROTOCOL:
            receipt_path = self.study.out/'submission-receipt.json'
            receipt = read(receipt_path) if receipt_path.exists() else {}
            feedback_hash = submission.aggregate.digest(self.memory.data) if self.memory else None
            current = (receipt.get('receipt') and receipt.get('feedback_hash') == feedback_hash
                       and receipt.get('ratings_hash') == submission.aggregate.digest(state['ratings']))
            state['submission'] = {'current': bool(current), 'configured': bool(submission.destination()),
                                   'has_feedback': bool(self.memory and submission.has_feedback(self.memory.data)),
                                   'last_receipt': receipt.get('receipt')}
        return state

    def do_POST(self):
        expected = f"http://{self.headers.get('Host')}"
        if (not self.local_host() or self.headers.get('Origin') != expected
                or not secrets.compare_digest(self.headers.get('X-Study-Token', '') or self.headers.get('X-Feedback-Token', ''), self.token)):
            return self.send(403, {'error': 'Request refused'})
        if urlsplit(self.path).path == '/api/feedback':
            return self.save_memory_feedback()
        try:
            n = int(self.headers.get('Content-Length', '0'))
            if n < 0 or n > 100000:
                return self.send(413, {'error': 'Request too large'})
            body = json.loads(self.rfile.read(n))
            if not isinstance(body, dict):
                raise ValueError('Expected an object')
            route = urlsplit(self.path).path
            if route == '/api/submit':
                dest = submission.destination()
                if not dest or not isinstance(self.study, Study):
                    raise ValueError('Online submission is unavailable. Download your study results.')
                with self.study.lock:
                    data = submission.bundle(self.study, self.memory)
                    receipt = submission.publish(data, dest, self.study.out/'submission.log')
                    write(self.study.out/'submission-receipt.json', {'receipt': receipt,
                          'feedback_hash': submission.aggregate.digest(data['memory_feedback']),
                          'ratings_hash': submission.aggregate.digest(data['ratings']['ratings'])})
            elif route == '/api/draft':
                self.study.start('draft')
            elif route == '/api/chat':
                self.study.ask_chat(body.get('question'))
            elif route == '/api/edit':
                self.study.edit(body)
            elif route == '/api/approve':
                self.study.approve(body.get('approve_all') is True)
                self.study.start('generate')
            elif route == '/api/resume':
                self.study.start('generate')
            elif route == '/api/rate':
                self.study.rate(body.get('id'), body.get('preference'))
            else:
                return self.send(404, {'error': 'Not found'})
            return self.send(200, self.public_state())
        except (ValueError, TypeError, KeyError) as e:
            return self.send(400, {'error': str(e)})
        except Exception:
            return self.send(500, {'error': 'Could not save this action. Please retry.'})

    def save_memory_feedback(self):
        store = getattr(self, 'memory', None)
        if store is None:
            return self.send(404, {'error': 'Memory review is not available'})
        try:
            n = int(self.headers.get('Content-Length', '0'))
            if n < 0 or n > 2_000_000:
                return self.send(413, {'error': 'Request too large'})
            saved = store.save(json.loads(self.rfile.read(n)))
        except (ValueError, TypeError, json.JSONDecodeError) as e:
            return self.send(400, {'error': str(e)})
        except Exception:
            return self.send(500, {'error': 'Could not save this feedback. Please retry.'})
        return self.send(200, {'ok': True, 'updated': saved['updated']})

    def log_message(self, *args):
        pass


MEMORY_UNAVAILABLE = (b'<!doctype html><meta charset="utf-8"><body style="font-family:-apple-system,sans-serif;'
                      b'color:#777;padding:24px">Your memory could not be loaded for review. '
                      b'The terminal running the study shows why.</body>')


def memory_store(study):
    """Feedback store for the Memory tab, saved in the study's private folder; None if unavailable."""
    memory = getattr(study, 'memory', None)
    if memory is None:
        return None
    try:
        view = memory_viz.load_view(memory)
        participant = (getattr(study, 'state', None) or {}).get('spec', {}).get('participant')
        return memory_viz.FeedbackStore(study.out, view, participant)
    except (ValueError, OSError, json.JSONDecodeError) as e:
        print(f'Memory tab unavailable: {e}', flush=True)
        return None


def serve(study, port=0, no_browser=False, auto_start=True, memory=None):
    token = secrets.token_hex(32)
    memory = memory if memory is not None else memory_store(study)
    server = ThreadingHTTPServer(('127.0.0.1', port), partial(Handler, study=study, token=token, memory=memory))
    with server:
        url = f'http://127.0.0.1:{server.server_port}/'
        print(f'Memory study: {url}\nPrivate progress: {study.out}', flush=True)
        if memory is not None and getattr(memory, 'path', None):
            print(f'Memory feedback (Memory tab): {memory.path}', flush=True)
        if auto_start:
            print('Drafting starts automatically; approving questions starts paid answer generation.', flush=True)
            if study.state['phase'] in ('new', 'approved'):
                study.start('draft' if study.state['phase'] == 'new' else 'generate')
        if not no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
