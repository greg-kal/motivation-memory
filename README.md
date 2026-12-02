# Goal-understanding memory study

Build a personal memory from a conversation export, approve evaluation questions, and compare blinded answers from four memory conditions. Model requests go to your configured provider. Participants can send their completed reviews to a configured Drive collector.

**The workflow:** create a Python environment → download and unpack your conversation export → run one command → memory builds → evaluation opens automatically → approve questions → answers generate → rate pairs → review saved aggregate reports.

You do not need Claude Code, two separate memory builds, manual snapshots, a hosted website, or a conditions JSON file for this workflow.

## 1. Set up once

Requires Python 3.9+ on macOS or Linux and a Tinker API key. The current local workspace locking uses Unix file locks; native Windows is not supported by this launcher.

```sh
git clone https://github.com/greg-kal/motivation-memory.git
cd motivation-memory
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r pipeline/requirements.txt
```

If you already cloned the repository and created `.venv`, enter the repository and run `source .venv/bin/activate` instead of creating it again.

Create or edit a file named `.env` in the repository root, preserving any existing settings:

```dotenv
MODEL_PROVIDER=tinker
TINKER_API_KEY=your_actual_key_here
```

`.env` is ignored by Git. Do not paste your real key into documentation or commit it. Environment variables in your terminal override `.env`; use `export MODEL_PROVIDER=tinker` if that terminal was previously configured for another provider.

The configured Tinker default is `deepseek-ai/DeepSeek-V4.1-Flash-1017:peft:262144`. `--effort none` means omit the effort override and use endpoint defaults; it does **not** mean disable reasoning. No effort flag is necessary for the default Tinker setup.

Use [Tinker Billing](https://tinker.thinkingmachines.ai/billing/) and the [Tinker Console](https://tinker.thinkingmachines.ai/) to inspect credits and usage. Building, question drafting, retrieval and answer generation all use API credits. Rating and local statistical reporting do not.

## 2. Export your conversations

Download your ChatGPT or Claude conversation export and unpack it. Use the actual conversation JSON, such as `conversations.json`, not a built-in memory summary, screenshot, or a ZIP file that has not been extracted.

Keep the export outside this repository, for example:

```text
~/Downloads/conversations.json
```

The parser supports ChatGPT and Claude exports. It records parsing exclusions and truncation in the built memory's `archive/parse_report.json`. For historical studies, agree on a cutoff before building; filtering a finished memory later does not undo information learned from later messages.

## 3. Build memory and automatically start evaluation

From the repository root, with the virtual environment active:

```sh
python -m pipeline.study \
  --export "$HOME/Downloads/conversations.json" \
  --memory "$HOME/memory-study/p01-deepseek" \
  --participant p01 \
  --study-dir evals/private/p01/deepseek-eval-01
```

Replace the export path with your own. This command:

1. Parses the export and builds the goals+rationales memory, with saved extraction and consolidation progress.
2. Checks the build result. A failed build does not proceed to evaluation.
3. Opens a local browser page and starts drafting personalized questions automatically.
4. Waits for question approval before generating evaluation answers.

**`--memory`** is the memory output folder. Keep it outside the repository. **`--participant`** is a stable coded person ID, not a name or login. **`--study-dir`** is the separate private evaluation folder. Use a different ID and folders for each person; use the same ones when resuming. `evals/private/` is ignored by Git.

Keep the terminal running while the browser app is in use. If the browser does not open, follow the localhost address printed in the terminal. The address works on that computer only; it is not a remotely shareable participant site.

### Already built your memory?

Omit `--export` to open evaluation without rebuilding:

```sh
python -m pipeline.study \
  --memory "$HOME/memory-study/my-memory-deepseek" \
  --participant p01 \
  --study-dir evals/private/p01/deepseek-eval-01
```

Use the exact study directory from your earlier run to resume it. The older equivalent `python -m pipeline.app --memory PATH --participant p01 --out STUDY_DIR` still works. `pipeline.ingest` is the build-only utility; it does not launch evaluation. Use `pipeline.study` for the automatic handoff.

## 4. Review the questions

The intended set has **36 questions**:

- 12 fixed goal-understanding questions shared across participants (S).
- 12 personalized questions drafted from the participant's original history (H).
- 12 fixed control questions shared across participants (C).

“Reading history batch 12 of 20” counts history slices, not final questions. The model proposes candidates from those slices; the app selects up to 12 distinct supported questions and keeps spare candidates for replacements.

On the approval page, **Approve** accepts a question, **Edit** changes its wording and resets approval, and **Replace** swaps in an unused supported draft. Personalized questions have no Skip button. Previously excluded questions retain Include so they can be restored. The standard questions are available in an expandable section, with inclusion controls for researcher review.

Invalid candidates are skipped and logged privately in `draft-rejections.jsonl`; valid candidates from the same response survive. Malformed replies get two correction attempts before that batch is logged and skipped. If fewer than 12 supported personalized questions remain, the page explicitly offers a reduced exploratory set. It does not invent missing questions or claim that the smaller set has the full comparison design.

Participant approval checks relevance. It does not replace researcher review of evidence, temporal accuracy, emotional premises or question validity. Edited questions need their proposed evidence/rubrics rechecked. This workflow produces development cases, not automatically validated held-out research data.

## 5. Approve, then compare answers

Click **Approve all … & continue**, or approve individually and continue. This freezes the question set and randomized comparison assignment. It automatically derives the snapshots and starts paid answer generation.

The four implemented conditions are:

- **No memory:** the question without personal-history context.
- **Goals only:** the same source memory with rationale records removed.
- **Goals + rationales:** the full goal-understanding memory.
- **No clustering:** the full records selected without the cluster-selection stage.

All four use the same answer model and settings. The architectures run in parallel within each question; questions run sequentially to bound concurrency. The shared prompt asks for complete answers of around 100–150 words with a 200-word cap. Longer answers remain eligible for review.

A complete set generates **144 answers** and assigns **48 pairwise judgments in two sessions of 24**, rather than asking users to rank four answers at once. Each of the six architecture pairs gets six base comparisons; goals-only versus goals+rationales gets 12 extra comparisons on S/H questions. A/B positions are balanced within category/pair. The private assignment is created before outputs and stays fixed on resume. Failed question runs reduce the actual number of comparisons without replacements.

Choose **Prefer A**, **Prefer B**, **Equally preferable**, or **Cannot judge / skip**. This last option applies to an answer pair, not question approval. A tie is an observed preference; a skip is missing data. Each choice saves immediately on this computer. Downloading ratings makes an extra copy; it does not send anything to researchers.

Avoid labeled Chat exploration of evaluation questions until you finish rating, to preserve blinding. Older study folders keep their original comparison design and Neutral response format; restarting does not migrate collected ratings.

### Submit both reviews to the researcher

In the guided study app, finish the pairwise comparisons and save feedback in the **Memory** tab. Return to **Evaluation** and click **Submit ratings to researchers**. Confirmation means the collector acknowledged the combined JSON file. A retry with identical data uses the same receipt. Edited responses create a new revision. When collection is offline, **Download study results** saves a copy for manual delivery. The standalone HTML visualizer stores its feedback in the browser and has no submission connection.

For Drive collection, create a restricted researcher-owned folder. In Google Apps Script, paste [collect_ratings.gs](evals/collect_ratings.gs) into a new project. Set the script properties `FOLDER_ID` and `STUDY_SUBMIT_TOKEN` (a random secret). Deploy as a web app executing as the researcher, accessible to anyone so the participant client can POST with the study token. The folder itself stays restricted. Put the deployment's HTTPS `/exec` URL in `STUDY_SUBMIT_URL` and the matching `STUDY_SUBMIT_TOKEN` in each guided app's private `.env`. Verify receipt using synthetic data before collecting responses.

Drive stores one file per submitted revision. For the cohort report, pass one selected file per participant to `evals.aggregate` using repeated `--study` arguments.

## 6. Aggregate the results

Use a separate terminal with the virtual environment active:

```sh
python -m evals.aggregate \
  --study evals/private/p01/deepseek-eval-01 \
  --cohort pilot \
  --out evals/private/reports/pilot \
  --watch
```

This watcher can run while questions are drafting. It reads saved ratings every ten seconds and writes versioned local reports without model calls. Open `evals/private/reports/pilot/index.html` after ratings begin. Completed full-design studies contribute to preference estimates; incomplete studies contribute progress counts. With one participant, no population uncertainty interval or model ranking is reported.

Repeat `--study` to include more people in the **same** cohort. Keep researcher pilots separate from new participants, using `--cohort new-participants` and a separate output folder. Reports include aggregate JSON/CSV, SVG preference graphs, completion/failure counts and an exploratory tie-aware model when estimable. They omit participant IDs and personal text. Small aggregates are still not guaranteed anonymous.

**Aggregate reports are generated locally.** The researcher must configure report membership and review releases. See [analysis methods and watcher management](evals/ANALYSIS.md).

## 7. Review the memory itself

Participants can also check the goals+rationales memory directly. This tool browses the clusters the build created and records whether the memories and groupings are right. It makes no model calls and never modifies the memory folder:

```sh
python -m evals.memory_viz \
  --memory "$HOME/memory-study/p01-deepseek" \
  --participant p01 \
  --out evals/private/p01/memory-feedback
```

The page shows each active cluster with its goals, the reasons nested under each goal, and the cluster's preferences, constraints, experiences and facts. Clicking a memory opens its evidence quotes, dates, scope, revision links and other clusters. Participants rate each memory as **Accurate**, **Partly right**, **Wrong**, **Outdated** or **Not sure**, and can add a note. For each cluster they say whether its memories belong together and whether the name fits, and they can flag individual memories with "Doesn't belong here". An overall page asks for a 1–5 rating and for anything that's missing.

The same browser is also built into the study app as a **Memory** tab next to Evaluation and Chat, so participants can rate answers and review their memory in one place. Feedback from that tab saves to `<study-dir>/memory-feedback.json`. The standalone command below is still available.

Feedback autosaves to `<out>/memory-feedback.json`. It defaults to `<memory>/feedback/` when `--out` is omitted. The file is tied to a fingerprint of `memories.json` and `index.json`, so feedback on one build cannot be mixed into another. Use `--static FILE` to write a single self-contained HTML page instead of running a server. That page keeps feedback in its browser and offers **Download feedback**. Both the page and the feedback contain personal memory text and must stay private.

For presentations, `examples/demo/memory/` is a fictional memory (34 invented memories across six clusters, with no participant data) that loads with no warnings: `python -m evals.memory_viz --memory examples/demo/memory`. To change it, edit and rerun `examples/demo/build_demo_memory.py`.

To show the answer-rating screen, run `python examples/demo/serve_pair_demo.py`. It opens the real study page with five comparisons that use questions from the study bank and fictional answers, plus the fictional memory in the Memory tab. It makes no model calls and saves nothing.

## Stop, resume, and troubleshoot

- **Stop:** Ctrl+C in the app terminal. Saved progress remains. A separate report watcher has its own process.
- **Resume a failed build:** rerun the exact original `pipeline.study` command, including `--export`. Completed extraction/consolidation work is reused. Do not delete the output folder.
- **Resume evaluation:** run the same command without `--export`, preserving the memory path, participant ID, study directory and explicit settings. Interrupted drafting or generation offers a Resume button; completed answers are reused. Calls interrupted before being saved can be repeated and billed again.
- **Connection reset or provider failure:** the run may stop. Resume using the same settings. `--workers 2` can reduce parallel extraction requests without changing the memory contents/settings fingerprint.
- **Rejected evidence quote:** invalid drafts are logged and skipped automatically. Never weaken evidence validation to fill the question count.
- **Code changed while the app was open:** restart the app to load Python changes; refreshing alone loads only UI-file changes. Then use Resume if needed.
- **Inputs/settings changed:** use a new study directory. Do not mix old/new prompts, models or snapshots as one run.
- **Already open elsewhere:** close the other app process for that workspace before reopening it.
- **Inspect failures:** use the private study's `last-error.txt`. Rejection details may include personal text and must remain private.

## Research interpretation and developer references

The primary research question is whether retaining evidence-grounded reasons for goals makes personalized answers more preferable. This does not measure changes in motivation, persistence or real-world behavior. Seven new participants remain seven independent people, regardless of the number of ratings. The implemented penalized Davidson model is exploratory, not the proposed hierarchical Bayesian analysis or a power guarantee.

- [Participant workflow](evals/participant_workflow.md): compact checklist and data boundaries.
- [Guided app](evals/GUIDED.md): options, persistence, failures and file formats.
- [Pairwise design](evals/pairwise_design.proposed.md): allocation rationale and proposed versus implemented analysis.
- [Current study protocol](evals/draft_protocol.md): scientific scope and validation requirements.
- [Aggregate analysis](evals/ANALYSIS.md): exact methods, outputs and limitations.
- [Pipeline implementation](pipeline/README.md) and [DeepSeek settings](pipeline/DEEPSEEK.md).
- [Question bank](evals/question_bank.draft.md), [goals-only design](docs/goals-only-condition.md), [retrieval design](docs/memory-retrieval-design.md).

Run software checks with `python -m unittest discover -s tests`. Tests use synthetic data and fake model responses; they do not spend API credits or establish study validity.

Never commit real exports, memories, keys, personalized questions, evidence, ratings or reports. Model calls send selected history/context to the configured provider; participants must agree to that processing. The local browser server exposes only its intended routes and binds to loopback. It is not an authenticated multi-user service.
