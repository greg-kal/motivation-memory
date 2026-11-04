# DeepSeek through Tinker

Follow the [main setup and workflow](../README.md). It includes virtual-environment creation, dependencies, credentials and the automatic build-to-evaluation command. This page documents model-specific behavior rather than a second setup path.

## Current configuration

The repository's Tinker model default is:

```text
deepseek-ai/DeepSeek-V4.1-Flash-1017:peft:262144
```

Set `MODEL_PROVIDER=tinker` and configure `TINKER_API_KEY` in ignored `.env` or your terminal environment. `MODEL_NAME` is not read by this repository. `--model` explicitly overrides the configured or recorded model.

`--effort none` omits the optional effort parameter; it does **not** disable reasoning. Tinker is configured to use that default. Do not describe the study as “max effort” or assume a particular effort setting was used without recording and verifying it.

## One command from export to evaluation

```sh
python -m pipeline.study \
  --export "$HOME/Downloads/conversations.json" \
  --memory "$HOME/memory-study/p01-deepseek" \
  --participant p01 \
  --study-dir evals/private/p01/deepseek-eval-01
```

The build automatically hands off to the local evaluation app on success. To use an already-completed memory, omit `--export`. To resume an older study, retain its exact existing `--study-dir` and explicit settings.

The app inherits the model recorded in `ingest/run.json`. Drafting, retrieval and answers use the same selected answer model; the four conditions share settings. Goals-only and no-clustering snapshots are derived automatically. No manual config file or second memory build is required.

## Changing models

Use a new memory output folder for a new build model and a new study folder for a new answer model or prompt/settings version. An explicit answer-model override does not rebuild old memories; label that as a mixed builder/answerer experiment. Existing local configs and frozen workspaces are not silently migrated.

The lower-level `pipeline.ingest` command remains build-only; `pipeline.app` remains evaluation-only. Both are useful when a researcher needs nondefault controls. The automatic handoff belongs to `pipeline.study`.

Model availability, rates and supported options are provider-managed: see [Tinker models](https://tinker-docs.thinkingmachines.ai/tinker/models/), [compatible API documentation](https://tinker-docs.thinkingmachines.ai/tinker/compatible-apis/anthropic/), and [Billing](https://tinker.thinkingmachines.ai/billing/).
