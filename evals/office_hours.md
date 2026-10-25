# Office-hours MVP: what to show and ask

## Demonstration (no model answers needed)

1. Open the hosted interface on the owner's signed-in device: https://motivation-memory-review.creamy-glade-9113.chatgpt.site . Access remains owner-private.
2. Show the six standard prompts and twelve personalized patterns from `evals/question_bank.draft.md` in the repo.
3. Discuss the evaluation plan and questions below; they are kept out of the participant interface.
4. Review any participant-approved private development list locally, without publishing it.
5. Open the site with `?demo=1` and choose Explore a demo to show A/B/Neutral voting. These are hand-written examples, not model results. The normal site has no question-bank or file-upload controls.

## Scope to propose

Frozen answering model; two existing memory conditions; small exploratory study with <=10 people. Six fixed prompts and twelve grounded patterns are a workload target. Evaluate motivation-sensitive help, ordinary recall, and limits on personalization. Updating requires chronological before/after snapshots. Three researchers develop the method; new participants are reported separately. User preferences are the primary human outcome; evidence accuracy and memory efficiency are separate diagnostics.

## Decisions to ask the TA about

- Is excluding reasons a useful ablation, and should a same-information baseline be required before making an architectural claim?
- Is prompt-guided memory selection sufficiently specified, or do we need an explicit retention/update policy before evaluating?
- Which standard prompts have judgeable success criteria? Which grounded cases establish that reasons change a useful tradeoff?
- Should we prioritize earlier Claude cutoffs or later cross-platform requests? What evidence of temporal updating is sufficient?
- Is 18 questions per person a reasonable burden? Which subset should be primary at N <=10?
- Is participant-level descriptive reporting with exploratory uncertainty appropriate? What should be preregistered/frozen?
- Which build and answer models, budgets and output-length constraints should be pinned? The repo currently runs Claude, while the initial proposal mentioned open weights.

## What exists versus pending

Built: import/store helpers, two memory conditions, frozen matched runner, log-to-blinded-review packager, private intake audit, question preview/import, A/B/Neutral review and downloadable ratings, draft question patterns and protocol.

Pending: final models/budgets; independently validated/frozen cases; matched actual builds; actual model answers; participant access arrangements; rating aggregation; final statistical analysis; a stronger same-information comparison. No model training is part of the current study.

Do not present personal-memory-informed development questions as independent held-out tests, the hand-written demo as a model result, or planned analyses as completed software.
