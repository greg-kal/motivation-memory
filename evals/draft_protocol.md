# Four-condition goal-understanding memory benchmark: draft protocol

Status: current development protocol, not preregistered. The guided pairwise workflow and exploratory aggregate reporting are implemented; confirmatory analysis is not frozen. Freeze the question manifest, model and settings, budgets, exclusions, retry rule, and scoring before held-out runs. Software availability does not establish validated research results.

## What the conditions test

Use the same pinned provider and model for each answer (`MODEL_PROVIDER=tinker|anthropic` through `pipeline/tinker.py`; the CLI also offers the legacy `claude-code` backend):

1. `no_memory`: the request with an empty personal-memory context.
2. `goals_only`: goals, preferences, constraints, experiences, and facts in goal-centered clusters, with goal rationales removed.
3. `goals_rationale`: the goal-understanding store, including evidence-grounded goals and goal rationales, in goal-centered clusters.
4. `no_clustering`: the goal-understanding store's identical projected records, with no cluster index or cluster-selection call.

The first contrast asks whether fetched personal history improves answers over a model without memory. `goals_only` versus `goals_rationale` tests rationale retention only when A2 is derived from E's same records. The independently extracted goals-only store is non-matched and exploratory. `goals_rationale` versus `no_clustering` tests clustering, although `no_clustering` exposes all active records to the record selector and uses one fewer model call; report record candidate counts and call costs.

## Question manifest

Each participant's draft consists of 36 items in `question_bank.draft.json`:

- S01–S12: identical goal-understanding questions for all participants.
- H01–H12: history-grounded goal-understanding patterns, completed from original user messages.
- C01–C12: identical controls answerable from the question alone.

Every S and H item records whether it fits the represented construct. The revised bank focuses on goal-relevant reflection: meaningful experiences, overlooked progress, prioritization, original reasons, relevant past experiences, and reconsideration. Meaningfulness is a participant-endorsed interpretation, not an objective measure of motivation. The `in_scope` labels do not establish validity. Follow the construct and review guidance in `question_bank.draft.md`, including explicit relative-date windows, participant confirmation of emotional premises, and preserving previous frozen manifests. Do not pool answers to old and revised wording under the same ID. A researcher must check original-message references, cutoff, temporal state, acceptable alternatives, success criteria, and unsupported assumptions. The participant confirms relevance before seeing answers. If a pattern is unsupported, substitute another history-grounded question under the same ID, recording the decision before outputs. Questions must not disclose the rationale the memory system is meant to retrieve. Fixed prompts also need review and approval; draft status is not eligibility. A `frozen_held_out` item cannot run with empty `acceptable_behavior` or `success_criteria`.

For held-out temporal evaluation, rebuild both memory stores from the same earlier prefix. Keep later requests and labels away from both build sessions. Filtering a final memory by date cannot undo updates made from later evidence. Keep development cases and held-out cases in separate files and runs.

## Matched execution

Match the selected export, cutoff, branch policy, build model/settings, persistent-memory target, answer model/settings, retrieval budget, and question wording across conditions. Audit actual store sizes and input coverage. The `no_clustering` snapshot is derived from the same goal-understanding store, so its records match exactly. `no_memory` has no store.

Use `baseline-shared/eval_run.py` for CLI evaluation or the API Router with the same frozen snapshots. Probe isolation only for the legacy Claude Code backend. The runner makes one model call for no memory, two for no clustering (select records, answer), and three for each clustered condition (select clusters, select records, answer). It enforces a retrieval budget on assembled context and records settings and candidate IDs. Token estimates use compact JSON characters divided by four, not the model tokenizer. Report actual context size, memory/index/archive size, model calls, failures, latency and cost when available. One model builds memory, retrieves it, and answers, limiting stage independence.

Any answer marked `retrieval_degraded` (CLI: nonempty `degraded`) is excluded from preference scoring. Rerun that question once under identical settings and keep both rows in the log. If the rerun is also degraded, exclude it too; do not rerun again. `evals/run_answers.py` and the API Router implement this rule. `evals/prepare_review.py` refuses degraded CLI rows; use a clean rerun for review. Never selectively retry a poor answer.

## Review and scoring

The guided workflow drafts up to twelve history-grounded questions, combines them with 24 common questions, and waits for participant approval. Invalid candidates are logged and skipped; researcher evidence/rubric validation remains separate. Approval freezes the question manifest and pairwise allocation before answer generation. Ratings save immediately and have a versioned schema. This is a development workflow unless researchers independently establish held-out validity.

Use blinded pairwise preference judgments, not four-answer rankings. For 12 S/12 H/12 C questions, assign each question one of the six architecture pairs, twice per pair per category (36 judgments). Add twelve goals-only versus goals+rationales comparisons on eligible S/H questions (48 total). Balance sides within category/pair, split into two sessions of 24, and put repeated questions in opposite sessions. The seed and assignment stay private and fixed across resume. Reduced question sets receive a reduced exploratory schedule; failed generation removes assigned judgments without outcome-dependent replacements.

Participants choose Prefer A, Prefer B, Equally preferable, or Cannot judge / skip. Ties are observed preferences; skips and unanswered items are missing. Legacy A/B/Neutral studies retain their original format and are not merged automatically.

The primary outcome is participant-weighted preference for goals+rationales over goals-only on equally weighted S/H categories. Controls are analyzed separately. The implemented reporter provides descriptive results and exploratory penalized Davidson estimates with participant-bootstrap uncertainty; it is not the proposed hierarchical Bayesian model. It does not certify power or support a definitive ordering from seven people. See [analysis methods](ANALYSIS.md) for weighting, missingness, model penalties and output details, and [pairwise design](pairwise_design.proposed.md) for the design rationale and remaining scientific decisions.

An independent evidence audit should mark unsupported claims and stale facts; preference alone does not establish correctness. Report architecture-specific failures alongside preference estimates on jointly valid outputs.

## Claims this study can and cannot support

The strongest claim a successful study could support is: **keeping evidence-grounded reasons for a user's goals can make personalized answers more preferable on reason-sensitive questions.**

It would not establish that the system understands motivation, that a dedicated rationale category beats same-information ordinary memory, that users became more motivated, that answers were more psychologically accurate, or that the system improved persistence or real-world outcomes. User effort, persistence, engagement, behavior change, and questionnaire scores are not measured.

## Participants and limits

The proposal targets at most ten people: three researchers for development and up to seven new participants. The full design produces 48 pairwise judgments and 144 answers per participant. With ten participants this is at most 480 judgments and 1,440 answers before generation exclusions. Pilot reading time and fatigue before recruiting new participants. Report development and new participants separately. Any uncertainty interval or test must use participants as independent units, not 36 questions as 36 independent people. This is preference evaluation, not RLHF training or evidence of lasting life benefit.

Real histories, personalized questions, keys and ratings stay outside Git and hosted static assets. Building sends selected chat text to the configured model provider; answering sends questions and selected memory context. Obtain participant agreement for that processing. Local exploratory aggregate reporting is implemented. Secure multi-user delivery, Drive upload/notifications, confirmatory analysis, and a same-information ordinary-memory comparison remain pending.
