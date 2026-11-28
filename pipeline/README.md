# Pipeline implementation

For setup and the participant workflow, use the [main README](../README.md). The supported entry point is **`python -m pipeline.study`**. It calls the resumable memory builder and, only after a successful build, opens the guided evaluation app. Omitting `--export` opens an existing memory's evaluation.

## Entry points

- `study.py`: participant orchestration. Accepts `--export`, `--memory`, `--participant`, `--study-dir`, `--model`, `--effort`, `--workers`, `--cutoff`, `--retrieval-budget`, `--port`, `--no-browser`.
- `ingest.py`: build-only researcher utility. Accepts additional parsing/build controls such as `--batch-size`, `--max-chars`, `--max-tokens`, `--budget` and `--max-repairs`. It never opens evaluation itself.
- `app.py`: open an existing memory in the guided app; alias of `evals.guided.main`. Use `--manual-start` if opening the app should not start drafting.
- `server.py`: older configurable chat server; retained for diagnostics, not the participant workflow.

## Build and resume

`ingest.py` parses source conversations into chronological batches, extracts candidate records with verbatim user evidence, and consolidates them into persistent memory. Extraction batches run concurrently; consolidation runs chronologically. The same configured model performs both stages. JSON validation checks structure and references, not the truth of model interpretations.

The build records settings and prompt fingerprints in `ingest/run.json`, completed extraction files under `ingest/extract/`, provider usage in `ingest/calls.jsonl`, and source parsing information in `archive/parse_report.json`. Rerunning an identical build resumes saved work. Changing settings/prompts requires a new output folder. An interrupted unsaved request can be billed again on resume. Network/streaming failures can still stop ingestion; they are not automatically repaired by the question-drafting skip logic.

Default parsing limits are 10 conversations per batch and 6,000 characters per message. The persistent-memory budget is reported, not automatically compressed. Review truncation, branch selection and cutoff before interpreting results. Claude histories with ambiguous branches are skipped by default unless a branch policy is explicitly selected.

## Answer conditions

`conditions.py` defines a shared base answer prompt. `runner.py` executes condition-specific retrieval and then a tool-free answer call. The question and answer settings are common across conditions.

- `no_memory`: one answer call; no personal history.
- `goals_rationale`: select clusters, select records, answer.
- `goals_only`: select clusters, select records, answer from the matched rationale-stripped snapshot.
- `no_clustering`: select records from the full projected record set, answer; no cluster-selection call.

The three memory conditions use the same memory-layer wording. Cluster names are not injected into the answer prompt. `no_clustering` exposes a larger candidate set to selection and uses one fewer model call than the clustered conditions; it is not a cost-identical intervention.

`router.py` runs enabled conditions concurrently, logs complete question results under a write lock, and hides condition labels in its blind projection. The guided app bounds concurrency to four conditions per question and processes questions sequentially. Retrieval budgets use an approximate character-based token estimator, not the model tokenizer. The settings fingerprint covers prompts, retrieval templates, settings and condition identities.

The guided evaluator derives snapshots and config automatically. It retries a question once only for degraded retrieval; after that, a question with any incomplete, errored, refused, truncated or degraded answer is excluded from all assigned comparisons. A poor but valid answer is not selectively retried. Failures remain in the logs and aggregate diagnostics.

## Response length control

The shared answer prompt asks every condition to cover the full question, aim for 100–150 words, and use at most 200. Answers over 200 words remain eligible for blinded comparisons if they meet the other review criteria. The evaluator saves the complete answer text it receives. Use a fresh study output directory for the revised prompt because it changes the settings fingerprint.

## Providers and settings

All provider calls go through `tinker.py`. `MODEL_PROVIDER=tinker` uses `TINKER_API_KEY`; `MODEL_PROVIDER=anthropic` uses `ANTHROPIC_API_KEY`. The official Anthropic Python client is used for the compatible Tinker endpoint. This dependency is installed from `requirements.txt`; the project is not standard-library-only.

The current Tinker default is DeepSeek. `effort=None` / `--effort none` omits an effort override and leaves reasoning to the endpoint. Explicit values are sent as `output_config.effort`; verify provider/model support before changing them. An existing study's model is inherited from the build unless explicitly overridden. See [DeepSeek configuration](DEEPSEEK.md).

Schema instructions are sent in the prompt and validated locally. No training or model-weight updates occur. Parsed thinking blocks are not used as answer text. Usage logs retain input, cache creation, cache read and output token counters; counts alone are not an invoice. See the provider's billing console for actual charges/credits.

## Older utilities

The standalone server accepts a conditions configuration; presets are in `conditions.example.json` and `conditions.deepseek.example.json`. They are optional developer examples. Do not overwrite a populated `conditions.local.json` just to use the guided workflow.

The `.claude/skills/` storage/parser helpers and legacy CLI runners remain dependencies or compatibility interfaces. Claude Code itself is not required for the API workflow. Independently extracted goals-only stores answer a different question from the matched rationale-removal ablation and must not be mislabeled as equivalent.

## Tests

Run `python -m unittest discover -s tests` in the virtual environment. Tests use synthetic fixtures/fake provider calls. See [evaluation documentation](../evals/README.md) for UI, assignment and analysis behavior.
