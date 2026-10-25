# Paired answer review — local prototype

This adds a human review interface, not a validated benchmark. No participant histories or real model results are bundled. The demo is hand-written to show the interaction, and must not be included in study results.

## What we are testing

Does retaining and using a person's reasons improve reflection and decision support? A good target question leaves the reason implicit, admits multiple reasonable generic answers, and has historical evidence showing why a particular tradeoff matters. More personal detail or repeating a goal is not itself success.

Participants do not need to author questions. Researchers draft them from allowed history, independently of generated answers. Participants validate life accuracy and usefulness, not a hidden psychological truth. Include ordinary and ambiguous questions where personal interpretation should not help. Do not select questions because our system already wins.

For each real case use `examples/cases.template.json`. Keep rubrics and source references separate from participant-facing bundles. Freeze development choices before held-out testing. Use actual later requests when possible, with all memory built before the checkpoint. Evaluate updates at two checkpoints, rebuilding from newly available evidence; frozen answering does not test live updating by itself.

## Start the interface

From the repository root:

```sh
python3 -m http.server 8765 --bind 127.0.0.1 --directory evals/review
```

Open http://127.0.0.1:8765. Use **Explore a demo**, or import a blinded `review.json` prepared below. Files are read in the browser; the static page has no uploads, model calls, analytics, or browser persistence. Ratings are lost on reload unless exported. Exporting downloads a JSON file; it does not submit responses. Each participant must receive only their own bundle.

## Prepare real answers

Use `.claude/skills/baseline-shared/eval_run.py` for both conditions. Pin identical model settings, retrieval budgets, and response instructions; validate isolation with its probe. Keep memory building sessions away from held-out questions and rubrics. Store raw exports, snapshots, logs, bundles, keys and ratings under ignored `evals/private/` or outside the repo. Model-based building and answering send text to the configured provider; the review page does not.

After asking each case question once per condition, package the resulting JSONL logs:

```sh
python3 evals/prepare_review.py \
  --cases evals/private/p01/cases.json \
  --left-log evals/private/p01/logs/baseline.jsonl \
  --right-log evals/private/p01/logs/motivation.jsonl \
  --reviewer p01 --out evals/private/p01/review
```

The packager rejects duplicate prompts, settings/budget mismatches, missing answers, and retrieval parsing errors. It randomizes question order and independently assigns A/B for each case. `review.json` contains only the question and two answers plus pseudonymous IDs. Keep `researcher-key.json` separate: it contains condition mappings, original logs, and private rubrics. Blinding hides labels, not linguistic clues or a technically skilled participant's ability to inspect a file.

The page asks one question: “Which answer do you prefer?” Choices are A, B, or Neutral (no clear preference). There are no additional ratings or textboxes. Rating exports use version 2 and record this question and the allowed choices; input review bundles remain version 1. Exports include run IDs so researchers can join them to the private answer key. Partial exports are explicitly counted. Repeated exports from one run are revisions, not independent participants.

## Interpretation and next steps

Report A/B preferences and Neutral separately, with participant-level summaries. Neutral combines reasons for having no clear preference; do not interpret it as proof that both answers were useful. Do not pool older version 1 rating categories with version 2 without an explicit analysis rule. Three researchers form a development pilot; multiple questions do not create independent users. Use rubric-based evidence review separately from participant preference, and examine stored/retrieved/used information in the logs. The page does not automate rubric grading or claim that preference establishes correctness.

The existing baseline explicitly removes motivations, so a win establishes the value of retained reasons relative to their removal. Before claiming a benefit from motivation-aware organization, add a strong ordinary summary that may retain the same reasons. The packager can be reused for different pairs once runner conditions support them. Match persistent-memory budgets as well as retrieval budgets and audit index sizes separately; the packager verifies retrieval budgets only. Token budgets currently use the repo's approximate estimator.

Still needed: real cases, evidence review, model-generated answers, a same-information summary baseline, automated rating/key aggregation, and participant validation. This prototype deliberately makes no model calls or changes to memory skills.

## Office-hours question preview

The default **Questions** tab shows the six standard prompts and twelve generic patterns with purpose tags. No answers are required. Use **Open my question draft** to display a private case array locally; evidence rubrics are not rendered. **Compare answers** preserves the earlier demo and answer-bundle importer. The generic bank embedded in the interface is derived from `question_bank.draft.json`; update both together. The hosted source is prepared separately under the task's review-site checkout; only the static interface is copied there. See the root README for personalized question drafting and `office_hours.md` for the demo guide.

## Participant-only site (current)

The hosted page is now only the rating experience, titled “Motivation aware memory”. The question bank and planning materials live in this repository, not on the site. The older Questions tab and imports described above have been removed. No memories are processed by this static page.

A researcher prepares paired answers first. For approved local testing, put a blinded bundle at `evals/review/reviews/<opaque-id>.json` and open `?review=<opaque-id>`. Do not commit or publish real bundles: static assets are not participant-specific authorization, and an obscure URL is not access control. Production distribution to multiple participants requires per-participant authenticated storage/delivery, which is not implemented. Until then, run locally per participant or use a controlled researcher session. No actual review data is bundled today. `?demo=1` exposes the hand-written demo for office-hours demonstrations only.
