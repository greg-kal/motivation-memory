# Participant workflow: one private workspace per person

Current implementation: local intake/audit and 36-question draft template creation; memory build skills; four answer conditions in the shared runner; blinded pairwise review and rating export. Question drafting and evidence validation still require researcher review. There is no automatic model-based question generator, four-way ranking, rank scoring, or rating aggregation yet.

## 1. Intake (no model calls)

From this repository:

```sh
python3 evals/init_participant.py --participant p02 --goals-rationale-memory /absolute/path/to/goals-rationale --goals-only-memory /absolute/path/to/goals-only
```

Omit the goals-only argument if it is still being built. This creates ignored `evals/private/p02/` with a store fingerprint/metadata report and separate labels, snapshots, logs, review and ratings directories. It does not copy raw histories or alter the input memory. It warns about missing cutoffs/budgets and mismatched configured values. It is not a certification that builds saw identical data or met budgets. Never use names as participant IDs in shared results. Existing directories are not overwritten.

## 2. Choose the track before generating answers

**Development now:** use completed histories to draft scenarios. Label memory-informed questions as development, validate excerpts against original user messages, and audit missing facts in raw history. Neither candidate memory IDs nor one architecture's clusters are a complete ground-truth inventory. Frame historical scenarios at their snapshot; do not silently assume current plans.

**Held-out temporal evaluation:** select an earlier timestamp from the original conversation timeline. Parse the original export at that cutoff and rebuild BOTH conditions from that prefix in fresh isolated workspaces. Hold later requests and labels separately. Do not merely filter the final memories by date: later messages may already have changed the content of older records. Do not restore individual records and assume you have reconstructed a historical state.

**Cross-platform prospective evaluation:** build both conditions from a frozen Claude prefix and use later ChatGPT requests as common prompts to the SAME answering model. Hold ChatGPT assistant answers and later user messages out. Include all immediate question context required to understand the request, equally in both conditions. A later life event unknown to both memories is not a fair personalization requirement. If evaluating updates, provide the new user evidence to both updating procedures before freezing new snapshots. Platform change is an additional distribution shift, not proof of a rationale-retention effect. Requests directly revealing the answer or restating the rationale are weak tests of historical memory and should be tagged or reclassified before results are seen.

## 3. Prepare labels and prompts separately

Copy the twelve fixed goal-understanding questions and twelve fixed controls exactly. Researchers instantiate twelve history-grounded goal-understanding patterns with source references, cutoff, acceptable alternatives, success criteria, and forbidden assumptions. Participant checks relevance; researcher checks original-message interpretation, chronology and evidence availability. Keep labels and held-out requests outside all workspaces used by the memory-build assistant. The ignored private workspace is an organizational boundary, not an OS security boundary. A model build session with broad file access can still open it: use an isolated build folder and restricted permissions.

Before running, finalize a minimal manifest containing IDs and exact questions. Keep a separate frozen rubric file. Do not pass labels to the answering model. No placeholder item should be scored. Match source histories, build model/settings, actual persistent budget and retrieval budget. Audit the full archive range separately from retained-evidence dates; the last retained citation is not the ingestion cutoff.

## 4. Generate matched answers

On the `claude-code` backend, run `.claude/skills/baseline-shared/eval_run.py probe --backend claude-code` on the configured machine. The default Tinker backend needs no probe. Snapshot both memory builds using the shared runner, then derive `no_clustering` from the goal-understanding store. `run_answers.py --include-no-memory --no-clustering-snapshot PATH` adds the two additional conditions. See the root README for the command sequence. The runner sends selected text to the model provider, which is Tinker by default. Real user data processing requires participant authorization. No provider calls occur in init_participant.py or the browser reviewer.

## 5. Blind, rate, return

Use evals/prepare_review.py with the two logs for the chosen comparison and finalized case manifest. It randomizes A/B and question order, producing review.json plus a private researcher-key.json. Give the participant only review.json. Run `python3 evals/serve_review.py --review PATH_TO_REVIEW_JSON --port 0` locally, choose A/B/Neutral, and export ratings. The launcher loads the prepared bundle directly; no participant upload or hosted access is required. Secure remote individual review delivery is pending. The site currently has owner-only access; participant access needs a deliberate sharing change or a separately hosted/local copy. File import happens in the browser, with no automatic submission or cross-device persistence. The participant returns the downloaded rating file via an agreed private channel.

## 6. Analyze after freezing

Join ratings by run/case IDs to the researcher key, deduplicate revised exports, retain Neutral and missing distinctly, and summarize at participant level using draft_protocol.md. Aggregation is planned, not yet automated. Goals-only excludes rationales; interpret the current comparison as a rationale-retention ablation. Add a same-information ordinary-memory comparison before claiming a structural advantage.
