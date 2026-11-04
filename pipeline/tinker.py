"""Every model call in this pipeline goes through one Anthropic-style Messages API: Tinker's (default) or
Claude's (MODEL_PROVIDER=anthropic). Everything below describes Tinker; Claude supports a superset.

https://tinker-docs.thinkingmachines.ai/tinker/compatible-apis/anthropic/

The official `anthropic` SDK is pointed at Tinker's base URL with TINKER_API_KEY. Tinker serves open-weight
models (catalog IDs such as `deepseek-ai/DeepSeek-V4.1-Flash-1017:peft:262144`, or
`tinker://...` sampler checkpoints), so the
Claude-only features are not used:
- no structured outputs: the JSON schema goes in the system prompt, and replies are parsed and validated here
- no Message Batches API, no server-side refusal fallback, no cache_control (Tinker ignores it)
- usage: Tinker reports prompt tokens in cache_creation_input_tokens + cache_read_input_tokens, with
  input_tokens = 0 (observed 2026-11-01), so logs keep all three input fields
- effort is sent as output_config.effort; a model without effort support returns HTTP 400
- replies may contain `thinking` blocks before the text; only text blocks are read
"""
import json
import os
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parents[1] / ".env"  # repo root; ignored by git

# Provider: "tinker" (default) or "anthropic" (Claude API). Set MODEL_PROVIDER in the environment or .env.
# With "anthropic" the Claude-only features below are still unused, so the pipeline behaves the same.
_PROVIDERS = {
    "tinker": ("https://tinker.thinkingmachines.dev/services/tinker-prod/anthropic/api",
               "deepseek-ai/DeepSeek-V4.1-Flash-1017:peft:262144", "TINKER_API_KEY"),
    "anthropic": ("https://api.anthropic.com", "claude-sonnet-5-5", "ANTHROPIC_API_KEY"),
}


def _from_env_file(name, path=None):
    """Read NAME=value (optionally `export NAME=value`, optionally quoted) from a .env file."""
    path = path or ENV_FILE
    if not path.exists():
        return None
    for line in path.read_text().splitlines():
        line = line.strip()
        if line.startswith("export "):
            line = line[7:].lstrip()
        k, sep, v = line.partition("=")
        if sep and k.strip() == name:
            v = v.strip()
            if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
                v = v[1:-1]
            return v or None
    return None


PROVIDER = os.environ.get("MODEL_PROVIDER") or _from_env_file("MODEL_PROVIDER") or "tinker"
if PROVIDER not in _PROVIDERS:
    raise SystemExit(f"MODEL_PROVIDER must be one of {sorted(_PROVIDERS)}, not {PROVIDER!r}")
BASE_URL, DEFAULT_MODEL, KEY_ENV = _PROVIDERS[PROVIDER]
# DeepSeek uses the endpoint's default reasoning behavior: omit optional effort, don't disable thinking.
# Preserve the existing Claude effort defaults when that provider is selected.
DEFAULT_EFFORT = None if PROVIDER == "tinker" else "medium"
DEFAULT_INGEST_EFFORT = None if PROVIDER == "tinker" else "high"


def make_client():
    """An anthropic.Anthropic client for the chosen provider, always with an explicit base_url
    (so ANTHROPIC_BASE_URL in the shell is ignored). Tinker never falls back to api.anthropic.com.

    The key (TINKER_API_KEY or ANTHROPIC_API_KEY) comes from the environment, else from the repo's .env file."""
    import anthropic  # imported here so tests and --help work without the SDK

    key = os.environ.get(KEY_ENV) or _from_env_file(KEY_ENV)
    if not key:
        raise SystemExit(f"{KEY_ENV} is not set: add `{KEY_ENV}=...` to {ENV_FILE} or export it")
    return anthropic.Anthropic(base_url=BASE_URL, api_key=key)


def text_of(resp):
    """The reply's text blocks joined; thinking blocks are skipped."""
    return "".join(b.text for b in resp.content if getattr(b, "type", None) == "text").strip()


def text_blocks(resp):
    """The reply as resendable assistant content (text only: Tinker's thinking signatures are empty)."""
    return [{"type": "text", "text": b.text} for b in resp.content if getattr(b, "type", None) == "text"]


def schema_instruction(schema):
    return ("Reply with one JSON object and nothing else: no prose and no code fences. It must match this "
            "JSON Schema exactly (every listed property present, no others):\n<schema>\n"
            + json.dumps(schema, indent=1) + "\n</schema>")


class SchemaError(ValueError):
    pass


def parse_json(text):
    """The JSON object in a reply. Tolerates code fences and stray prose around one object."""
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else ""
        t = t.rsplit("```", 1)[0]
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        pass
    start = t.find("{")
    if start >= 0:
        try:
            obj, _ = json.JSONDecoder().raw_decode(t[start:])
            return obj
        except json.JSONDecodeError as e:
            raise SchemaError(f"reply was not JSON: {e}")
    raise SchemaError("reply contained no JSON object")


_TYPES = {"object": dict, "array": list, "string": str, "null": type(None), "boolean": bool}


def validate(value, schema, path="$"):
    """Check `value` against the subset of JSON Schema this pipeline uses. Raises SchemaError."""
    if "anyOf" in schema:
        errors = []
        for s in schema["anyOf"]:
            try:
                return validate(value, s, path)
            except SchemaError as e:
                errors.append(str(e))
        raise SchemaError(f"{path}: matches none of the allowed forms ({'; '.join(errors)})")
    t = schema.get("type")
    if t == "integer":
        ok = isinstance(value, int) and not isinstance(value, bool)
    elif t == "number":
        ok = isinstance(value, (int, float)) and not isinstance(value, bool)
    elif t in _TYPES:
        ok = isinstance(value, _TYPES[t]) and not (t != "boolean" and isinstance(value, bool))
    else:
        ok = True
    if not ok:
        raise SchemaError(f"{path}: expected {t}, got {type(value).__name__}")
    if "enum" in schema and value not in schema["enum"]:
        raise SchemaError(f"{path}: {value!r} is not one of {schema['enum']}")
    if t == "object":
        props = schema.get("properties", {})
        missing = [k for k in schema.get("required", []) if k not in value]
        if missing:
            raise SchemaError(f"{path}: missing {missing}")
        if schema.get("additionalProperties") is False:
            extra = sorted(set(value) - set(props))
            if extra:
                raise SchemaError(f"{path}: unexpected {extra}")
        for k, v in value.items():
            if k in props:
                validate(v, props[k], f"{path}.{k}")
    elif t == "array" and "items" in schema:
        for i, v in enumerate(value):
            validate(v, schema["items"], f"{path}[{i}]")
    return value
