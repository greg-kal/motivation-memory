# Office-hours demonstration and research questions

## Show the implemented workflow

1. Follow the [main README](../README.md): virtual environment, API credentials, unpacked conversation export.
2. Run `pipeline.study` to build one goals+rationales memory and automatically open evaluation. For an existing completed memory, omit `--export`.
3. Show question approval: 12 history-grounded drafts plus 24 common prompts. Explain that exact-evidence checks and participant relevance approval do not replace researcher validation.
4. Show blinded pairwise rating: 48 judgments in two sessions for a full question set, with separate ties and skips and immediate local persistence.
5. Show local aggregate reports using synthetic examples or an explicitly authorized cohort. Explain the distinction between the participant-weighted primary result and exploratory model estimates.

Do not use a hosted personal-memory bundle. The older standalone demo has hand-written answers and A/B/Neutral ratings; it is not a demonstration of actual model performance or the new protocol.

## Current research scope

Three researchers pilot the process, followed by up to seven new participants, analyzed separately. Four conditions share an answer model: no memory, matched goals-only, goals+rationales, and no clustering. Goals-only and no-clustering are derived from one source memory. The Tinker default is DeepSeek; explicit settings and source snapshots must be recorded and frozen.

The primary question is whether retaining rationale information improves preference on goal-relevant questions. Preference is not evidence of improved motivation or behavior. The no-memory comparison does not establish superiority over another system with access to the same personal history.

## Decisions to discuss

- Does the rationale-removal ablation answer the intended hypothesis? What same-information baseline is needed for stronger architecture claims?
- Are the fixed and personalized questions valid and judgeable? Do any reveal the desired rationale or assume an emotional state?
- Is the 48-judgment schedule feasible based on measured pilot reading times and fatigue?
- What meaningful effect size and participant variability should design simulations use?
- Is the exploratory penalized Davidson analysis sufficient for a pilot? What should the final preregistered model and missingness strategy be?
- Which history cutoff, model settings, context budget and output-length constraints should be frozen?

## Implemented versus remaining

Implemented: API memory building, automatic evaluation handoff, question drafting/approval, private rejection logs, matched snapshots, parallel condition answers, frozen pair assignments, local rating persistence, versioned aggregate reports and exploratory statistical models.

Remaining: independent question/rubric validation, pilot-informed design/power checks, a final confirmatory analysis plan, a same-information ordinary-memory baseline, secure remote participant access, and automatic Drive sharing/notifications. No model training is part of this study.
