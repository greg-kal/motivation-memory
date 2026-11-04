# DeepSeek through Tinker

No new provider adapter or SDK is needed. The existing Anthropic-compatible client accepts Tinker's model IDs. DeepSeek is now the default for `MODEL_PROVIDER=tinker` (also the default provider). Override the model with `--model` (ingest and combined app) or `settings.model` (standalone server). A shell variable named `MODEL_NAME` is not read by this repo.

The pinned [Tinker catalog](https://tinker-docs.thinkingmachines.ai/tinker/models/models_and_pricing/) ID is:

```text
deepseek-ai/DeepSeek-V4.1-Flash-1017:peft:262144
```

This selects the October 17 version with a 256K context window. `:peft:262144` is Tinker's extended-context model ID; it does not mean the participant trains a model.

## Configure the provider

From the repo root, activate the environment and set the provider:

```sh
source .venv/bin/activate
export MODEL_PROVIDER=tinker
```

Put `TINKER_API_KEY=...` in the repo-root ignored `.env`, or export it in the same terminal. An Anthropic key cannot authenticate to Tinker. Changing the provider and model does not start calls by itself.

## Build a new memory

```sh
python -m pipeline.ingest \
  --export "$HOME/Downloads/conversations.json" \
  --out "$HOME/memory-study/my-memory-deepseek" \
  --condition goals_rationale
```

Use a new output folder for a new model. To resume this build, rerun the identical command. The model and settings are recorded in `ingest/run.json`; changing them is deliberately refused. Extraction and consolidation both use the selected model.

## Open chat, question approval, and evaluation

```sh
python -m pipeline.app \
  --memory "$HOME/memory-study/my-memory-deepseek" \
  --participant p01 \
  --out evals/private/p01/deepseek-1017
```

For a fresh DeepSeek build, the app inherits its recorded model. It creates the snapshots and four-condition config automatically. Question drafting, retrieval, and answers use this selected model; all four conditions share the same model settings. No manual conditions file is needed. Repeat the same command to resume, or use a different participant ID and output folder for another person. Reusing a workspace from a different model is refused.

An existing Claude-built memory can also be supplied to `--memory` with the explicit DeepSeek `--model` and a new `--out`. This changes drafting/retrieval/answering, but does not rebuild the saved memories: record that experiment as a Claude builder with a DeepSeek study model. For an entirely DeepSeek study, use the new build above. Source memories and old study results are preserved.

### Reasoning settings

Tinker now defaults to `--effort none`: **omit `output_config.effort`**, not disable reasoning. Tinker's API documentation describes effort controls for Thinking Machines models and says unsupported models return HTTP 400; it does not establish which effort values this DeepSeek endpoint accepts. This recipe leaves reasoning to the endpoint default and does not send `thinking={"type":"disabled"}`. In JSON configuration the equivalent is `"effort": null`.

Do not label these runs “max effort” or assume they reproduce leaderboard settings. If an explicit DeepSeek effort setting is verified with Tinker, pin it consistently across study conditions and participants in a new workspace. Output limits still apply to reasoning and final output; truncation is an error, so increase `--max-tokens` if needed and start a new run when settings change. See [Tinker's API documentation](https://tinker-docs.thinkingmachines.ai/tinker/compatible-apis/anthropic/).

## Standalone server preset (optional)

Only for the older standalone server, copy the supplied preset:

```sh
cp pipeline/conditions.deepseek.example.json pipeline/conditions.local.json
```

Then fill each memory condition's `snapshot` with an appropriate frozen snapshot path before starting `python -m pipeline.server --config pipeline/conditions.local.json`. The preset has all four conditions, but memory conditions with `snapshot: null` are skipped. Copying the preset overwrites an existing local config; preserve it first if needed.

Both `conditions.example.json` and the DeepSeek preset now select DeepSeek with `effort: null`. Existing local configs are not rewritten: an explicit `settings.model` or `settings.effort` still takes precedence. The combined app retains the model recorded in an existing build unless `--model` overrides it; an old Inkling or Claude build is not silently relabeled as DeepSeek. Saved workspaces still require the original settings to resume.
