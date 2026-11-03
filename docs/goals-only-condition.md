# Goals-only condition

**Goal understanding** here means an evidence-grounded representation of (a) the outcomes a user has said they want or are pursuing (**goals**) and (b) the reasons the user has given for why those outcomes or choices matter to them (**goal rationales**), together with the preferences, constraints, experiences and facts that bear on those goals, and how all of these change over time. It is built from what the user wrote, not from inferred psychological states. It does not measure motivational strength, persistence, expectancy of success, autonomy versus pressure, or behavior change.

The goals-only condition is standard goal-aware personalization. It stores goals, preferences, constraints, experiences and facts in goal-centered clusters. It does not extract rationales or explain why goals matter. Everything except rationale retention is intended to match the goal-understanding condition.

The evaluation runner also supports a no-memory answer (`ask --no-memory`) and a no-clustering snapshot derived from the goal-understanding store (`snapshot --condition no_clustering`). These produce additional answer logs; the current participant review compares two logs at a time.

## Files

| Path | Role |
|---|---|
| `.claude/skills/build-baseline-memory/SKILL.md` | Goals-only build skill (directory name retained for slash-command compatibility) |
| `.claude/skills/use-baseline-memory/SKILL.md` | Goals-only retrieve/answer skill (directory name retained for compatibility) |
| `.claude/skills/baseline-shared/schema.json` | Goals-only schema: types, statuses, allowed fields, test-time projection |
| `.claude/skills/baseline-shared/bmem.py` | Store and CLI: validation, atomic ops, revisions, clusters, budgeted context, boundary lint, sizes, report |
| `.claude/skills/baseline-shared/eval_run.py` | **Condition-agnostic** evaluation runner (snapshot, ask, probe, check-settings) |
| `.claude/skills/memory-shared/parse_export.py` | Existing parser, reused unchanged, so both conditions get identical batches |
| `examples/baseline-synthetic/` | Goals-only ops for the same synthetic export as `examples/synthetic/`, plus the generated memory; directory name retained for compatibility |
| `tests/test_baseline.py` | Checks listed below |

## The boundary rule

Excluded: the `rationale` type, `goal_ids` links, and any record or clause whose job is to explain why the user pursues a goal. Everything else is kept, including evidence from which a reader could infer a rationale.

When a message combines an outcome and its reason, the build extracts the goals-only records it supports, drops the reason, and adds a `flag` op so a person can inspect the split. From the synthetic export:

> "I'm thinking about doing a PhD but I want to see if I actually enjoy independent research first. Can you suggest a project?"

| Goal-understanding | Goals-only |
|---|---|
| goal: Is considering doing a PhD. | goal: Is considering doing a PhD. |
| rationale: Wants to find out whether independent research is enjoyable before committing to a PhD. | goal: Is seeking independent research experience and wants a project suggestion. |
| | flag `conv-A/a1`: outcome + reason; reason not kept |

How leakage is enforced, and how strongly:

- **Code:**
  - The schema has no rationale type.
  - Unknown fields (`reason`, `why`, `importance`, ...) are rejected on add and update.
  - Excerpts are verified, then stored only in `archive/evidence.jsonl`, never in `memories.json`.
  - Snapshots contain only the projection `id, content, type, scope, support, status, valid_from, valid_until` of active records, plus cluster `id, name, description, memory_ids`.
  - `lint` flags purpose-clause phrases ("because", "so that", "in order to", "to see whether", "reasons", ...) in content, scope and cluster text.
  - `eval_run.py snapshot` refuses a goals-only store with an unacknowledged flag. An acknowledgment is tied to a hash of the text, so editing the text voids it.
- **Heuristic:** `lint` is a regular expression. It catches common purpose clauses but not every way of stating a reason ("Wants a PhD; enjoys research" passes). The build model's judgment and the human review of flags carry the rest.

## Differences from the goal-understanding implementation

| Area | Goal-understanding (`memory-shared`) | Goals-only | Why |
|---|---|---|---|
| Types | goal, rationale, preference, constraint, event, fact | goal, preference, constraint, experience, fact | The condition itself; `event` is renamed `experience` per spec |
| Evidence date field | `date` | `stated_at` | Spec naming; never shown to the answering model |
| Cluster member field | `members` | `memory_ids` | Spec naming; the runner normalizes both |
| Excerpts | Inside records; stripped at snapshot | Archive only (`archive/evidence.jsonl`) | Leakage requirement |
| Revisions file | `revisions.jsonl` at the root | `archive/revisions.jsonl` | Separate audit archive |
| Unknown record fields | Rejected | Rejected | Blocks ungrounded strength, importance, and expectancy fields |
| Batch order | Instructed | Enforced (`apply --batch N`; no evidence from unread batches) | Chronology |
| `search_clusters` | Top 8 by lexical score | All active clusters, lexically ordered | LLM assignment sees the whole index |
| Cluster integrity | Retiring/merging can strand records; self-merge allowed | Orphans return to `general`; self-merge and retiring `general` refused | Bug fixes found while reading the code; not applied to the existing code, which was left unchanged |
| Build report | None (`parse_report` + `size`) | `build_report.json` / `views/build_report.md` | Spec |
| Evaluation runner | `memory-shared/eval_run.py`: two stages, no budget, different prompt text | `baseline-shared/eval_run.py`: three stages, shared instruction, enforced budget | See below |

**Use `baseline-shared/eval_run.py` for both conditions.** It reads either store (`--condition goals_only|goals_rationale`), so both get the same instruction, templates, budget and flags. Running the goal-understanding condition through the old `memory-shared/eval_run.py` and goals-only through this one would confound the comparison.

Unchanged and matched: the parser and its flags, batch size, cutoff semantics, token estimator (chars/4 of compact JSON), extraction rules apart from the boundary, update rules (supersede, merge, conflicts → uncertain, no abandonment from silence), the clustering procedure, compression rules, and the three-part size report.

The build model can't be read by a script. Pass it with `init --build-model`; it is recorded in `meta.json` and the build report. Build both conditions with the same model.

The independently extracted goals-only build described above is non-matched and cannot isolate rationale retention. For a matched ablation, run `python3 -m pipeline.offline derive --source E_STORE --out A2_SNAPSHOT`. This frozen projected store preserves every surviving record and E's cluster membership minus rationale IDs and empty clusters. It does not erase reason-like wording in other records; audit that separately. It is a snapshot, not a writable ingest store.

## Evaluation procedure

```
S=.claude/skills/baseline-shared
# default backend is Tinker (.venv/bin/python, TINKER_API_KEY). With --backend claude-code, first run:
#   python3 $S/eval_run.py probe --backend claude-code --model MODEL   # once per machine/version; must say "isolated"
python3 $S/eval_run.py snapshot --memory OUT_B --condition goals_only --out SNAP_B
python3 $S/eval_run.py snapshot --memory OUT_G --condition goals_rationale --out SNAP_G
python3 $S/eval_run.py ask --snapshot SNAP_B --prompt "..." --budget 800 --model MODEL --log LOGS
python3 $S/eval_run.py ask --snapshot SNAP_G --prompt "..." --budget 800 --model MODEL --log LOGS
python3 $S/eval_run.py check-settings LOGS/*.jsonl               # must say identical
```

`ask` makes three fresh calls:
1. The cluster index goes in; chosen clusters come back.
2. The candidates (chosen clusters plus `general`) go in, with token costs; ranked IDs come back.
3. Code keeps ranked IDs in order while they fit the budget, and the answer is written from only those records.

Stdout is the answer alone. `LOGS/<condition>.jsonl` holds the request, clusters, candidate/selected/included/dropped IDs, context tokens, parse errors, operations, the exact command, the Claude Code version and a settings fingerprint.

### Enforced by code

- Snapshot holds only the projection, marked `FROZEN` with read-only permissions. `bmem.py` refuses every write, and opening the evidence archive, when `FROZEN` exists or `MEMORY_MODE=eval`.
- With `--backend tinker` (the default), each model call is one stateless Messages API request to Tinker. It carries the fixed system prompt, a pinned model, optional effort, and the prompt; it has no tools, no files and no session.
- With `--backend claude-code`, each model call is a new `claude -p` process with:
  - `--tools ""`, so no file, shell or web access;
  - `--no-session-persistence`, `--disable-slash-commands`, `--strict-mcp-config`, `--setting-sources ""`;
  - a fixed `--system-prompt`, a pinned `--model`, and an optional `--effort`;
  - a new empty temporary working directory, `MEMORY_MODE=eval` and `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1`.

  No call inherits the build conversation. The model only sees what the runner puts in the prompt.
- The retrieval budget is applied by code after the selector, whatever the selector returns.
- Log directories inside a snapshot or a memory directory are refused.
- `check-settings` fails if any logged call used a different backend, command or model, version, or prompt templates.

### Verified on this machine (2026-10-23, Claude Code 2.1.309, `claude-haiku-5-5`)

`probe` puts a canary in a `CLAUDE.md` and another in a file in the working directory.
- **Control** (same model, default flags): saw both canaries, so the probe can detect a leak.
- **Isolated** (runner flags): saw neither.

Verdict: `isolated`. No user-level `~/.claude/CLAUDE.md` was present. A real `ask` on both synthetic conditions gave identical settings fingerprints, and both contexts stayed under the 150-token budget.

### Requires participant/researcher setup

- Re-run `probe` after any Claude Code upgrade or settings change. The flags' behavior belongs to Claude Code, not to this repo.
- Without `ANTHROPIC_API_KEY`, `--bare` can't be used. The probe shows that CLAUDE.md discovery is off under the runner's flags, but that's an observation about this version, not a guarantee. With an API key, add `--bare` to every call in every condition.
- Give each condition's snapshot and logs separate directories. Don't keep raw exports, other conditions' stores or held-out test requests inside a snapshot (the runner never reads them, but humans running the build might).
- The build session can read anything its permissions allow. Code enforces the cutoff and batch order on what gets *stored*, but whether the build model stays out of held-out files depends on keeping those files outside the workspace.
- Organization-managed policy settings can't be disabled from the command line.

## Live mode limits

- In live use, the session model reads candidate records before calling `context`. The budget bounds the assembled context, not what the session has already seen. Strict budget isolation exists only in evaluation mode.
- Live evidence (`conv: "live:..."`) must be marked `role: user` and include the user's words. The code can't check those words against the actual transcript.

## Privacy

Everything is stored locally in the configured directories, and the scripts have no uploads or telemetry. Model calls do send content to the configured provider:
- during the build, batch text;
- in live use, the records that are read;
- in evaluation, the cluster index, candidate records and the request.
