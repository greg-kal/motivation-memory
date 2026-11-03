"""Route one question to every enabled condition and log the result.

The control (no memory) always runs; enabled memory conditions run alongside it. Answers get
shuffled slot numbers; the slot-to-condition key is written to the log, never shown in blind mode.
"""
import json
import random
import secrets
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from . import runner

MAX_QUESTION_CHARS = 8000


class Router:
    def __init__(self, client, settings, conditions, log_path, rng=None):
        self.client, self.settings, self.conditions = client, settings, conditions
        self.log_path = Path(log_path)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self.fingerprint = settings.fingerprint(conditions)
        self.rng = rng or random.SystemRandom()
        self._lock = threading.Lock()

    @property
    def active(self):
        return [c for c in self.conditions if c.enabled]

    def ask(self, question, session=None, rerun_degraded=True, rerun_of=None):
        question = (question or "").strip()
        if not question:
            raise ValueError("question must not be empty")
        if len(question) > MAX_QUESTION_CHARS:
            raise ValueError(f"question is longer than {MAX_QUESTION_CHARS} characters")
        conds = self.active
        with ThreadPoolExecutor(max_workers=len(conds)) as pool:
            results = list(pool.map(lambda c: runner.run(self.client, self.settings, c, question), conds))
        slots = list(range(1, len(results) + 1))
        self.rng.shuffle(slots)
        for r, s in zip(results, slots):
            r["slot"] = s
        record = {"id": secrets.token_hex(8), "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                  "session": session, "question": question, "fingerprint": self.fingerprint,
                  "rerun_of": rerun_of, "preference_eligible": not any("retrieval_degraded" in r["flags"] for r in results),
                  "settings": self.settings.__dict__,
                  "skipped": [c.id for c in self.conditions if not c.enabled],
                  "results": sorted(results, key=lambda r: r["slot"])}
        with self._lock, open(self.log_path, "a") as f:
            f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
        if rerun_degraded and any("retrieval_degraded" in r["flags"] for r in results):
            self.ask(question, session=session, rerun_degraded=False, rerun_of=record["id"])
        return record


def public_view(record, blind):
    """What the UI may see. Blind mode drops condition ids and every per-condition diagnostic."""
    answers = []
    for r in record["results"]:
        a = {"slot": r["slot"], "answer": r["answer"] or "", "error": bool(r["error"])}
        if not blind:
            a.update({k: r[k] for k in ("condition", "error", "flags", "calls", "retrieval", "usage",
                                        "latency_s", "served_by")})
        answers.append(a)
    return {"id": record["id"], "question": record["question"], "answers": answers}
