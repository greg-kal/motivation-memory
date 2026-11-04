# Evaluation tooling

For the combined Chat + Evaluation app (`python -m pipeline.app`), including automatic draft → approve → parallel answers → 48 blinded pairwise judgments, see [Guided evaluation](GUIDED.md). It starts from a completed memory build and uses the same answer runner as the live browser pipeline.

Start with the [repo-wide setup and walkthrough](../README.md). It covers cloning, Claude skill invocation on your own exports, question drafting and validation, answer generation, and local review. No hosted-site permission is required.

For local aggregate statistics, graphs, and an independent watcher that works with a running evaluation, see [Aggregate reports](ANALYSIS.md).

## Tools

- `init_participant.py`: creates an ignored private workspace and audits completed stores; no model calls.
- `question_bank.draft.json` / `.md`: twelve fixed goal-understanding questions, twelve history-grounded patterns, and twelve fixed controls; not validated participant questions.
- `run_answers.py`: runs approved cases through the two memory snapshots, optionally adding no-memory and no-clustering answers. Calls go to Tinker by default (`--backend tinker`; needs `TINKER_API_KEY` and `.venv/bin/python`). `--backend claude-code` uses Claude Code instead. Needs an explicit model and budget, and makes paid provider calls.
- `prepare_review.py`: checks paired logs and randomizes cases/A-B positions; writes a blinded review and separate researcher key.
- `serve_review.py`: opens the local interface, optionally loading one review. Uses only a temporary static directory and loopback networking; no raw-memory ingestion or model calls.
- `draft_protocol.md`: planned study/analysis, not completed evidence or analysis software.
- `participant_workflow.md`: data separation and cutoff considerations.

## Local interface

```sh
python3 evals/serve_review.py --port 0
# With a prepared personal review:
python3 evals/serve_review.py --review evals/private/p02/review/run01/review.json --port 0
```

Export ratings before closing. The participant does not need to upload files. The hosted page is a demonstration; secure multi-user hosting is future work. Never commit or deploy personal review bundles, question labels or researcher keys. Use a separate local review session for each participant.

## Analysis boundaries

This is human preference evaluation, not RLHF training. Neutral and missing are different. The current UI compares two conditions at a time; four-way ranking and rank scoring are pending. Deduplicate revised exports; unblind using the matching private run ID and key. Summarize by participant and report development/new-user results separately. Goals-only deliberately excludes rationales, so this comparison alone cannot establish a structural advantage over a same-information ordinary memory system. See the draft protocol for planned evidence checks, resource statistics and small-sample limitations.
