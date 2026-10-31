#!/usr/bin/env python3
"""Local question UI: each question goes to the no-memory control and every enabled memory condition.

  python3 -m pipeline.server --config pipeline/conditions.local.json --log pipeline/logs/dev.jsonl
  python3 -m pipeline.server ... --blind      # participant sessions: hide which answer is which

Listens on 127.0.0.1 only. Needs Anthropic credentials (ANTHROPIC_API_KEY or an `ant auth login`
profile). Every question makes paid API calls: 1 for the control, 2 for a flat memory condition and 3 for a
clustered one (plus at most one retry per retrieval stage).
"""
import argparse
import json
import secrets
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import conditions
from .router import Router, public_view

UI = Path(__file__).parent / "ui" / "index.html"
MAX_BODY = 64_000


class Handler(BaseHTTPRequestHandler):
    def __init__(self, *a, router, blind, session, **kw):
        self.router, self.blind, self.session = router, blind, session
        super().__init__(*a, **kw)

    def _send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            return self._send(200, UI.read_bytes(), "text/html; charset=utf-8")
        if self.path == "/api/config":
            conds = [{"id": c.id, "label": c.label, "enabled": c.enabled} for c in self.router.conditions]
            return self._send(200, {"blind": self.blind, "answers": len(self.router.active),
                                    "conditions": None if self.blind else conds,
                                    "model": None if self.blind else self.router.settings.model})
        self._send(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/api/ask":
            return self._send(404, {"error": "not found"})
        # only same-origin pages may post: blocks other sites driving paid calls through this server
        if self.headers.get("Origin") not in (None, f"http://{self.headers.get('Host')}"):
            return self._send(403, {"error": "cross-origin request refused"})
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            return self._send(413, {"error": "request too large"})
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
            record = self.router.ask(body.get("question"), session=self.session)
        except (ValueError, AttributeError) as e:
            return self._send(400, {"error": str(e)})
        self._send(200, public_view(record, self.blind))

    def log_message(self, fmt, *args):  # keep question text out of the terminal
        pass


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", required=True, help="conditions JSON (see pipeline/conditions.example.json)")
    p.add_argument("--log", required=True, help="JSONL log path; keep it outside memory directories")
    p.add_argument("--blind", action="store_true", help="hide condition identities and diagnostics in the UI")
    p.add_argument("--port", type=int, default=8770, help="0 picks a free port")
    a = p.parse_args(argv)
    import anthropic  # imported here so tests and --help work without the SDK
    settings, conds = conditions.load(a.config)
    log = Path(a.log).expanduser().resolve()
    for d in (log, *log.parents):
        if (d / "memories.json").exists() or (d / "FROZEN").exists():
            p.error(f"log must be outside every snapshot and memory directory ({d})")
    for c in conds:
        if c.snap and (log == c.snap.root or c.snap.root in log.parents):
            p.error(f"log must be outside the snapshot of {c.id}")
    router = Router(anthropic.Anthropic(), settings, conds, log)
    session = secrets.token_hex(4)
    server = ThreadingHTTPServer(("127.0.0.1", a.port),
                                 partial(Handler, router=router, blind=a.blind, session=session))
    for c in conds:
        where = f"  [{c.mode}: {c.snap.condition} {c.snap.root}]" if c.snap else ""
        print(f"  {c.id:16} {'on ' if c.enabled else 'off'}  {c.label}{where}")
    print(f"model {settings.model}, effort {settings.effort}, retrieval budget {settings.retrieval_budget}, "
          f"max clusters {settings.max_clusters}, fingerprint {router.fingerprint}, session {session}")
    print(f"http://127.0.0.1:{server.server_port}  (Ctrl-C stops; log: {log})", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
