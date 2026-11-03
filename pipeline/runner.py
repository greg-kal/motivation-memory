"""Answer one question under one condition through the Tinker API (pipeline/tinker.py).

Memory conditions run retrieval first (stateless calls with retrieve.SYSTEM_PROMPT), then every
condition makes exactly one tool-free answer call: system = BASE_SYSTEM (+ MEMORY_LAYER), user = question.
"""
import time

import anthropic

from . import retrieve, tinker
from .conditions import BASE_SYSTEM, answer_system

# Tinker reports prompt tokens in the cache fields (input_tokens is 0); prompt = sum of the three input keys
USAGE_KEYS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")


def _create(client, settings, **kw):
    kw.update(model=settings.model, max_tokens=settings.max_tokens)
    if settings.effort is not None:
        kw["output_config"] = {"effort": settings.effort}
    return client.messages.create(**kw)


_text = tinker.text_of


def run(client, settings, cond, question):
    """Returns a log-ready dict. API failures are recorded, not raised, so other conditions still finish."""
    out = {"condition": cond.id, "answer": "", "stop_reason": None, "served_by": [],
           "calls": [], "usage": dict.fromkeys(USAGE_KEYS, 0), "request_ids": [], "retrieval": None,
           "error": None, "flags": []}

    def call(stage, system, user):
        resp = _create(client, settings, system=system, messages=[{"role": "user", "content": user}])
        usage = {k: getattr(resp.usage, k, 0) or 0 for k in USAGE_KEYS}
        for k in USAGE_KEYS:
            out["usage"][k] += usage[k]
        out["request_ids"].append(getattr(resp, "_request_id", None))
        out["served_by"].append(getattr(resp, "model", None))
        out["calls"].append({"stage": stage, "stop_reason": resp.stop_reason, "usage": usage})
        return resp

    t0 = time.monotonic()
    try:
        system = BASE_SYSTEM
        if cond.snap is not None:
            def select(stage, prompt):
                text = _text(call(stage, retrieve.SYSTEM_PROMPT, prompt))
                out["calls"][-1]["reply"] = text  # kept so a failed parse can be diagnosed from the log
                return text

            records, out["retrieval"] = retrieve.retrieve(select, cond.snap, cond.mode, question,
                                                          settings.retrieval_budget, settings.max_clusters,
                                                          settings.context_mode)
            if out["retrieval"]["degraded"]:
                out["flags"].append("retrieval_degraded")
            system = answer_system(records)
        resp = call("answer", system, question)
        out["stop_reason"] = resp.stop_reason
        out["answer"] = _text(resp)
        if resp.stop_reason == "refusal":
            out["flags"].append(f"refusal:{getattr(getattr(resp, 'stop_details', None), 'category', None)}")
        elif resp.stop_reason == "max_tokens":
            out["flags"].append("truncated")
    except anthropic.APIStatusError as e:
        out["error"] = f"{type(e).__name__} {e.status_code}: {e.message}"
    except anthropic.APIConnectionError as e:
        out["error"] = f"{type(e).__name__}: {e}"
    out["latency_s"] = round(time.monotonic() - t0, 2)
    return out
