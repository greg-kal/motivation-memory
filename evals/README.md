# Evaluation

Start with the [main walkthrough](../README.md). The supported participant entry point is `python -m pipeline.study`: it builds memory when given an export, then automatically opens the approval/evaluation app. With an existing memory, omit the export. You do not need manual snapshots, intake templates, or paired-answer bundles.

## Current implementation

- `pipeline.study`: one-command memory build → automatic evaluation handoff.
- `pipeline.app` / `guided.py`: local question drafting, approval, parallel condition answers, pairwise rating and persistence.
- `guided_server.py`, `guided/index.html`: loopback-only browser interface.
- `pairwise.py`: frozen 48-comparison allocation for 12 S/12 H/12 C questions; reduced sets are exploratory.
- `aggregate.py`, `statistics.py`: local report watcher, participant-weighted summaries and exploratory Davidson estimates.
- `question_bank.draft.json`: common S/C questions and H drafting patterns. A question bank is not a validated instrument.

See [participant workflow](participant_workflow.md), [app details](GUIDED.md), [analysis](ANALYSIS.md), and [study protocol](draft_protocol.md).

Ratings save on every choice. Ties, explicit skips and unanswered comparisons remain distinct. Aggregation verifies private assignment keys and run compatibility. Researcher pilots and new participants require separate reports. Automatic Drive sharing and notifications are not implemented.

## Compatibility utilities

`init_participant.py`, `run_answers.py`, `prepare_review.py`, and `serve_review.py` remain available for old studies and manual researcher workflows. They are not steps in the current participant path. Their legacy A/B/Neutral bundles and exports must not be silently mixed with version-2 guided ratings.

The local demo contains hand-written examples. The hosted demo is not the participant delivery system. Do not publish personal bundles as static assets.
