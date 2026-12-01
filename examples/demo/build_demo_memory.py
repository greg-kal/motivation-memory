#!/usr/bin/env python3
"""Write a fictional, presentation-ready memory folder for demoing `evals.memory_viz`.

Every memory, quote and date here is invented; nothing comes from a participant. The build is
deliberately clean: every goal has reasons, every memory sits in a cluster, and the visualizer reports
no consistency warnings. It still shows the interesting features: memories shared across clusters, a
superseded goal with its revision link, inferred memories, and one merged cluster.

    python examples/demo/build_demo_memory.py            # writes examples/demo/memory/
    python -m evals.memory_viz --memory examples/demo/memory
"""
import json
from pathlib import Path

OUT = Path(__file__).parent / 'memory'

# (key, type, support, scope, content, [(conv, date, excerpt)], extra)
# extra: goals=[keys] for rationales, valid_from, status, supersedes=key
M = [
    # Career change
    ('career_design', 'goal', 'explicit', ['career'],
     'Wants to move from backend engineering into product design within the next year.',
     [('conv-021', '2026-03-04', "I really want to switch into product design, ideally within a year"),
      ('conv-047', '2026-06-18', "still set on design, I've started telling my manager")], {}),
    ('career_senior', 'goal', 'explicit', ['career'],
     'Aims to be promoted to senior backend engineer this cycle.',
     [('conv-003', '2026-01-12', "my big goal this year is making senior")],
     {'status': 'superseded', 'superseded_by': 'career_design'}),
    ('career_senior_why', 'rationale', 'explicit', ['career', 'finances'],
     'Wanted the raise and recognition that come with a senior title.',
     [('conv-003', '2026-01-12', "the raise would be nice and honestly I want the title")],
     {'goals': ['career_senior']}),
    ('career_why_users', 'rationale', 'explicit', ['career'],
     'Finds the most satisfying part of the job is talking to users and shaping what gets built.',
     [('conv-021', '2026-03-04', "the best days are when I'm sitting in on user interviews")],
     {'goals': ['career_design']}),
    ('career_why_burnout', 'rationale', 'inferred', ['career', 'wellbeing'],
     'Feels drained by on-call work and wants a role with more predictable hours.',
     [('conv-029', '2026-04-02', "another 3am page, I can't keep doing this"),
      ('conv-033', '2026-04-15', "design teams here don't do on-call, which honestly matters to me")],
     {'goals': ['career_design']}),
    ('career_pref_internal', 'preference', 'explicit', ['career'],
     'Prefers an internal transfer over job hunting at a new company.',
     [('conv-047', '2026-06-18', "I'd rather move teams internally than start over somewhere new")], {}),
    ('career_event_course', 'event', 'explicit', ['career', 'learning'],
     'Completed an evening UX research course and enjoyed the usability-testing project most.',
     [('conv-052', '2026-07-09', "finished the UX course! the usability testing project was my favorite")], {}),
    ('career_fact_portfolio', 'fact', 'explicit', ['career'],
     'Has three case studies drafted for a design portfolio.',
     [('conv-061', '2026-08-22', "I have three case studies drafted for the portfolio now")], {}),

    # Running
    ('run_half', 'goal', 'explicit', ['health'],
     'Training to run a half marathon in April.',
     [('conv-012', '2026-02-08', "signed up for the April half marathon!")], {}),
    ('run_why_stress', 'rationale', 'explicit', ['health', 'wellbeing'],
     'Uses running as the most reliable way to manage work stress.',
     [('conv-012', '2026-02-08', "running is the only thing that actually clears my head after work")],
     {'goals': ['run_half']}),
    ('run_why_milestone', 'rationale', 'explicit', ['health'],
     'Wants a concrete milestone to stay consistent through the winter.',
     [('conv-014', '2026-02-11', "I need a race on the calendar or I'll stop in January")],
     {'goals': ['run_half']}),
    ('run_knee', 'constraint', 'explicit', ['health'],
     'A past knee injury limits training to three runs per week.',
     [('conv-014', '2026-02-11', "my physio says max three runs a week because of my knee")],
     {'valid_from': '2026-02-11'}),
    ('run_pref_morning', 'preference', 'explicit', ['health', 'time'],
     'Prefers running early in the morning before work.',
     [('conv-016', '2026-02-20', "mornings are the only time I'll actually go")], {}),
    ('run_event_10k', 'event', 'explicit', ['health'],
     'Finished a 10K race in 54 minutes and felt strong at the end.',
     [('conv-071', '2026-10-05', "did the 10K in 54 minutes, felt like I had more in the tank")], {}),

    # Spanish
    ('es_goal', 'goal', 'explicit', ['learning', 'travel'],
     'Wants to hold everyday conversations in Spanish before a family trip to Guadalajara next summer.',
     [('conv-008', '2026-01-28', "I want to be conversational before we visit Guadalajara next summer")], {}),
    ('es_why_family', 'rationale', 'explicit', ['learning', 'relationships'],
     "Wants to talk directly with their partner's grandparents, who speak only Spanish.",
     [('conv-008', '2026-01-28', "Ana's grandparents only speak Spanish and I want to actually talk to them")],
     {'goals': ['es_goal']}),
    ('es_pref_speaking', 'preference', 'explicit', ['learning'],
     'Prefers live speaking practice over app drills.',
     [('conv-024', '2026-03-17', "apps bore me, I learn way more just talking to someone")], {}),
    ('es_time', 'constraint', 'explicit', ['learning', 'time'],
     'Can commit about 20 minutes a day to Spanish.',
     [('conv-024', '2026-03-17', "realistically I have 20 minutes a day for this")],
     {'valid_from': '2026-03-17'}),
    ('es_event_tutor', 'event', 'explicit', ['learning'],
     'Started weekly sessions with an online tutor and found them motivating.',
     [('conv-038', '2026-05-06', "first session with my tutor today, way more fun than I expected")], {}),
    ('es_fact_partner', 'fact', 'explicit', ['relationships'],
     "Partner's family lives in Guadalajara.",
     [('conv-008', '2026-01-28', "Ana's whole family is in Guadalajara")], {}),

    # Money
    ('money_fund', 'goal', 'explicit', ['finances'],
     'Building a six-month emergency fund.',
     [('conv-019', '2026-02-27', "goal is six months of expenses saved")], {}),
    ('money_why_switch', 'rationale', 'explicit', ['finances', 'career'],
     'Wants a financial cushion in case the move into design means a pay cut.',
     [('conv-019', '2026-02-27', "if I switch to design I might take a pay cut, so I want a cushion")],
     {'goals': ['money_fund', 'career_design']}),
    ('money_pref_simple', 'preference', 'explicit', ['finances'],
     'Prefers simple, automatic saving over actively managing investments.',
     [('conv-027', '2026-03-29', "I just want it automatic, I don't want to think about stocks")], {}),
    ('money_budget', 'constraint', 'explicit', ['finances'],
     'Can set aside about $600 a month after rent.',
     [('conv-027', '2026-03-29', "after rent I can save around 600 a month")],
     {'valid_from': '2026-03-29'}),

    # Creative
    ('art_book', 'goal', 'explicit', ['creative'],
     "Wants to write and illustrate a short picture book for their niece's birthday.",
     [('conv-043', '2026-05-30', "I want to make Lily a picture book for her 6th birthday")], {}),
    ('art_why_practice', 'rationale', 'inferred', ['creative', 'career'],
     'Sees illustration practice as building visual skills useful for design work.',
     [('conv-043', '2026-05-30', "plus it's good drawing practice for the design stuff"),
      ('conv-058', '2026-08-03', "sketching every day is helping my wireframes too")],
     {'goals': ['art_book', 'career_design']}),
    ('art_why_niece', 'rationale', 'explicit', ['creative', 'relationships'],
     'Wants to give a handmade gift that their niece can keep.',
     [('conv-043', '2026-05-30', "something she can keep, not just another toy")],
     {'goals': ['art_book']}),
    ('art_pref_watercolor', 'preference', 'explicit', ['creative'],
     'Enjoys watercolor more than digital illustration.',
     [('conv-049', '2026-06-25', "watercolor just feels better than drawing on the iPad")], {}),
    ('art_event_sketch', 'event', 'explicit', ['creative'],
     'Kept a 30-day sketching streak in August.',
     [('conv-063', '2026-09-01', "made it 30 days straight sketching!")], {}),
    ('art_etsy', 'goal', 'explicit', ['creative', 'finances'],
     'Considered selling prints online as a side income.',
     [('conv-050', '2026-06-27', "maybe I could sell prints on the side?")], {}),
    ('art_etsy_why', 'rationale', 'explicit', ['creative', 'finances'],
     'Was curious whether hobby art could cover the cost of supplies.',
     [('conv-050', '2026-06-27', "even if it just paid for paper and paint that'd be nice")],
     {'goals': ['art_etsy']}),

    # General
    ('gen_evenings', 'constraint', 'explicit', ['time'],
     'Weekday evenings are mostly free; weekends are usually busy with family.',
     [('conv-016', '2026-02-20', "weeknights are pretty open but weekends are family time")],
     {'valid_from': '2026-02-20'}),
    ('gen_city', 'fact', 'explicit', ['location'],
     'Lives in Chicago.',
     [('conv-002', '2026-01-09', "here in Chicago it's freezing")], {}),
    ('gen_pref_plans', 'preference', 'inferred', ['planning'],
     'Responds best to small weekly plans rather than long-range schedules.',
     [('conv-014', '2026-02-11', "just tell me what to do this week, not the whole plan"),
      ('conv-024', '2026-03-17', "a weekly checklist works way better for me")], {}),
]

CLUSTERS = [
    ('general', 'General', 'Cross-cutting constraints and facts that apply across goals.',
     ['gen_evenings', 'gen_city', 'gen_pref_plans'], {}),
    ('c_career', 'Career change',
     'Moving from backend engineering into product design: motivations, preferred path, training and portfolio.',
     ['career_design', 'career_senior', 'career_senior_why', 'career_why_users', 'career_why_burnout', 'career_pref_internal',
      'career_event_course', 'career_fact_portfolio', 'money_why_switch', 'art_why_practice', 'gen_evenings'], {}),
    ('c_running', 'Running & health',
     'Half-marathon training, why running matters, injury limits and scheduling preferences.',
     ['run_half', 'run_why_stress', 'run_why_milestone', 'run_knee', 'run_pref_morning', 'run_event_10k'], {}),
    ('c_spanish', 'Learning Spanish',
     "Becoming conversational before visiting a partner's family: motivation, study style and time available.",
     ['es_goal', 'es_why_family', 'es_pref_speaking', 'es_time', 'es_event_tutor', 'es_fact_partner',
      'gen_evenings'], {}),
    ('c_money', 'Savings',
     'Emergency-fund goal, why it matters now, saving style and monthly budget.',
     ['money_fund', 'money_why_switch', 'money_pref_simple', 'money_budget'], {}),
    ('c_creative', 'Art & illustration',
     "A picture book for a niece, watercolor practice and side ideas for selling art.",
     ['art_book', 'art_why_practice', 'art_why_niece', 'art_pref_watercolor', 'art_event_sketch',
      'art_etsy', 'art_etsy_why'], {}),
    ('c_side_income', 'Side income', 'Ideas for earning money from hobbies.',
     ['art_etsy', 'art_etsy_why'], {'status': 'merged', 'merged_into': 'c_creative'}),
]


def build():
    ids = {key: f'm_{i:04d}' for i, (key, *_rest) in enumerate(M, 1)}
    by_key = {}
    for i, (key, typ, support, scope, content, evidence, extra) in enumerate(M, 1):
        rec = {'type': typ, 'support': support, 'scope': scope, 'content': content,
               'evidence': [{'conv': c, 'msg': f'{c[5:]}-{n + 1}', 'date': d, 'excerpt': x, 'role': 'user'}
                            for n, (c, d, x) in enumerate(evidence)],
               'status': extra.get('status', 'active'), 'valid_from': extra.get('valid_from'),
               'valid_until': None, 'id': ids[key], 'last_supported_at': max(d for _, d, _ in evidence),
               'revision': {'supersedes': [], 'superseded_by': None, 'conflicts_with': [], 'evidence': []}}
        if typ == 'rationale':
            rec['goal_ids'] = [ids[g] for g in extra['goals']]
        by_key[key] = rec
    for key, (_k, *_r, extra) in zip(by_key, M):
        if 'superseded_by' in extra:
            newer = extra['superseded_by']
            by_key[key]['revision']['superseded_by'] = ids[newer]
            by_key[key]['valid_until'] = by_key[newer]['evidence'][0]['date']
            by_key[newer]['revision']['supersedes'].append(ids[key])
    memories = {rec['id']: rec for rec in by_key.values()}
    index = {'clusters': [{'id': cid, 'name': name, 'description': desc,
                           'members': [ids[k] for k in members], 'status': extra.get('status', 'active'),
                           **({'merged_into': extra['merged_into']} if 'merged_into' in extra else {})}
                          for cid, name, desc, members, extra in CLUSTERS]}
    meta = {'condition': 'goals_rationale', 'cutoff': '2026-11-01', 'budget_tokens': 2000,
            'created': '2026-11-02T09:00:00+00:00', 'note': 'Fictional demo memory; no participant data.'}
    OUT.mkdir(parents=True, exist_ok=True)
    for name, obj in (('memories.json', memories), ('index.json', index), ('meta.json', meta)):
        (OUT / name).write_text(json.dumps(obj, indent=2, ensure_ascii=False) + '\n')
    return OUT


if __name__ == '__main__':
    print(f'Wrote demo memory to {build()}')
