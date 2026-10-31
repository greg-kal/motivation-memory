# Changelog

## Unreleased

- Reframed the project from “motivation-aware memory” to goal-understanding memory: evidence-grounded goals, goal rationales, and the preferences, constraints, experiences, and facts that bear on them.
- Renamed the stored `motivation` type to `rationale`, conditions `motivation`/`baseline` to `goals_rationale`/`goals_only`, evaluation category `motivation` to `goal_understanding`, and retrieval metric `motivation_recall` to `rationale_recall`; deprecated aliases remain accepted with warnings.
- Added rationale-to-goal `goal_ids`, designated-record `goal_recall`, construct-fit annotations, held-out rubric validation, and regenerated synthetic fixtures.
- Reclassified S05 and H08 as beyond the represented construct and added coverage for frozen/idempotent migrations, condition-alias settings checks, canonical logged conditions, and `goal_recall` across all memory conditions.
- Existing goal-understanding stores can be rewritten in place with `python3 .claude/skills/memory-shared/mem.py --dir PATH migrate`. Existing goals-only stores can use the corresponding `baseline-shared/bmem.py` command. Migration refuses frozen snapshots and is idempotent.
