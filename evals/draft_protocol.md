# Four-condition memory benchmark: draft protocol

Status: draft, not preregistered. Freeze the question manifest, model and settings, budgets, exclusions, retry rule, and scoring before held-out runs. No participant data or results have been collected under this protocol.

## What the conditions test

Use the same pinned Claude Code model for each answer:

1. `no_memory`: the request with an empty personal-memory context.
2. `baseline`: the existing hierarchical, goal-clustered memory without motivations.
3. `motivation`: the existing motivation-aware, goal-clustered memory.
4. `no_clustering`: the motivation store's identical projected records, with no cluster index or cluster-selection call.

The first contrast asks whether fetched personal history improves answers over a model without memory. `baseline` removes motivations; `no_clustering` removes clustering. The motivation-versus-baseline contrast measures reasons retention, not superiority to an ordinary system allowed to keep the same reasons. The no-clustering condition exposes all active records to the record selector and uses one fewer model call, so record candidate counts and call costs differ; report both.

## Question manifest

Each participant's draft consists of 36 items in `question_bank.draft.json`:

- S01–S12: identical motivation-focused questions for all participants.
- H01–H12: history-specific motivation-focused patterns, completed from original user messages.
- C01–C12: identical controls answerable from the question alone.

The H items are placeholders. A researcher must check original-message references, cutoff, temporal state, acceptable alternative answers, and unsupported assumptions. The participant confirms relevance before seeing answers. If a pattern is unsupported, substitute another history-grounded motivation question under the same ID, recording the decision before outputs. Questions must not disclose the motivation the memory system is meant to retrieve. Fixed prompts also need review and approval; draft status is not eligibility.

For held-out temporal evaluation, rebuild both memory stores from the same earlier prefix. Keep later requests and labels away from both build sessions. Filtering a final memory by date cannot undo updates made from later evidence. Keep development cases and held-out cases in separate files and runs.

## Matched execution

Match the selected export, cutoff, branch policy, build model/settings, persistent-memory target, answer model/settings, retrieval budget, and question wording across conditions. Audit actual store sizes and input coverage. The `no_clustering` snapshot is derived from the same motivation store, so its records match exactly. `no_memory` has no store.

Use `baseline-shared/eval_run.py` for every condition. Probe isolation on the study machine. The runner makes one Claude call for no memory, two for no clustering (select records, answer), and three for each clustered condition (select clusters, select records, answer). It enforces a retrieval budget on assembled context and records settings and candidate IDs. Token estimates use compact JSON characters divided by four, not the model tokenizer. Report actual context size, memory/index/archive size, model calls, failures, latency and cost when available. Technical retries need the same rule for every condition; never selectively retry a poor answer.

## Review and scoring decision

The implemented local reviewer compares **two conditions at a time**, with randomized A/B position and question order. It records A, B, or Neutral and exports ratings; no automatic submission or persistence exists. Create separate blinded bundles for each planned pair using the corresponding two logs. Do not compare marginal A/B counts from different bundles as if they were a single four-way ranking. Keep the private condition key apart from the participant bundle.

The proposed four-condition outcome is a complete rank from 1 (best) through 4 (worst) for each question, with distinct ranks and incomplete items treated as missing. That UI and scoring code are deferred. Before implementing or collecting ranks, decide whether ties are allowed, how to handle order effects and participant burden, and which category/contrast is primary. A descriptive summary should compute each participant's mean rank per condition within the prespecified category, then average participant means equally. Lower rank is better. An evidence audit should separately mark unsupported claims and stale facts; preference alone does not establish correctness.

## Participants and limits

The proposal targets at most ten people: three researchers for development and up to seven new participants. Thirty-six four-answer rankings per participant would mean up to 360 ranked items and 1,440 model answers, a substantial burden that needs piloting before recruitment. Report development and new participants separately. Any uncertainty interval or test must use participants as independent units, not 36 questions as 36 independent people. This is preference evaluation, not RLHF training or evidence of lasting life benefit.

Real histories, personalized questions, keys and ratings stay outside Git and hosted static assets. Building sends selected chat text to the configured model provider; answering sends questions and selected memory context. Obtain participant agreement for that processing. Secure multi-user delivery, aggregate rank analysis, and a same-information ordinary-memory comparison remain pending.
