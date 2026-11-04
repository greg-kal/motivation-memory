"""Loopback-only HTTP adapter; never exposes workspace files or private evidence."""
import json
import secrets
import webbrowser
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

UI = Path(__file__).parent/'guided/index.html'


class Handler(BaseHTTPRequestHandler):
    def __init__(self, *args, study, token, **kwargs):
        self.study, self.token = study, token
        super().__init__(*args, **kwargs)

    def send(self, status, body, kind='application/json'):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(status)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; connect-src 'self'")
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
        if route == '/api/state':
            return self.send(200, self.study.public())
        if route == '/api/ratings':
            return self.send(200, self.study.ratings())
        if route == '/api/chat':
            return self.send(200, self.study.chat_public())
        self.send(404, {'error': 'Not found'})

    def do_POST(self):
        expected = f"http://{self.headers.get('Host')}"
        if (not self.local_host() or self.headers.get('Origin') != expected
                or not secrets.compare_digest(self.headers.get('X-Study-Token', ''), self.token)):
            return self.send(403, {'error': 'Request refused'})
        try:
            n = int(self.headers.get('Content-Length', '0'))
            if n < 0 or n > 100000:
                return self.send(413, {'error': 'Request too large'})
            body = json.loads(self.rfile.read(n))
            if not isinstance(body, dict):
                raise ValueError('Expected an object')
            route = urlsplit(self.path).path
            if route == '/api/draft':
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
            return self.send(200, self.study.public())
        except (ValueError, TypeError, KeyError) as e:
            return self.send(400, {'error': str(e)})
        except Exception:
            return self.send(500, {'error': 'Could not save this action. Please retry.'})

    def log_message(self, *args):
        pass


def serve(study, port=0, no_browser=False, auto_start=True):
    token = secrets.token_hex(32)
    server = ThreadingHTTPServer(('127.0.0.1', port), partial(Handler, study=study, token=token))
    with server:
        url = f'http://127.0.0.1:{server.server_port}/'
        print(f'Memory study: {url}\nPrivate progress: {study.out}', flush=True)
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
