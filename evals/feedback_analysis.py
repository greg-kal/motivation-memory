"""Participant-reported memory quality and private qualitative coding inputs."""
from collections import Counter, defaultdict

from .memory_viz import MEMORY_RATINGS, CLUSTER_FIT, NAME_FIT

TYPES = ('goal', 'rationale', 'preference', 'constraint', 'event', 'fact', 'unknown')


def rated_types(feedback, memories):
    return {mid: memories.get(mid, {}).get('type', 'unknown') for mid in feedback['memories']}


def summarize(studies):
    groups = defaultdict(list)
    clusters = {'belongs_together': Counter(), 'name_fits': Counter()}
    overall = Counter()
    comments = []
    respondents = 0
    for study in studies:
        feedback = study.get('feedback')
        if not feedback:
            continue
        local = defaultdict(Counter)
        def note(field, text, item=None):
            if text and text.strip():
                comments.append(dict(participant=study['person'], field=field, item=item, text=text, theme=''))

        for mid, row in feedback['memories'].items():
            kind = study['types'].get(mid, 'unknown')
            if kind not in TYPES:
                kind = 'unknown'
            rating = row.get('rating')
            if rating:
                if rating not in MEMORY_RATINGS:
                    raise ValueError('Invalid memory accuracy rating.')
                local[kind][rating] += 1
            note('memory.' + kind, row.get('comment'), mid)
        for kind, counts in local.items():
            groups[kind].append(counts)
        for cid, row in feedback['clusters'].items():
            for field, allowed in [('belongs_together', CLUSTER_FIT), ('name_fits', NAME_FIT)]:
                value = row.get(field)
                if value:
                    if value not in allowed:
                        raise ValueError('Invalid cluster rating.')
                    clusters[field][value] += 1
            for field in ('comment', 'suggested_name'):
                note('cluster.' + field, row.get(field), cid)
        for field in ('missing', 'comment'):
            note('overall.' + field, feedback['overall'].get(field))
        rating = feedback['overall'].get('rating')
        if rating is not None:
            if type(rating) != int or not 1 <= rating <= 5:
                raise ValueError('Invalid overall rating.')
            overall[rating] += 1
        respondents += bool(feedback['memories'] or feedback['clusters'] or any(feedback['overall'].values()))
    accuracy = {}
    for kind in TYPES:
        people = groups[kind]
        counts = sum(people, Counter())
        accuracy[kind] = dict(participants=len(people), rated=sum(counts.values()),
                              counts={k: counts[k] for k in MEMORY_RATINGS},
                              accurate_share=sum(c['accurate']/sum(c.values()) for c in people)/len(people) if people else None)
    return dict(respondents=respondents, accuracy=accuracy, clusters=clusters, overall=overall,
                comments=len(comments)), comments
