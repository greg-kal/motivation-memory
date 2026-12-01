# Changelog

## Unreleased

### Memory tab in the study app (2026-12-01)

- The study app now has a **Memory** tab beside Evaluation and Chat that embeds the memory cluster browser; its feedback saves to `<study-dir>/memory-feedback.json`. Rating behavior is unchanged.
- Added a fictional demo memory (`examples/demo/`) and a no-save demo of the rating screen and Memory tab.

### Memory cluster review (2026-11-22)

- Added `evals.memory_viz`, a local, read-only browser for a built goals+rationales memory. It shows clusters, goal → reason structure, evidence and revisions. It collects per-memory accuracy, per-cluster coherence, naming and misplacement feedback, and overall feedback, saved privately per memory-build fingerprint. `--static` writes a standalone page.

### Automated study workflow (2026-11-04)

- Replaced the participant setup docs with the virtual-environment and Tinker API workflow; Claude Code, manual paired bundles and two independent memory builds are no longer the recommended path.
- Added `pipeline.study`: build a goals+rationales memory from an export, then automatically open evaluation after successful validation. Omit the export for an existing memory.
- Configured DeepSeek as the Tinker default, with the optional effort override omitted. The evaluation inherits its build model unless overridden.
- Added automatic personalized question drafting, local approval/edit/replacement, matched derived snapshots, four parallel condition answers per question, and saved ratings. Invalid draft candidates are privately logged and skipped; network failures remain resumable. Removed personalized-question Skip while preserving answer-level cannot-judge responses.
- Added a frozen 48-comparison schedule for full 36-question studies, two review sessions, separate tie/skip outcomes, and version-2 rating exports. Legacy studies retain their protocol.
- Added an independent aggregate watcher, versioned local HTML/CSV/JSON/SVG reports, participant-weighted preference summaries and exploratory penalized Davidson models with participant-bootstrap uncertainty. Researcher pilot and new-participant cohorts remain separate.
- Documented remaining work: independent evidence/rubric validation, confirmatory analysis, stronger same-information baselines, remote hosting and automatic Drive/email delivery.

### Earlier representation changes

- Reframed the project from “motivation-aware memory” to goal-understanding memory: evidence-grounded goals, goal rationales, and the preferences, constraints, experiences, and facts that bear on them.
- Renamed the stored `motivation` type to `rationale`, conditions `motivation`/`baseline` to `goals_rationale`/`goals_only`, evaluation category `motivation` to `goal_understanding`, and retrieval metric `motivation_recall` to `rationale_recall`; deprecated aliases remain accepted with warnings.
- Added rationale-to-goal `goal_ids`, designated-record `goal_recall`, construct-fit annotations, held-out rubric validation, and regenerated synthetic fixtures.
- Reclassified S05 and H08 as beyond the represented construct and added coverage for frozen/idempotent migrations, condition-alias settings checks, canonical logged conditions, and `goal_recall` across all memory conditions.
- Existing goal-understanding stores can be rewritten in place with `python3 .claude/skills/memory-shared/mem.py --dir PATH migrate`. Existing goals-only stores can use the corresponding `baseline-shared/bmem.py` command. Migration refuses frozen snapshots and is idempotent.
