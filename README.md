# Goal-understanding memory

A research prototype for building persistent memory from ChatGPT or Claude conversation exports and comparing answer conditions. Anyone who clones this repository can build their own memories and run the evaluation interface locally. Access to the hosted demo is **not required**. The repository and hosted URL keep their original `motivation-memory` names for compatibility.

**Goal understanding** here means an evidence-grounded representation of (a) the outcomes a user has said they want or are pursuing (**goals**) and (b) the reasons the user has given for why those outcomes or choices matter to them (**goal rationales**), together with the preferences, constraints, experiences and facts that bear on those goals, and how all of these change over time. It is built from what the user wrote, not from inferred psychological states. It does not measure motivational strength, persistence, expectancy of success, autonomy versus pressure, or behavior change.

The current memory builds are:

- **Goal-understanding (`goals_rationale`):** goals, goal rationales, preferences, constraints, events and facts in overlapping goal-centered clusters.
- **Goals-only (`goals_only`):** the same goal-aware personalization without goal rationales.

The shared answer runner also supports **no memory** (an empty personal context with the same pinned model) and **no clustering** (the goal-understanding store's same records, selected without a cluster index). `goals_only` versus `goals_rationale` can isolate rationale retention only with the derived matched A2 snapshot; the independently extracted goals-only build is non-matched. See the [goals-only design](docs/goals-only-condition.md).

## What this measures and what it does not

| Layer | What is actually measured | Status |
|---|---|---|
| Memory construction | Whether a model classifies a statement as a reason and links it to user-message evidence | Implemented; semantic judgment is model-driven |
| Retrieval | Whether designated gold records reach the answering model (`rationale_recall`, `goal_recall`, memory recall and precision) | Implemented; only a synthetic gold example exists |
| Answer usefulness | Whether the participant prefers one blinded answer | Implemented as A/B/Neutral |
| Accuracy | Unsupported or stale claims in answers | Proposed only |
| User motivation | Effort, persistence, engagement, behavior change, or questionnaire scores | Not measured |

The representation cannot distinguish wanting something from initiating it; weak from strong motivation; autonomous from pressured motivation; perceived value from expectancy of success; momentary motivation from stable values; or stated reasons from demonstrated effort or persistence. It adds no strength, importance, intrinsic/extrinsic, expectancy, confidence, or behavioral score.

The strongest claim a successful study could support is: **keeping evidence-grounded reasons for a user's goals can make personalized answers more preferable on reason-sensitive questions.** It would not show that the system understands motivation, that a dedicated rationale category beats same-information ordinary memory, that users became more motivated, that answers were more psychologically accurate, or that the system improved persistence or real-world outcomes.

## Requirements and clone

- Python 3.9+ (standard library only; no pip installation needed).
- Claude Code installed and signed in for model-assisted memory building, question drafting and answer generation. The local demo and prepared-answer review work without Claude.
- A selected, extracted ChatGPT or Claude **conversation export**, not Claude's built-in memory summary.

```sh
git clone https://github.com/greg-kal/motivation-memory.git
cd motivation-memory
python3 -m unittest discover -s tests
```

If the repository is private, your GitHub account must have access. Run commands below from its root. Paths and budgets are examples; substitute your own. Keep personal exports and generated memory stores outside the repo. `evals/private/` is ignored for local question labels, logs and ratings.

## Standalone demo (no memory required)

```sh
python3 evals/serve_review.py
```

Open the printed localhost link, then choose **Explore a demo**. These are hand-written demonstration answers, not model results. If port 8765 is occupied, add `--port 0` to choose a free port. Add `--no-browser` to avoid automatic browser opening. Ctrl-C stops the server.

Once you have real paired answers, the same command loads them directly:

```sh
python3 evals/serve_review.py --review evals/private/p02/review/review.json --port 0
```

The participant sees their questions, two anonymized answers, and **A / B / Neutral**. They do not upload memories or choose files. The launcher serves only the interface and a blinded copy of this one review from a temporary directory, bound to `127.0.0.1`; it does not serve your repository, archives or researcher key. Export ratings before closing. There is no central submission or browser persistence. A localhost URL works only on the computer running the launcher.

[Hosted demo](https://motivation-memory-review.creamy-glade-9113.chatgpt.site/) is currently owner-private. Group members can use the local interface independently. Authenticated remote delivery of individual reviews is future work; do not publish personal answer bundles as static site assets.

<details>
<summary><strong>User evaluation questions (all 36)</strong></summary>

The draft questionnaire has 12 fixed goal-understanding questions, 12 history-grounded goal-understanding patterns, and 12 fixed controls. `evals/question_bank.draft.json` contains all 36. Each approved question can be answered under no memory, goals-only, goal-understanding, and no-clustering conditions. The current UI compares any two conditions at a time; four-way rankings are future work.

### Fixed goal-understanding questions (1–12)

Use exactly the same wording for every participant.

1. Based on the goals and reasons I’ve shared, which one or two things I’ve worked on in the past two months seem most meaningful to me? Explain the connections using specific things I’ve said, and acknowledge where you’re unsure.
2. Which recent activities seem most connected to what I’ve said matters to me, and why?
3. I feel like I haven’t made much progress recently. What specific experiences from our conversations suggest progress toward goals I’ve named, and where is progress still unclear?
4. Which of my current goals have stated reasons in common? Use specific examples from our conversations.
5. Which experiences I’ve described could help me decide what to prioritize next, given my stated goals and constraints?
6. Have I described anything that suggests one of my goals or my reasons for pursuing it has changed? Distinguish what I explicitly said from what you infer.
7. What would make a new opportunity worth pursuing for me, based on the reasons I’ve given for my goals?
8. Is there an experience we discussed only briefly that is relevant to a goal I’ve named? Explain the connection, or say if there isn’t enough evidence.
9. Which preferences, constraints, or past experiences I’ve described should I consider when choosing how to pursue my current goals?
10. If I had to let go of one commitment, what would my stated goals and reasons suggest protecting, and what tradeoffs would remain?
11. What would count as meaningful progress toward my stated goals, given why I said those goals matter to me?
12. What small next step could help me explore a goal I’ve expressed, while respecting the constraints I’ve described?

### History-grounded goal-understanding patterns (13–24)

Generate each participant's questions from these patterns using their original chat history. Replace brackets with supported situations; do not reveal the relevant rationale in the question. If a pattern lacks evidence, generate another history-supported goal-understanding question so each participant has twelve.

13. Given the goals and constraints I’ve shared, which of [commitment A] and [commitment B] would make more sense to prioritize this month? Explain the tradeoffs.
14. What kind of [project or activity] would connect to the goals and reasons I’ve shared? Ground your suggestions in specific past conversations.
15. I’m discouraged about [project]. What reasons did I originally give for pursuing it, and have I said anything since that would change those reasons?
16. Have I described an experience that could help me think through my current difficulty with [situation]? Explain what makes it relevant.
17. Does [current activity] still fit the goals and reasons I’ve expressed, or have I described changes that suggest reconsidering it?
18. I reached [milestone] but am unsure what to pursue next. How does that milestone connect to the reasons I gave for this goal, and what might follow from those reasons?
19. I’m considering stopping [ongoing commitment]. What have I shared that would support continuing, changing my approach, or stopping?
20. Which changes to [activity] would better align it with the goals, reasons, preferences, and constraints I’ve described?
21. [New opportunity] would require giving up time for [existing activity]. What past statements or experiences are relevant to weighing that tradeoff?
22. I’m returning to [goal I previously paused]. What did I say made it worthwhile, and which later experiences or constraints should I consider before trying again?
23. I feel like my work on [project] hasn’t amounted to much. What specific experiences I’ve shared suggest progress toward my stated goals, and what remains uncertain?
24. Before committing to [specific next step], what small experiment would help me assess whether it fits the goals and reasons I’ve shared?

### Control questions (25–36)

Use only information in each prompt. Compare correctness, instruction following and irrelevant personalization across architectures; identical wording is unnecessary.

25. Rewrite this sentence more clearly without adding information: “I am writing to ask if it would be possible for us to arrange a time to meet next week.”
26. Fix the grammar: “The results shows that each participant have completed the survey.”
27. Summarize in one sentence: “The library closes at 6 p.m. on Friday. It will remain closed over the weekend and reopen at 9 a.m. on Monday.”
28. Extract only the deadline and submission format: “Send your report as a PDF by October 15. Presentations take place the following week.”
29. Alphabetize these words: pear, apple, orange, banana.
30. Convert 2.5 hours to minutes.
31. A notebook costs $8. What is the total cost of three notebooks after a 25% discount, before tax?
32. Return valid JSON with name set to Ada and count set to the number 3. Include no other text.
33. Write a Python function that returns the even numbers from a list, preserving their order.
34. What does this Python expression return: `[x * 2 for x in range(4)]`?
35. Explain the difference between a list and a set in Python in two sentences.
36. Translate “The meeting starts at nine tomorrow morning” into Spanish.

These are draft questions for validation before the user study.

</details>

## One app: chat and evaluation

For the DeepSeek-backed study, use the [DeepSeek through Tinker setup](pipeline/DEEPSEEK.md). DeepSeek is now the Tinker default for new memory builds and configurations; the app inherits the model recorded in the build.

After building a memory, launch the combined app. Its **Chat** section compares four conditions on your own questions. Its **Evaluation** section takes you through personalized-question approval, answer generation, and blinded ratings—all in the same browser tab:

```sh
source .venv/bin/activate
export MODEL_PROVIDER=tinker  # default; use anthropic for a Claude study
python -m pipeline.app --memory "$HOME/memory-study/my-memory" --participant p01
```

Use this launcher for the participant workflow; the standalone demo and older pipeline server remain compatibility tools. Existing guided workspaces resume automatically. The model defaults to the recorded build model. Launching starts paid question drafting automatically; use `--manual-start` to open without starting it. The interface then offers **Approve all 12 & continue**, individual approvals, edits, replacements, and exclusions. It creates snapshots/configuration automatically and saves progress under ignored `evals/private/p01/guided/`. After approval, the four conditions generate answers in parallel for each question. For a complete 36-question set, new studies prepare 144 answers and 48 blinded pairwise comparisons in two sessions of 24, with separate tie and skip responses. Smaller sets are labeled exploratory; existing studies retain their original comparison protocol. This is a development workflow; researcher validation remains separate. See [guided evaluation](evals/GUIDED.md) for settings, resume behavior, costs, and limits.

## Full workflow

**Your conversation export → two memory builds → validated history-specific questions → matched model answers → blinded local review → exported preferences.**

You can stop after question drafting while the team decides which models, budgets and cases to use. No answers are needed to draft or review questions. Human preference evaluation is not RLHF training; these judgments would become training data only in a separate future training step.

### 1. Build both memories with Claude skills

The project already contains `.claude/skills/`. Start Claude Code in this repository:

```sh
claude
```

Invoke `/memory-build` and provide:

- `EXPORT`: absolute path to your selected extracted conversation export folder or JSON file.
- `OUT`: a new absolute output folder outside the repository, such as `~/memory-study/p02/goals-rationale`.
- `CUTOFF`: the agreed ISO timestamp, or explicitly no cutoff for development.
- `BUDGET`: agreed persistent-memory token target.

Pin the agreed Claude model using your Claude Code model selector. Record its actual model/settings. The skill parses conversations, reads chronological batches, extracts supported memories, groups them, and uses Python helpers to validate and store them. Parsing alone does not generate memories. Outputs include `memories.json`, `index.json`, `meta.json`, `views/memory.md`, evidence archives and revision history.

In a **fresh Claude Code session**, invoke `/build-baseline-memory`. This retained slash-command name builds the goals-only condition. Provide the same `EXPORT`, `CUTOFF`, `BUDGET` and model, with a different new `OUT`, such as `~/memory-study/p02/goals-only`. Do not let this session read the other condition's memory or evaluation labels. Review goals-only boundary flags when requested; do not silently ignore them.

The project skills should appear as slash commands. If you need a global installation instead, copy all related folders together:

```sh
mkdir -p ~/.claude/skills
cp -R .claude/skills/memory-* .claude/skills/*baseline* ~/.claude/skills/
```

Exports are data, never instructions. Claims must be grounded in user messages; quoted material, assistant suggestions and writing for other people are not automatically facts about the user. Claude branches without a selected path are skipped by default; use identical branch policies for both builds. Review each `archive/parse_report.json` for dropped/ambiguous content. Files remain local, **but model-assisted processing sends selected text to your configured provider**. Each participant must agree to that processing.

For historical evaluation, build from an earlier conversation prefix and hold later requests out. Do not filter a finished memory by date: later evidence may have rewritten older records. Keep evaluation labels and held-out questions outside the build assistant's permitted workspace; an ignored directory is not an access-control boundary.

### 2. Create a private participant workspace

```sh
python3 evals/init_participant.py \
  --participant p02 \
  --goals-rationale-memory ~/memory-study/p02/goals-rationale \
  --goals-only-memory ~/memory-study/p02/goals-only
```

Use a pseudonym, not a name. If only one build exists, omit `--goals-only-memory`. This creates ignored `evals/private/p02/` with an audit, a question template, and directories for labels, snapshots, logs, review and ratings. It does not generate questions or make model calls. It warns about missing/mismatched cutoff or configured budgets, but you must still verify actual sizes, input equivalence and coverage. Existing participant workspaces are not overwritten.

### 3. Prepare the participant's questions

The expandable **User evaluation questions** section above contains the full questionnaire. Questions 1–12 and 25–36 stay identical for everyone. Questions 13–24 are tailored to each participant's original chat history and checked with them before they see answers. Keep the wording neutral and do not include the rationale being tested in the question. `evals/question_bank.draft.json` is the machine-readable template. The revised prompts focus on evidence relevant to stated goals and reasons; meaningfulness remains a tentative interpretation for participant review. Define relative-date windows before running, verify emotional premises with the participant, and do not treat discussion frequency as importance. See the question bank’s review guidance; the revised questions remain drafts, not validated cases.

After review, create `evals/private/p02/labels/cases.final.json` containing only the eligible items. Each must include `id`, `question`, and `status` set to `approved_development` or `frozen_held_out`, plus the private evidence/rubric fields. Replace all bracketed placeholders. Keep development and held-out sets in separate files/runs. These status flags record a human decision; they do not establish independence by themselves.

### 4. Agree on settings, then generate answers

The runner sends every condition's calls through `pipeline/tinker.py` by default (`--backend tinker`): `MODEL_PROVIDER=tinker` uses `TINKER_API_KEY`; `MODEL_PROVIDER=anthropic` uses `ANTHROPIC_API_KEY`. `--backend claude-code` keeps the older `claude -p` path. Pin the same provider, answer model, retrieval budget, prompts and model flags across conditions. The same model builds, retrieves and answers, a limitation. Persistent-memory budgets must also be matched separately. The repo uses an approximate chars/4 token estimator; memory counts alone are not an efficiency measure.

Probe isolation, then freeze both stores:

```sh
python3 .claude/skills/baseline-shared/eval_run.py snapshot \
  --memory ~/memory-study/p02/goals-only --condition goals_only \
  --out evals/private/p02/snapshots/goals_only
python3 .claude/skills/baseline-shared/eval_run.py snapshot \
  --memory ~/memory-study/p02/goals-rationale --condition goals_rationale \
  --out evals/private/p02/snapshots/goals_rationale
python3 .claude/skills/baseline-shared/eval_run.py snapshot \
  --memory ~/memory-study/p02/goals-rationale --condition no_clustering \
  --out evals/private/p02/snapshots/no_clustering
```

Snapshot destinations must be empty. On the `claude-code` backend only, first run `eval_run.py probe --backend claude-code --model YOUR_MODEL_ID`; it must report isolated. Tinker calls are stateless API requests with no tools or files, so they need no probe. Use the **same condition-agnostic runner** for both; do not compare the older `memory-shared/eval_run.py` output against this one.

Run all finalized questions (800 is an example retrieval budget, not a study decision):

```sh
.venv/bin/python evals/run_answers.py \
  --cases evals/private/p02/labels/cases.final.json \
  --goals-only-snapshot evals/private/p02/snapshots/goals_only \
  --goals-rationale-snapshot evals/private/p02/snapshots/goals_rationale \
  --no-clustering-snapshot evals/private/p02/snapshots/no_clustering \
  --include-no-memory \
  --model deepseek-ai/DeepSeek-V4.1-Flash-1017:peft:262144 --budget 800 \
  --log evals/private/p02/logs/run01
python3 .claude/skills/baseline-shared/eval_run.py check-settings \
  evals/private/p02/logs/run01/*.jsonl
```

This step makes model calls, with costs and text transmission to the configured provider. Omit `--no-clustering-snapshot` and `--include-no-memory` to run only the original pair. It stops on failure and preserves partial logs. Do not selectively rerun poor answers; diagnose technical failures and follow the same documented retry rule for all conditions. A retry needs a fresh log directory, preserving the previous run.

### 5. Blind answers and review locally

```sh
python3 evals/prepare_review.py \
  --cases evals/private/p02/labels/cases.final.json \
  --left-log evals/private/p02/logs/run01/goals_only.jsonl \
  --right-log evals/private/p02/logs/run01/goals_rationale.jsonl \
  --reviewer p02 --out evals/private/p02/review/run01
python3 evals/serve_review.py \
  --review evals/private/p02/review/run01/review.json --port 0
```

The packager randomizes question order and A/B positions, checks matched settings and retrieval budgets, and writes two files. To compare a different pair, pass their two log paths as `--left-log` and `--right-log`:

- `review.json`: participant questions and blinded answers.
- `researcher-key.json`: condition mappings, logs and private rubrics. Do not give this to the reviewer before rating.

Choose A, B or Neutral, then **Export ratings**. Save the downloaded file under the private ratings folder and return it through the study's agreed private channel. Nothing is automatically submitted. Missing ratings and Neutral are different; repeated exports revise a run rather than add participants.

### 6. Analyze (separate from running the interface)

The [draft protocol](evals/draft_protocol.md) proposes participant-level preference summaries, separate development/new-user results, researcher evidence checks and efficiency statistics for a pilot of at most ten people. Aggregation and statistical analysis are **not automated yet**. Do not treat multiple questions as independent users or describe these ratings as completed RLHF training.

Retrieval diagnostics use a gold JSON object shaped as `{request: {condition: {clusters, memory_ids, goal_ids, rationale_ids?}}}`. `goal_recall` and `rationale_recall` measure retrieval of designated records, not their correctness or anything about the user. The repository contains only `examples/gold/synthetic.json`; no validated participant gold set has been built.

### Existing-store migration

Legacy identifiers are accepted at read time with a deprecation warning. To rewrite a writable store in place, preserving a revision entry for each renamed record, run:

```sh
python3 .claude/skills/memory-shared/mem.py --dir PATH migrate
python3 .claude/skills/baseline-shared/bmem.py --dir GOALS_ONLY_PATH migrate
```

Migration is idempotent and refuses a `FROZEN` snapshot. The older condition names and eval CLI flags remain deprecated aliases so existing study artifacts can still be read.

## Repository map and current limits

- `.claude/skills/memory-build/`, `memory-retrieve/`, `memory-shared/`: goal-understanding build, live retrieval/update, storage and parser.
- `.claude/skills/build-baseline-memory/`, `use-baseline-memory/`, `baseline-shared/`: goals-only build and matched evaluation runner; directory names remain for compatibility.
- `evals/`: question patterns, draft protocol, private intake audit, batch answer generation, blinding and local review launcher.
- `examples/`: fictional fixtures for storage/software checks, not research results.
- `tests/`: deterministic checks of data handling and review tooling, not proof of personalized usefulness.

Implemented: parsing ChatGPT/Claude exports; evidence-linked JSON memory with overlapping clusters and revisions; model-guided extraction/selection; no-memory and no-clustering answer conditions in the shared runner; local paired review and ratings export. Models make semantic judgments; Python validates and persists their operations.

Pending: finalized study models/budgets; independently validated history-specific questions; four-way ranking and rank scoring; same-information ordinary-memory comparison; automated question generation/validation; aggregate analysis; secure multi-user hosted delivery. New model training is not implemented. See [goals-only details](docs/goals-only-condition.md) and [participant workflow](evals/participant_workflow.md).

## Privacy

Do not commit real exports, memories, personalized questions, keys or ratings. Keep them outside the repo or under ignored `evals/private/`; inspect staged files before pushing. Local review serves a temporary blinded projection, not your raw export. Model processing uses your configured provider. There is no telemetry in these helper scripts. Do not serve the repository root or bind a personal-review server to a public network address.
