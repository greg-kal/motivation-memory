"""Dependency-free exploratory paired preferences. No model API calls.

Davidson likelihood: logits = [d/2, -d/2, log_nu];
 d = ability[A] - ability[B] + left_position_effect.
The fifth parameter is log_nu. Center the four abilities for identification.
Normal(0, 2) penalty on centered abilities and log_nu, Normal(0, 1) on position.
This is penalized estimation, not hierarchical Bayesian inference.
"""
import math
import random
from collections import Counter
from .pairwise import CONDITIONS, PAIRS


def mean(xs):
    return sum(xs) / len(xs) if xs else None


def interval(xs):
    xs = sorted(xs)
    def q(p):
        x = (len(xs)-1)*p
        lo = int(x)
        return xs[lo] + (xs[min(lo+1, len(xs)-1)]-xs[lo])*(x-lo)
    return [q(.025), q(.975)] if xs else None


def score(rows, left, right, categories):
    """Equal category weight within participant; undefined if any is missing."""
    values = []
    for category in categories:
        outcomes = []
        for r in rows:
            if r['category'] != category or {r['A'], r['B']} != {left, right} or r['outcome'] == 'skip':
                continue
            outcomes.append(.5 if r['outcome'] == 'tie' else float(r[r['outcome']] == left))
        if not outcomes:
            return None
        values.append(mean(outcomes))
    return mean(values)


def primary_sign_test(participants):
    """Exact two-sided participant sign test, conditional on non-neutral scores."""
    scores = [score(rows, 'goals_rationale', 'goals_only', 'SH') for rows in participants]
    above = sum(v is not None and v > .5 for v in scores)
    below = sum(v is not None and v < .5 for v in scores)
    n = above + below
    tail = sum(math.comb(n, k) for k in range(min(above, below) + 1))
    return dict(above=above, below=below, neutral=scores.count(.5), missing=scores.count(None),
                two_sided_p=min(1., 2 * tail / 2**n) if n >= 2 else None)


def descriptive(participants, categories, repetitions=1000, seed=731):
    rng = random.Random(seed)
    result = []
    for left, right in PAIRS:
        scores = [s for rows in participants if (s := score(rows, left, right, categories)) is not None]
        counts = Counter()
        for rows in participants:
            for r in rows:
                if r['category'] in categories and {r['A'], r['B']} == {left, right}:
                    outcome = r['outcome']
                    counts[outcome if outcome in ('tie', 'skip') else 'wins' if r[outcome] == left else 'losses'] += 1
        draws = [mean(rng.choices(scores, k=len(scores))) for _ in range(repetitions)] if len(scores) >= 2 else []
        result.append({'left': left, 'right': right, 'participants': len(scores),
                       'preference': mean(scores), 'interval_95': interval(draws),
                       'wins': counts['wins'], 'ties': counts['tie'], 'losses': counts['losses'],
                       'skips': counts['skip'],
                       'leave_one_out_range': [min((sum(scores)-s)/(len(scores)-1) for s in scores),
                                              max((sum(scores)-s)/(len(scores)-1) for s in scores)] if len(scores) >= 2 else None})
    return result


def fit(rows, *, max_iterations=1200):
    """Fit one category; require a connected observed comparison graph."""
    data = Counter((CONDITIONS.index(r['A']), CONDITIONS.index(r['B']),
                    {'A': 0, 'B': 1, 'tie': 2}[r['outcome']]) for r in rows if r['outcome'] != 'skip')
    connected = {0}
    for _ in CONDITIONS:
        for a, b, _ in data:
            if a in connected or b in connected:
                connected.update((a, b))
    if len(connected) != 4:
        return None

    def objective(x):
        loss, grad = 0., [0.] * 6
        for (a, b, outcome), count in data.items():
            d = x[a]-x[b]+x[4]
            logits = [d/2, -d/2, x[5]]
            top = max(logits)
            exp = [math.exp(z-top) for z in logits]
            denom = sum(exp)
            probs = [z/denom for z in exp]
            loss += count*(top+math.log(denom)-logits[outcome])
            gd = count*((probs[0]-probs[1])/2 - (0.5 if outcome == 0 else -0.5 if outcome == 1 else 0))
            grad[a] += gd
            grad[b] -= gd
            grad[4] += gd
            grad[5] += count*(probs[2]-(outcome == 2))
        for i in range(6):
            precision = 1. if i == 4 else .25
            loss += .5*precision*x[i]*x[i]
            grad[i] += precision*x[i]
        return loss, grad

    x = [0.] * 6
    converged = False
    for _ in range(max_iterations):
        loss, grad = objective(x)
        norm = sum(g*g for g in grad)
        if norm < 1e-10:
            converged = True
            break
        step = 1.
        for _ in range(40):
            candidate = [v-step*g for v, g in zip(x, grad)]
            center = mean(candidate[:4])
            candidate[:4] = [v-center for v in candidate[:4]]
            new_loss, _ = objective(candidate)
            if new_loss <= loss - .0001*step*norm:
                break
            step *= .5
        if abs(loss-new_loss) < 1e-10:
            converged = True
            x = candidate
            break
        x = candidate
    if not converged:
        return None
    probabilities = []
    for a, b in PAIRS:
        # Standardize out side bias rather than assume one architecture is left.
        d = x[CONDITIONS.index(a)]-x[CONDITIONS.index(b)]
        predictions = []
        for position in (-x[4], x[4]):
            logits = [(d+position)/2, -(d+position)/2, x[5]]
            top = max(logits)
            v = [math.exp(z-top) for z in logits]
            predictions.append((v[0]+.5*v[2])/sum(v))
        probabilities.append(mean(predictions))
    return {'abilities': x[:4], 'left_effect': x[4], 'log_tie_parameter': x[5], 'probabilities': probabilities}


def model(participants, categories, repetitions=200, seed=731):
    # Keep complete submitted participants, and standardize categories equally.
    if len(participants) < 2:
        return {'status': 'insufficient_participants', 'minimum': 2}
    def estimate(groups):
        fits = [fit([r for rows in groups for r in rows if r['category'] == category]) for category in categories]
        if any(f is None for f in fits):
            return None
        return {'probabilities': [mean([f['probabilities'][i] for f in fits]) for i in range(6)],
                'abilities': [mean([f['abilities'][i] for f in fits]) for i in range(4)]}
    point = estimate(participants)
    if point is None:
        return {'status': 'not_estimable', 'reason': 'Disconnected comparison graph or optimization failure'}
    rng = random.Random(seed)
    draws = [estimate(rng.choices(participants, k=len(participants))) for _ in range(repetitions)]
    usable = [d for d in draws if d is not None]
    # Require at least 90% estimable resamples before reporting bootstrap uncertainty.
    enough = len(usable) >= .9*repetitions
    ranks = [[0.] * 4 for _ in CONDITIONS]
    if enough:
        for d in usable:
            # Symmetric fits must not break ties by architecture index.
            for i, ability in enumerate(d['abilities']):
                better = sum(v > ability+1e-7 for v in d['abilities'])
                tied = sum(abs(v-ability) <= 1e-7 for v in d['abilities'])
                for rank in range(better, better+tied):
                    ranks[i][rank] += 1/(tied*len(usable))
    return {'status': 'exploratory', 'participants': len(participants),
            'bootstrap_requested': repetitions, 'bootstrap_estimable': len(usable),
            'pairs': [{'left': a, 'right': b, 'preference': point['probabilities'][i],
                       'interval_95': interval([d['probabilities'][i] for d in usable]) if enough else None}
                      for i, (a, b) in enumerate(PAIRS)],
            'rank_frequencies': {c: ranks[i] for i, c in enumerate(CONDITIONS)} if enough else None}
