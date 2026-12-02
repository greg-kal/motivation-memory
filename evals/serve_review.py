#!/usr/bin/env python3
"""Run the participant interface locally, optionally with one prepared blinded review."""
import argparse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import shutil
import tempfile
import webbrowser


def prepare_site(destination, review=None):
    root = Path(destination)
    shutil.copyfile(Path(__file__).parent / 'review/index.html', root / 'index.html')
    shutil.copyfile(Path(__file__).parent / 'review/answer-markdown.js', root / 'answer-markdown.js')
    if review is None:
        return '/'
    bundle = json.loads(Path(review).expanduser().read_text())
    if bundle.get('version') != 1 or not bundle.get('cases'):
        raise ValueError('Expected a version 1 blinded review bundle')
    public_cases=[]
    for case in bundle['cases']:
        if not isinstance(case.get('id'), str) or not isinstance(case.get('question'), str):
            raise ValueError('Each case requires a string id and question')
        answers=case.get('answers', {})
        if any(not isinstance(answers.get(side), str) or not answers[side].strip() for side in ('A','B')):
            raise ValueError('Each case requires nonempty A and B answers')
        public_cases.append({'id':case['id'],'question':case['question'],
                             'answers':{side:answers[side] for side in ('A','B')}})
    if len({c['id'] for c in public_cases}) != len(public_cases):
        raise ValueError('Duplicate case IDs')
    # Only copy the blinded projection, never the supplied directory or researcher key.
    clean={'version':1,'run_id':bundle['run_id'],'reviewer_id':bundle['reviewer_id'],
           'demo':bool(bundle.get('demo',False)),'cases':public_cases}
    (root/'reviews').mkdir()
    (root/'reviews/session.json').write_text(json.dumps(clean))
    return '/?review=session'


class Handler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--review', help='Path to review.json, NOT researcher-key.json')
    p.add_argument('--port',type=int,default=8765,help='Use 0 to choose an available port')
    p.add_argument('--no-browser',action='store_true')
    a=p.parse_args()
    with tempfile.TemporaryDirectory(prefix='memory-review-') as temporary:
        try:
            route=prepare_site(temporary,a.review)
            server=ThreadingHTTPServer(('127.0.0.1',a.port),partial(Handler,directory=temporary))
        except (OSError,ValueError,KeyError) as error:
            p.error(str(error))
        with server:
            url=f'http://127.0.0.1:{server.server_port}'+route
            print('Local review: '+url,flush=True)
            print('Only the interface and blinded answers are served. Export ratings before closing. Ctrl-C stops.',flush=True)
            if not a.no_browser: webbrowser.open(url)
            try: server.serve_forever()
            except KeyboardInterrupt: pass


if __name__=='__main__': main()
