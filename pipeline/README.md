# Configurable model API pipeline

**For the combined Chat + Evaluation interface**, use `python -m pipeline.app --memory PATH --participant p01` after building your memory. It automatically prepares snapshots and configuration, then keeps chat, question approval, and ratings in one browser tab. See [the app guide](../evals/GUIDED.md). The standalone server below remains available for compatibility and researcher diagnostics.

Ask a question in a local UI. It goes to the model under every configured condition (design: [docs/memory-retrieval-design.md](../docs/memory-retrieval-design.md)):

| Condition | Snapshot | `mode` | Calls |
|---|---|---|---|
| **B** `no_memory` (control) | none | — | answer |
| **E** goal understanding | `goals_rationale` | `clustered` | select clusters, select records, answer |
| **A1** no clustering | `no_clustering` | `flat` | select records, answer |
| **A2** goals only | `goals_only` | `clustered` | select clusters, select records, answer |

Every answer call is the same: `BASE_SYSTEM` (+ `MEMORY_LAYER` for memory conditions) as the system prompt, the question as the only user message, no tools. Retrieval happens first, in separate stateless calls to the same model with the same settings. It uses the stage templates imported from `.claude/skills/baseline-shared/eval_run.py`, so this pipeline and the CLI runner cannot drift apart. Code then packs the ranked records into `retrieval_budget` tokens.

- The memory layer has identical wording and format in E, A1 and A2. It shows the snapshot's projected records (including `goal_ids` on rationales) but never cluster names.
- It is injected even when nothing was selected (`(no relevant memories)`).
- A1 is never sent a cluster index.
- The settings fingerprint covers the settings, `BASE_SYSTEM`, `MEMORY_LAYER`, the retrieval templates, and each condition's id, mode and snapshot condition.

## Model provider

Every model call (retrieval stages, answers and ingest) goes through `pipeline/tinker.py`. `MODEL_PROVIDER=tinker` (default) uses Tinker's Anthropic-compatible endpoint and `TINKER_API_KEY`; `MODEL_PROVIDER=anthropic` uses Anthropic's endpoint and `ANTHROPIC_API_KEY`. The same model builds, retrieves and answers, limiting independent validation.

**For the DeepSeek study setup**, see [DeepSeek through Tinker](DEEPSEEK.md). DeepSeek is the Tinker default; no `--model` or `--effort` flag is needed for a new build. The guide includes a new build, the combined app, reasoning-setting caveats, and an optional standalone-server preset.

- **Models:** Tinker serves open-weight models, not Claude. `model` takes a [Tinker model ID](https://tinker-docs.thinkingmachines.ai/tinker/models/models_and_pricing/) such as `deepseek-ai/DeepSeek-V4.1-Flash-1017:peft:262144` (the default), or a `tinker://…/sampler_weights/…` checkpoint. Keep the input plus `max_tokens` within the model's context window, which is 256K for the default DeepSeek model.
- **Effort** defaults to omitted (`none` / JSON `null`) for Tinker, leaving reasoning at the endpoint default. This does not disable thinking. An explicit effort setting is sent as `output_config.effort`. Tinker returns HTTP 400 for a model without effort support. For such a model, set `"effort": null`, or pass `--effort none` to the ingest.
- **Not available through Tinker, so not used:**
  - structured outputs: the JSON schema is put in the prompt, and replies are parsed and validated in code
  - the Message Batches API
  - server-side refusal fallback
  - prompt caching
- **Thinking:** replies may start with `thinking` blocks, and only the text is read.

## Using Claude instead of Tinker

Set the provider in the repo-root `.env` (or the environment) and add your key:

```sh
echo 'MODEL_PROVIDER=anthropic' >> .env
echo 'ANTHROPIC_API_KEY=sk-ant-...' >> .env
```

The default model becomes `claude-sonnet-5-5`; override it with `--model` (ingest) or `settings.model` (server config). Use the same provider and model to build both memories and to answer. Memories built under one provider cannot be resumed under another, since the settings fingerprint includes the endpoint. If a Claude model rejects `output_config.effort` (HTTP 400), pass `--effort none` to ingest and set `"effort": null` in the config.

## Setup

```sh
python3 -m venv .venv && .venv/bin/pip install -r pipeline/requirements.txt
echo 'TINKER_API_KEY=...' >> .env    # repo root, ignored by git (or export it)
cp pipeline/conditions.example.json pipeline/conditions.local.json   # ignored by git
```

Make frozen snapshots with the shared runner. No evidence archive, revisions or raw history is copied into them:

```sh
E=.claude/skills/baseline-shared/eval_run.py
python3 $E snapshot --memory ~/memory-study/p02/goals-rationale --condition goals_rationale --out evals/private/p02/snapshots/goals_rationale
python3 $E snapshot --memory ~/memory-study/p02/goals-rationale --condition no_clustering   --out evals/private/p02/snapshots/no_clustering
python3 $E snapshot --memory ~/memory-study/p02/goals-only      --condition goals_only      --out evals/private/p02/snapshots/goals_only
```

Point each condition at its snapshot in `conditions.local.json`. Relative paths resolve against the config file's folder. A condition with `"snapshot": null` is skipped.

```json
{"id": "goals_rationale", "label": "E: goal understanding, clustered", "mode": "clustered",
 "snapshot": "../evals/private/p02/snapshots/goals_rationale"}
```

Loading refuses these:
- a folder that is not a frozen snapshot
- a `mode` that does not match the snapshot (`no_clustering` must be `flat`; `goals_rationale`/`goals_only` must be `clustered`)
- a `no_clustering` snapshot whose records differ from the configured `goals_rationale` snapshot
- the old `memory_dir`/`instructions`/`max_tool_turns` keys

Settings:
- `retrieval_budget` (B_r, tokens of packed memory) is required once any memory condition is enabled.
- `max_clusters` (k) defaults to `null`, which means no cap, as in `eval_run.py`. When set, the first k clusters the model lists are kept; the rest are logged in `clusters_over_limit`.
- `context_mode` defaults to `"ranked"`. Optional `"fill_budget"` packs ranked records, then considers remaining candidates in index order while they fit. It changes the settings fingerprint. Whole records mean equal context lengths are not guaranteed.

Offline controls: `python3 -m pipeline.offline derive --source E_STORE --out A2_SNAPSHOT` makes a matched projected A2 snapshot; `python3 -m pipeline.offline audit --e E_STORE --a2 A2_STORE --out LEAKS.csv` lists broad reason-language hits for human labeling; `python3 -m pipeline.offline checklist --source E_STORE --sample 20 --out CHECKLIST.md` prints rationale evidence and a seeded sample of other records. Keep report paths outside Git. The independent A2 build remains a non-matched comparison.

`python3 -m pipeline.report LOG.jsonl` reports context tokens, included records and rationales, degraded count, and linked goal pairs. `python3 -m pipeline.repeat --config CONFIG --questions QUESTIONS.json --n 3 --log NEW.jsonl --yes` measures per-condition spread. It prints a prompt-token estimate and refuses paid calls without `--yes` (~53k prompt tokens per question per repeat across four conditions).

## Build memories through the API (one-time ingest)

`pipeline/ingest.py` builds a memory store from an export through Tinker, without a Claude Code session. Use it for both conditions, with the same model and settings:

```sh
.venv/bin/python -m pipeline.ingest --export ~/exports/chatgpt/conversations.json \
  --out ~/memory-study/p02/goals-rationale --condition goals_rationale --cutoff 2025-06-30
.venv/bin/python -m pipeline.ingest --export ~/exports/claude/ \
  --out ~/memory-study/p02/goals-only --condition goals_only --cutoff 2025-06-30
```

`--export` takes ChatGPT `conversations*.json` files, Claude `conversations.json` files, or the export folders, and several can be mixed. The formats are detected by shape (`memory-shared/parse_export.py`).

The build runs in three steps:

1. **Parse.** The export becomes chronological batches under `OUT/archive/`, with the cutoff applied. This step is shared with the skills. Branched Claude conversations are skipped unless you pass `--claude-branches latest`.
2. **Extract.** One stateless call per batch returns candidate records as JSON. The schema is in the prompt, and code validates each reply. An invalid reply is sent back with the error, up to `--max-repairs` times. Batches are independent, so they run in parallel (`--workers`). Code then cleans each candidate:
   - fills evidence dates and roles from the archive
   - drops excerpts that aren't verbatim and evidence that isn't in the batch
   - drops candidates with no user-message evidence
   - sets single-conversation inferences to `uncertain`
3. **Consolidate.** Batches are handled one at a time, in date order. The model sees the current store (cluster index plus active records) and the batch's candidates. It returns, for each candidate, `add`, `merge_into` or `skip`, plus supersedes, rationale goal links, status updates and cluster changes. Code turns that plan into the store's own ops and applies them through `mem.py` or `bmem.py`, which validate everything. If the store rejects a plan, the error goes back to the model, up to `--max-repairs` times.

The extraction, goals-only boundary and cluster rules are read verbatim from the skills' `SKILL.md` files, so the API build and `/memory-build` follow one specification.

**Resuming:** the prompts, schemas, model and settings are fingerprinted in `OUT/ingest/run.json`. Rerunning the same command after a failure resumes: finished extraction and applied batches are not redone. A run with different settings is refused.

**Outputs and logs:**
- `OUT/ingest/extract/`: candidates and cleaning notes for each batch
- `OUT/ops/`: the ops that were applied
- `OUT/ingest/calls.jsonl`: each call's usage and the model that served it

**Not automated:**
- Compression to `--budget`. Going over budget is reported.
- Acknowledging goals-only boundary flags. A person reviews `views/build_report.md`, then rewrites or `bmem.py ack`s each flag before a snapshot is allowed.

Tinker defaults: `deepseek-ai/DeepSeek-V4.1-Flash-1017:peft:262144`, effort omitted, and `--max-tokens 32000`. Explicit `--model` and `--effort` arguments override these. The Claude provider keeps its Sonnet default with ingest effort `high`. If a batch overflows the context window, lower `--batch-size` or `--max-chars`.

## Run

```sh
.venv/bin/python -m pipeline.server --config pipeline/conditions.local.json --log pipeline/logs/dev.jsonl
.venv/bin/python -m pipeline.server ... --blind   # participant sessions
```

- **Default mode:** each answer shows its condition, calls, retrieved memories and token use, latency and flags.
- **`--blind`:** answers appear as numbered slots in a shuffled order. The UI receives no condition IDs or diagnostics. The slot-to-condition key is only in the log.

The server listens on 127.0.0.1 and refuses cross-origin posts. Every question makes paid API calls: 1 for the control, 2 for A1 and 3 each for E and A2. A retrieval stage whose reply cannot be parsed is retried once. If the retry also fails, a fallback is used: word-overlap cluster choice, or candidate order. The fallback is logged in `retrieval.degraded`, and the answer gets the flag `retrieval_degraded`.

## Log rows (`--log`, JSONL)

Each row records:
- the question, session, settings and fingerprint
- skipped conditions

Each condition's result records:
- `slot`, `answer`, `stop_reason`, `flags` (`truncated`, `refusal:<category>`, `retrieval_degraded`), `error`
- `calls`: each call's stage (`stage1`, `stage2`, `answer`), stop reason and usage
- `retrieval` (memory conditions): `snapshot`, `mode`, `clusters`, `clusters_over_limit`, `candidate_ids`, `selected_ids`, `included_ids`, `dropped_over_budget`, `context_tokens`, `budget_tokens`, `operations`, `retried`, `degraded`
- summed `usage`, `latency_s` and `request_ids`
- `served_by`, the model on each call

Tinker reports prompt tokens in `cache_creation_input_tokens` and `cache_read_input_tokens`, and `input_tokens` is always 0. Tinker's docs say otherwise, but this was observed 2026-11-01. Logs keep all three fields, and prompt tokens are their sum.

Keep logs outside every snapshot and memory directory; the server refuses a log path inside one. Logs contain participant questions and answers, so they stay off GitHub (`pipeline/logs/` is ignored).

## Not built yet

- Preference capture and 1–4 ranking in this UI
- Conversation history (each question is independent)
- Streaming
- Pulling in a rationale's linked goal automatically (see "To decide" in the design doc)
