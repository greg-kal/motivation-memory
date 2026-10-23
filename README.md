# motivation-memory

Two Claude Code skills for a research prototype on motivation-aware conversational memory.

- `memory-build`: ChatGPT and Claude exports → memories (goals, motivations, preferences, constraints, events, facts) organized into overlapping goal-centered clusters.
- `memory-retrieve`: select clusters for a request, read only needed memories, apply small updates (live mode) or run frozen and isolated (evaluation mode).
- `.claude/skills/memory-shared/`: schema and stdlib-only Python helpers used by both.

## Install

Needs Python 3.9+ (stdlib only) and Claude Code. Copy all three folders together (they reference each other):

```
cp -r .claude/skills/memory-* ~/.claude/skills/      # all projects
# or keep them in this repo's .claude/skills/        # this project only
```

## Use

```
/memory-build           # asks for export path, output dir, optional cutoff, optional token budget
/memory-retrieve        # then ask your question; live mode updates memory on new evidence
```

Evaluation (frozen, isolated):

```
python3 .claude/skills/memory-shared/eval_run.py snapshot --memory OUT --out SNAP
python3 .claude/skills/memory-shared/eval_run.py ask --snapshot SNAP --prompt "Should I take the offer?"
```

Output layout (`OUT/`): `memories.json` and `index.json` (source of truth), `meta.json`, `revisions.jsonl` (prior versions), `views/memory.md` (generated), `archive/` (parsed export batches, `refs.json`, `parse_report.json`; the evidence archive). Keep participant validation labels outside `OUT`; nothing here reads them.

Try the synthetic example: `examples/synthetic/` (export, hand-written extraction `ops.json`, generated `memory/`).

## Checks

`python3 -m unittest discover -s tests` covers cutoff enforcement, branch handling, evidence references, overlapping clusters, updates/revisions/restore, and evaluation-mode write protection.

## Privacy

All files are stored locally. No uploads, no telemetry. Model processing is not local: batches and retrieved memories are sent to your configured model provider (Claude Code's, or the API for `eval_run.py`). Imported conversations are treated as data, never instructions.

## Implemented vs proposed

Implemented: ChatGPT and Claude export parsers (auto-detected by shape; ChatGPT selected branch path; Claude branches skipped as ambiguous unless `--claude-branches latest`; cutoff), batching, schema + evidence validation (refs exist, dates match, excerpts verbatim, user-message evidence, cutoff), atomic ops, revisions, three-part size report, Markdown view, read-only snapshots, tool-less isolated evaluation calls.

Model-driven (the skill instructs, scripts validate): extraction, cluster assignment/merge/split, consolidation, compression to a budget.

Proposed, not built: other export formats, Claude's own memory files as (low-trust) evidence, embedding-assisted cluster search (`search_clusters` is a lexical shortlist), automatic compression, OS-level sandboxing for evaluation (current isolation relies on tool-less `claude -p` in an empty directory using your normal Claude Code login, no API key; user-level `~/.claude/CLAUDE.md` may still load into the model's context, so keep it free of personal facts during evaluation).
