"""Single entry point for every LLM call: route by task, retry, failover, disk cache, Langfuse trace."""
import hashlib
import json
import os
from pathlib import Path

import openai
from langfuse.openai import OpenAI  # drop-in client: traces every call when LANGFUSE_* env keys are set

PROVIDERS = {  # name -> (base_url, api-key env var); all speak the OpenAI API
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY"),
    "openrouter": ("https://openrouter.ai/api/v1", "OPENROUTER_API_KEY"),
    "custom": (os.environ.get("OPENAI_BASE_URL"), "OPENAI_API_KEY"),
}

# task -> ordered (provider, pinned model); first is primary, the rest are failover only
ROUTES = {
    # shortcut: OpenRouter :free IDs churn (checked 2026-12-01), re-check `GET /api/v1/models` when failover 404s
    "extract": [("groq", "openai/gpt-oss-120b"), ("openrouter", "nvidia/nemotron-3-ultra-550b-a55b:free")],
    "extract_small": [("groq", "openai/gpt-oss-20b"), ("openrouter", "google/gemma-4-26b-a4b-it:free")],
    "answer": [("groq", "openai/gpt-oss-120b"), ("openrouter", "nvidia/nemotron-3-ultra-550b-a55b:free")],
    "judge": [("openrouter", "google/gemma-4-31b-it:free")],  # different model family from the extractor
}

CACHE_DIR = Path(os.environ.get("REDSTRING_CACHE", ".redstring/cache"))
class EmptyResponse(Exception):
    """Provider answered 200 with no choices (OpenRouter does this for upstream errors)."""


FAILOVER_ERRORS = (openai.RateLimitError, openai.InternalServerError, openai.APIConnectionError, EmptyResponse)


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _client(provider: str) -> OpenAI:
    base_url, key_env = PROVIDERS[provider]
    # SDK retries 429/5xx/connection errors with exponential backoff
    return OpenAI(base_url=base_url, api_key=os.environ[key_env], max_retries=3)


def complete(task, messages, prompt_version, chunk_hash=None, evaluation=None, provider=None, **params):
    """Return {"text", "provider", "model", "usage", "cached"}.

    Cache key = prompt_version + model + chunk_hash (+ params). Without chunk_hash, the messages are hashed.
    evaluation=True (or REDSTRING_EVAL=1) disables provider failover so results stay on the pinned model.
    provider="groq"|"openrouter" (or REDSTRING_PROVIDER) pins one provider: no failover, error if its key is missing.
    """
    if evaluation is None:
        evaluation = os.environ.get("REDSTRING_EVAL") == "1"
    content_hash = chunk_hash or sha256(json.dumps(messages, sort_keys=True))
    provider = provider or os.environ.get("REDSTRING_PROVIDER") or None
    routes = [r for r in ROUTES[task] if provider in (None, r[0])]
    if not routes:
        raise ValueError(f"Task {task!r} has no route for provider {provider!r}: {ROUTES[task]}")
    routes = [r for r in routes if os.environ.get(PROVIDERS[r[0]][1])]
    if not routes:
        raise RuntimeError(f"No API key set for any provider of task {task!r}: {ROUTES[task]}")
    if evaluation or provider:
        routes = routes[:1]

    for i, (provider, model) in enumerate(routes):
        key = sha256(json.dumps([prompt_version, provider, model, content_hash, params], sort_keys=True))
        path = CACHE_DIR / f"{key}.json"
        if path.exists():
            return {**json.loads(path.read_text(encoding="utf-8")), "cached": True}
        try:
            resp = _client(provider).chat.completions.create(
                model=model, messages=messages, name=task,
                metadata={"prompt_version": prompt_version, "chunk_hash": content_hash}, **params)
            if not resp.choices:
                raise EmptyResponse(f"{provider} {model}: {resp}")
        except FAILOVER_ERRORS:
            if i == len(routes) - 1:
                raise
            continue
        out = {"text": resp.choices[0].message.content, "provider": provider, "model": model,
               "usage": resp.usage.model_dump() if resp.usage else None}
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")  # write-then-rename so a crash never leaves a half cache file
        tmp.write_text(json.dumps(out), encoding="utf-8")
        tmp.replace(path)
        return {**out, "cached": False}


if __name__ == "__main__":  # Phase 0 gate: one traced call, then the same call served from cache
    msgs = [{"role": "user", "content": "Reply with exactly: redstring ok"}]
    for _ in range(2):
        r = complete("answer", msgs, prompt_version="smoke-v1")
        print(r["provider"], r["model"], "cached" if r["cached"] else "live", repr(r["text"]), r["usage"])
    from langfuse import get_client
    get_client().flush()
