# Memory and retrieval design (proposal for discussion)

Status: implemented in `pipeline/` (see [pipeline/README.md](../pipeline/README.md)); the items under "To decide before running" are still open.

## Conditions

| # | Condition | Memory store | Answer call sees |
|---|---|---|---|
| B | **No memory**: existing model via API | none | base prompt + question |
| E | **Ours**: goal-understanding (`goals_rationale`), clustered | goals-rationale build | base prompt + **memory layer** + question |
| A1 | **Ablation: no clustering** | E's records, cluster index removed | base prompt + memory layer + question |
| A2 | **Ablation: goals-only** (`goals_only`, no rationales) | derived frozen projection of E | base prompt + memory layer + question |

Contrasts: **E vs B** (does fetching memory help?), **E vs A2** (do goal rationales help?), **E vs A1** (does clustering help retrieval?).
All four conditions use the same model, settings, base prompt and question wording.

## Storage

- **B:** nothing is stored. Each question is a fresh API call with no history.
- **E:** records typed as goal / **rationale** / preference / constraint / event / fact. Each record has:
  - `support` (explicit or inferred), `status`, validity dates
  - evidence from at least one user message
  - for a rationale, `goal_ids` listing the goal record(s) it explains (empty if the goal cannot be identified)
  
  A rationale states *why* something matters to the user and is never invented. If it is inferred from a single conversation, its status is `uncertain`. Records go into overlapping, goal-centered clusters, plus `general`. Records are built chronologically up to a cutoff. A frozen snapshot exposes only `id, content, type, scope, support, status, valid_from, valid_until`, plus `goal_ids` on rationales, and the cluster index.
- **A1:** E's snapshot with the cluster index deleted. The records are identical, so only how records are found changes.
- **A2:** for the matched comparison, E's projected records minus rationales and its index minus removed IDs and empty clusters. Other projected records remain identical. The independent goals-only build is non-matched and exploratory. A human must inspect reason-like language remaining in non-rationale records.

## Retrieval (makes ours = no memory + one system-prompt layer)

Retrieval runs before the answer call, in separate stateless calls to the same model:

1. **Select clusters** (E, A2): the model sees the question and the cluster index, and picks up to `k` clusters.
2. **Select records:** the model ranks candidates and sees each candidate's token cost. Candidates are the chosen clusters plus `general` in E and A2, and every record in A1.
3. **Pack:** code keeps ranked records while they fit the retrieval budget `B_r`.
4. **Answer:** `BASE_SYSTEM + MEMORY_LAYER(records) + question`, a single call with no tools.

Rules:
- The memory layer has the same wording and format in E, A1 and A2. **Cluster names are not shown in it**, so clustering affects only which records are selected.
- The layer is always injected, even when it is empty ("no relevant memories"). This matters for the control questions.
- Each run logs the clusters, candidate count, included and dropped IDs, context tokens, number of calls, and a settings fingerprint.
- Report these differences rather than hiding them: number of calls (B 1, A1 2, E/A2 3) and A1's larger candidate pool.

This replaced the earlier read-only file tools in `pipeline/`, which added multi-turn tool use and did not enforce a retrieval budget.

## Grounding

| Choice | Basis |
|---|---|
| Extract, then update/merge/supersede | Mem0 |
| Goal-centered hierarchy; keep active only what the task needs | Weighted Memory Tree |
| Retrieval conditioned on the question | AdaMem (importance is task-dependent) |
| Goal rationales as explicit typed records | LoCoMo-Plus (answers depend on unstated goals); PersonaMem-v2 stores preferences, not rationales (≈ A2) |
| Inferred rationales kept visibly tentative | Balepur et al. (abductive inference) vs DeepPref (models struggle to infer goals) |
| Participants check inferred rationales | ThoughtTrace (self-reported reasons) |

## Evaluation link

- **S01–S12, H13–H24 (goal understanding):** expect E to rank best and A2 to be weakest on questions that need reasons, e.g. Q4.
- **C25–C36 (control):** expect no winner. These check that memory doesn't hurt through irrelevant personalization.
- **Scoring:** blinded, shuffled answers are ranked 1–4 per question. Compute each participant's mean rank per condition and category, then average participants equally.

## Implementation (done)

1. `pipeline/conditions.py`: `memory_dir` and the file tools are replaced by `snapshot` + `mode: clustered | flat`. The mode must match the snapshot's condition. `MEMORY_LAYER` and the retrieval templates are in the fingerprint.
2. `pipeline/retrieve.py` runs stages 1–2 and code packing. Templates, the token estimator and the parse fallbacks are imported from `baseline-shared/eval_run.py`, not copied. Stage 3 is the shared answer call.
3. `pipeline/runner.py`: memory conditions run retrieval, then one tool-free answer call. All model calls (retrieval, answers, ingest) go through Tinker's Anthropic-compatible API (`pipeline/tinker.py`).
4. Snapshots: E = `goals_rationale`, A1 = `no_clustering`, A2 = `goals_only`. Loading refuses an A1 whose records differ from E's.
5. `tests/test_pipeline.py` checks that:
   - the answer calls differ only by the memory layer
   - the budget is enforced by code
   - A1 never receives clusters
   - the layer is injected when empty
   - rationales keep `goal_ids`
   - the call counts are right
   - bad configs are refused

## To decide before running

- Retrieval budget `B_r` and cluster count `k`. Currently `retrieval_budget` is a placeholder of 2000 in the example config. `max_clusters` is `null` (no cap, as in `eval_run.py`). Stage 1's shared template doesn't ask for a ranked list, so if `k` is set, "first k listed" is an arbitrary cut.
- The persistent-memory budget, matched between E and A2.
- **The model on Tinker.** `thinkingmachines/Inkling` (64K context) is a placeholder default. The same model should build both stores and answer in every condition. Check that the chosen model supports `effort`, and that its context fits the largest ingest batch plus `max_tokens`.
- The exact wording of the memory layer.
- Whether ties are allowed in the ranking.
- **Rationale–goal linking at retrieval.** Rationales carry `goal_ids`, and the selector sees them, but nothing forces a selected rationale's goal into the context. Today the two are ranked and packed independently. A rationale can arrive without the goal it explains, and the layer then shows an ID the answering model cannot resolve. The options are:
  - (a) leave it as is (current behaviour, same as `eval_run.py`)
  - (b) pull in linked goals when they fit the budget
  - (c) pack each rationale together with its goals, or not at all

  (b) and (c) give E a retrieval rule that A2 lacks, so the E vs A2 contrast would no longer isolate rationale retention alone. Whatever is chosen should also go into `eval_run.py`, so the two runners stay identical.
- Note in the writeup: the proposal's rationale-driven *retention* ranking is out of scope for this plan.
