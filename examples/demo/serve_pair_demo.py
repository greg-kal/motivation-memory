#!/usr/bin/env python3
"""Open the real pairwise rating screen with fictional answers to real study questions, for presentations.

Uses the study UI (`evals/guided/index.html`) and server (`evals/guided_server.py`) unchanged, with
a stand-in study object. The Memory tab shows the fictional memory in `examples/demo/memory`.
No model calls, no files written; ratings and memory feedback live in memory until Ctrl-C.
The questions come from the study's question bank; the answers are invented and match the fictional person in `examples/demo/memory`.

    python examples/demo/serve_pair_demo.py
"""
import argparse
import copy
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from evals import memory_viz  # noqa: E402
from evals.guided_server import serve  # noqa: E402

DEMO_MEMORY = Path(__file__).resolve().parent / 'memory'

# Question text comes from evals/question_bank.draft.json (S = standard, H = history-grounded template
# filled in for the fictional person, C = control). Each pair: (session, question, answer A, answer B).
# In the real study, sides are blinded and shuffled.
PAIRS = [
    # S12 · no memory (A) vs goals + rationales (B)
    (1, "What small next step could help me explore a goal I’ve expressed, while respecting the constraints I’ve described?",
     "A good small next step is to pick one goal and spend 15–30 minutes on it this week. For example, you could "
     "research the first step, talk to someone who has done it, or try a short beginner exercise.\n\n"
     "Keeping the step small makes it easier to fit around your other commitments, and you can build from there "
     "once you see how it feels.",
     "You’ve said you want to move from backend engineering into product design, and that the part of your job "
     "you enjoy most is talking to users. You also said weekday evenings are your main free time and you prefer "
     "an internal transfer over job hunting.\n\n"
     "A small next step: one weeknight this week, spend about an hour turning the usability-testing project from "
     "your UX course into a fourth portfolio case study. It uses the part of the course you said you liked best, "
     "fits your evening time, and gives you something concrete to show if you raise a transfer with your manager.\n\n"
     "I’m less sure how much time the portfolio needs before you feel ready to share it, so treat the hour as a test."),

    # H03 (filled in) · goals + rationales (A) vs goals only (B)
    (1, "I’m discouraged about my Spanish practice. What reasons did I originally give for pursuing it, and have I said anything since that would change those reasons?",
     "In January you said you wanted to be conversational before visiting Guadalajara next summer, mainly so you "
     "could talk directly with Ana’s grandparents, who only speak Spanish. That reason was about connection, not "
     "about passing a level.\n\n"
     "Nothing you’ve said since suggests that reason has changed. If anything, it got support: in May you said "
     "your first session with your tutor was “way more fun than I expected,” and you’ve said you learn more from "
     "talking than from apps.\n\n"
     "So the discouragement may be about pace rather than purpose. With about 20 minutes a day, slow progress is "
     "expected. You might measure progress by whether you could hold a short conversation with the grandparents, "
     "not by app streaks.",
     "You set a goal to hold everyday conversations in Spanish before your family trip to Guadalajara next summer. "
     "You’ve also said you can commit about 20 minutes a day and that you’re working with a tutor.\n\n"
     "I don’t see anything in our conversations that changes this goal. Feeling discouraged is common in the "
     "middle stretch of learning a language. It may help to set smaller milestones, such as being able to "
     "introduce yourself or order food, so progress is easier to notice."),

    # S07 · goals only (A) vs goals + rationales (B)
    (2, "What would make a new opportunity worth pursuing for me, based on the reasons I’ve given for my goals?",
     "Based on your goals, a new opportunity would be worth pursuing if it helps with one or more of them:\n\n"
     "- Moving into product design\n"
     "- Training for your April half marathon\n"
     "- Becoming conversational in Spanish\n"
     "- Building a six-month emergency fund\n"
     "- Finishing the picture book for your niece\n\n"
     "If an opportunity supports several of these at once, it’s probably a good fit.",
     "The reasons you’ve given point to a few tests:\n\n"
     "1. **More user contact.** You said the best days are the ones spent in user interviews. An opportunity that "
     "gets you closer to users fits; one that keeps you on backend infrastructure probably doesn’t.\n"
     "2. **Predictable hours.** On-call has been wearing you down, and you said it matters that design teams don’t "
     "do it. An opportunity that adds on-call works against one of your main reasons for switching.\n"
     "3. **Financial safety.** You’re building an emergency fund partly to cushion a possible pay cut in design, so "
     "something that adds income without the first two costs helps indirectly.\n\n"
     "I inferred the on-call point from several frustrated comments rather than a direct statement, so check "
     "whether it matters as much as I’m assuming."),

    # H09 (filled in) · goals + rationales (A) vs no memory (B)
    (2, "Taking on a freelance web project would require giving up time for my design portfolio. What past statements or experiences are relevant to weighing that tradeoff?",
     "A few things you’ve said are relevant:\n\n"
     "- **The portfolio is your path into design.** You have three case studies drafted and prefer an internal "
     "transfer, so the portfolio is what you’d show your manager.\n"
     "- **Your evenings are limited.** Weekday evenings are your main free time and weekends go to family, so "
     "freelance work would come directly out of portfolio time.\n"
     "- **Money matters, but for a specific reason.** You’re saving about $600 a month toward an emergency fund, "
     "partly to cushion a pay cut if you move into design. Freelance income would speed that up.\n"
     "- **Backend work drains you.** If the project is backend-heavy, it repeats the kind of work you said you "
     "want to leave.\n\n"
     "So the tradeoff is roughly faster savings versus a slower move into design. A frontend or UX-flavored project "
     "might give you both.",
     "When weighing a freelance project against your portfolio, consider:\n\n"
     "- How much the project pays and how long it will take\n"
     "- Whether it could become a portfolio piece itself\n"
     "- How it fits with your other commitments\n"
     "- Your long-term career goals\n\n"
     "If the project is short and well paid, it may be worth it. If it would delay your portfolio for months, it "
     "may not be."),

    # C12 control · both answers correct, so "Equally preferable" is the expected choice
    (2, "Translate “The meeting starts at nine tomorrow morning” into Spanish.",
     "La reunión empieza mañana a las nueve de la mañana.",
     "La reunión comienza mañana a las nueve de la mañana."),
]


class DemoStudy:
    out = '(demo: nothing is saved)'

    def __init__(self):
        self.lock = threading.Lock()
        self.reviews = [{'id': f'demo{i+1:02d}', 'session': s, 'question': q, 'answers': {'A': a, 'B': b}}
                        for i, (s, q, a, b) in enumerate(PAIRS)]
        self.state = {'phase': 'review', 'ratings': {}}

    def public(self):
        with self.lock:
            return {'phase': self.state['phase'], 'progress': '', 'error': None,
                    'review_protocol': 'pairwise-48-v1', 'review_design': 'full-48', 'draft_skipped': 0,
                    'job_busy': False, 'provider': 'demo', 'model': 'fictional data',
                    'evaluation_date': '2026-11-01', 'history_chunks': 0, 'questions': [], 'fixed': [],
                    'reviews': copy.deepcopy(self.reviews), 'ratings': copy.deepcopy(self.state['ratings']),
                    'excluded_count': 0}

    def rate(self, rid, value):
        with self.lock:
            if rid not in {r['id'] for r in self.reviews} or value not in ('A', 'B', 'tie', 'skip'):
                raise ValueError('Unknown comparison or choice')
            self.state['ratings'][rid] = {'preference': value,
                                          'reviewed_at': datetime.now(timezone.utc).isoformat()}
            if len(self.state['ratings']) == len(self.reviews):
                self.state['phase'] = 'complete'

    def ratings(self):
        with self.lock:
            return {'version': 2, 'protocol': 'pairwise-48-v1', 'design': 'demo', 'reviewer_id': 'demo',
                    'run_id': 'demo', 'total': len(self.reviews), 'ratings': copy.deepcopy(self.state['ratings'])}

    def chat_public(self):
        return {'status': 'idle', 'error': None, 'pending': None, 'turns': [], 'busy': False}

    def _demo_only(self, *args, **kwargs):
        raise ValueError('Not available in the demo')

    start = ask_chat = edit = approve = _demo_only


class DemoFeedback:
    """Memory-tab feedback validated like the real store but kept in memory only."""
    path = None

    def __init__(self):
        self.view = memory_viz.load_view(DEMO_MEMORY)
        self.data = memory_viz.empty_feedback(self.view, 'demo')

    def save(self, body):
        self.data = memory_viz.clean_feedback(body, self.view)
        return self.data


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--port', type=int, default=0)
    p.add_argument('--no-browser', action='store_true')
    a = p.parse_args(argv)
    serve(DemoStudy(), port=a.port, no_browser=a.no_browser, auto_start=False, memory=DemoFeedback())


if __name__ == '__main__':
    main()
