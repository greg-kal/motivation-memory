# Office-hours MVP: what to show and ask

## Demonstration (no model answers needed)

1. Open the hosted interface on the owner's signed-in device: https://motivation-memory-review.creamy-glade-9113.chatgpt.site . Access remains owner-private.
2. Show the twelve fixed goal-understanding questions, twelve personalized patterns, and twelve fixed controls from `evals/question_bank.draft.md` in the repo.
3. Discuss the evaluation plan and questions below; they are kept out of the participant interface.
4. Review any participant-approved private development list locally, without publishing it.
5. Open the main site and choose Explore a demo to show A/B/Neutral voting. These are hand-written examples, not model results. The normal site has no question-bank or file-upload controls.

## Scope to propose

Frozen answering model; two existing memory builds plus no-memory and no-clustering answer conditions; small exploratory study with <=10 people. Thirty-six questions are the proposed workload, pending burden checks. Evaluate rationale-sensitive help and limits on personalization. Updating requires chronological before/after snapshots. Three researchers develop the method; new participants are reported separately. User preferences are the primary human outcome; evidence accuracy and memory efficiency are separate diagnostics.

## Decisions to ask the TA about

- Is excluding rationales a useful ablation, and should a same-information comparison be required before making an architectural claim?
- Is prompt-guided memory selection sufficiently specified, or do we need an explicit retention/update policy before evaluating?
- Which standard prompts have judgeable success criteria? Which grounded cases establish that reasons change a useful tradeoff?
- Should we prioritize earlier Claude cutoffs or later cross-platform requests? What evidence of temporal updating is sufficient?
- Is 36 questions per person a reasonable burden, especially with four answers? Which subset should be primary at N <=10?
- Is participant-level descriptive reporting with exploratory uncertainty appropriate? What should be preregistered/frozen?
- Which build and answer models, budgets and output-length constraints should be pinned? The repo currently runs Claude, while the initial proposal mentioned open weights.

## What exists versus pending

Built: import/store helpers, two memory builds plus no-memory and no-clustering answer conditions, frozen matched runner, log-to-blinded-pair packager, private intake audit, A/B/Neutral review and downloadable ratings, 36 draft questions and protocol.

Pending: final models/budgets; independently validated/frozen cases; matched actual builds; actual model answers; four-way ranking and scoring; participant access arrangements; rating aggregation; final statistical analysis; a stronger same-information comparison. No model training is part of the current study.

Do not present personal-memory-informed development questions as independent held-out tests, the hand-written demo as a model result, or planned analyses as completed software.
