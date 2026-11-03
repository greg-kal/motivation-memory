"""Repeat each question under every configured condition, preserving every Router row."""
import argparse
import json
from pathlib import Path

from .conditions import load
from .report import summarize
from .router import Router
from .tinker import make_client


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config", required=True)
    p.add_argument("--questions", required=True)
    p.add_argument("--n", type=int, default=3)
    p.add_argument("--log", required=True)
    p.add_argument("--yes", action="store_true")
    a = p.parse_args()
    if a.n <= 0: p.error("n must be positive")
    questions = json.loads(Path(a.questions).read_text())
    questions = [q if isinstance(q, str) else q["question"] for q in questions]
    settings, conditions = load(a.config)
    estimate = 53000 * len(questions) * a.n
    print(f"Estimated prompt tokens: ~{estimate:,} ({len(questions)} questions × {a.n} repeats × four-condition reference cost)", flush=True)
    if not a.yes: p.error("paid run refused without --yes")
    path = Path(a.log)
    if path.exists(): p.error("log path already exists; preserve previous runs")
    router = Router(make_client(), settings, conditions, path)
    for question in questions:
        for _ in range(a.n): router.ask(question)
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    for condition, data in summarize(rows).items():
        print(condition, json.dumps({k: (min(v), max(v)) if isinstance(v, list) and v else v
                                     for k, v in data.items()}))


if __name__ == "__main__": main()
