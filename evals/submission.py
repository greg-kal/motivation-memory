"""Collect completed guided evaluations into one researcher-readable JSON file."""
import hashlib
import json
import os
import re
import ssl
import socket
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib import request

from . import aggregate, feedback_analysis
from pipeline.tinker import _from_env_file

FORMAT = 'memory-study-submission-v1'
COLLECTOR_ERRORS = {
    'missing_token': 'Set STUDY_SUBMIT_TOKEN in Apps Script properties.',
    'token_mismatch': 'The local and Apps Script study tokens differ.',
    'invalid_payload': 'The submission format or size was rejected.',
    'missing_folder': 'Set FOLDER_ID in Apps Script properties.',
    'drive_failed': 'Drive access or write failed. Check FOLDER_ID and the deployment account’s permissions.',
    'collector_failed': 'The Apps Script collector failed while processing the request.',
}


def config(name):
    return os.environ.get(name) or _from_env_file(name) or ''


def destination():
    url = config('STUDY_SUBMIT_URL')
    token = config('STUDY_SUBMIT_TOKEN')
    if re.fullmatch(r'https://script\.google\.com/macros/s/[\w-]+/exec', url) and token:
        return url, token
    return None


def has_feedback(feedback):
    return bool(feedback and (feedback['memories'] or feedback['clusters'] or any(feedback['overall'].values())))


def bundle(study, memory):
    ratings = study.ratings()
    if not ratings['total'] or len(ratings['ratings']) != ratings['total']:
        raise ValueError('Finish the pairwise comparisons before submitting.')
    if not memory or not memory.path.exists():
        raise ValueError('Add feedback in the Memory tab and wait for it to save.')
    feedback = aggregate.read(memory.path)
    if not has_feedback(feedback):
        raise ValueError('Add at least one memory rating or comment before submitting.')
    if feedback['memory_fingerprint'] != memory.view['fingerprint']:
        raise ValueError('Saved feedback belongs to a different memory.')
    studies, _, signature = aggregate.load_studies([study.out])
    state = study.state
    run = {'participant': ratings['reviewer_id'], 'spec_hash': aggregate.digest(state['spec']),
           'cases_hash': state['cases_hash'], 'assignment_hash': state['assignment_hash']}
    feedback['participant'] = ratings['reviewer_id']
    return {'format': FORMAT, 'ratings': ratings, 'memory_feedback': feedback,
            'memory_types': feedback_analysis.rated_types(feedback, memory.view['memories']),
            'run': run, 'assignment': aggregate.read(study.out/'assignment.private.json'),
            'key': aggregate.read(study.out/'researcher-key.json'),
            'reliability': studies[0]['reliability'], 'excluded_count': studies[0]['excluded_questions'],
            'settings_fingerprint': signature}


def publish(data, dest, log_path=None):
    encoded = json.dumps(data, sort_keys=True, separators=(',', ':'))
    receipt = hashlib.sha256(encoded.encode()).hexdigest()
    url, token = dest
    body = json.dumps({'payload': encoded, 'token': token}).encode()
    req = request.Request(url, data=body, headers={'Content-Type': 'application/json'})
    try:
        with request.urlopen(req, timeout=30) as response:
            raw = response.read(8192)
            if urlsplit(response.geturl()).hostname == 'accounts.google.com':
                detail = 'Google requested sign-in. Check that the deployed web app allows Anyone.'
            elif b'Invalid submission' in raw:
                detail = 'Collector rejected the request. Check the matching study token and payload size.'
            elif b'Incomplete submission' in raw:
                detail = 'Collector rejected the submission format.'
            else:
                try:
                    ack = json.loads(raw)
                except (ValueError, UnicodeError):
                    detail = 'Collector returned a non-JSON response. Check its Apps Script Executions log.'
                else:
                    if isinstance(ack, dict) and ack.get('receipt') == receipt:
                        return receipt
                    error = ack.get('error') if isinstance(ack, dict) else None
                    detail = 'Collector returned an unexpected receipt.'
                    if isinstance(error, str):
                        detail = COLLECTOR_ERRORS.get(error, detail)
    except HTTPError as exc:
        detail = f'Collector returned HTTP {exc.code}. Check deployment access and its Executions log.'
    except (OSError, ValueError) as exc:
        cause = exc.reason if isinstance(exc, URLError) else exc
        if isinstance(cause, ssl.SSLError):
            detail = 'TLS verification or negotiation failed.'
        elif isinstance(cause, socket.gaierror):
            detail = 'DNS lookup failed.'
        elif isinstance(cause, TimeoutError):
            detail = 'The collector request timed out.'
        else:
            detail = f'Connection failed ({type(cause).__name__}).'
    if log_path:
        with log_path.open('a', encoding='utf-8') as log:
            log.write(f'{datetime.now(timezone.utc).isoformat()} {detail}\n')
    raise ValueError(f'Upload unconfirmed. {detail} Your responses are saved locally.')
