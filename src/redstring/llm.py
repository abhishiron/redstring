"""Single entry point for every LLM call: route by task, retry, failover, disk cache, optional Langfuse trace.

API keys are read from the environment at call time and never written: the cache stores reply text, provider,
model, usage and latency only."""
import functools
import hashlib
import json
import os
import time
from pathlib import Path

import httpx
import openai

PROVIDERS = {  # name -> (base_url, api-key env var); all speak the OpenAI API
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY"),
    "openrouter": ("https://openrouter.ai/api/v1", "OPENROUTER_API_KEY"),
    "custom": (None, "REDSTRING_API_KEY"),  # any OpenAI-compatible endpoint: REDSTRING_BASE_URL (+ key if it needs one)
    "litellm": ("http://localhost:4000", "LITELLM_MASTER_KEY"),  # local proxy, see litellm.config.yaml
    "wandb": ("https://api.inference.wandb.ai/v1", "WANDB_API_KEY"),  # W&B Inference; also needs WANDB_PROJECT
}
LITELLM_DEFAULT_ALIAS = "redstring-main"
START_LITELLM = "Start LiteLLM: scripts/start_litellm.ps1"

# task -> ordered (provider, pinned model); first is primary, the rest are failover only
ROUTES = {
    # shortcut: OpenRouter :free IDs churn (checked 2026-12-01), re-check `GET /api/v1/models` when failover 404s
    # wandb is paid: used only when pinned (provider="wandb"), never as unpinned failover
    "extract": [("groq", "openai/gpt-oss-120b"), ("openrouter", "nvidia/nemotron-3-ultra-550b-a55b:free"),
                ("wandb", "openai/gpt-oss-120b")],
    "extract_small": [("groq", "openai/gpt-oss-20b"), ("openrouter", "google/gemma-4-26b-a4b-it:free"),
                      ("wandb", "openai/gpt-oss-20b")],
    "answer": [("groq", "openai/gpt-oss-120b"), ("openrouter", "nvidia/nemotron-3-ultra-550b-a55b:free"),
               ("wandb", "openai/gpt-oss-120b")],
    "judge": [("openrouter", "google/gemma-4-31b-it:free")],  # different model family from the extractor
    "decompose": [("groq", "openai/gpt-oss-120b"), ("wandb", "openai/gpt-oss-120b")],  # Phase 3 question decomposition
}

# Package presets (redstring ask / extract): one provider and model per call, never failover.
PRESETS = {"wandb": "openai/gpt-oss-120b", "groq": "openai/gpt-oss-120b", "openrouter": "openai/gpt-oss-120b"}


def no_provider(windows: bool = os.name == "nt") -> str:
    """The error when no key is set: a one-line example for this shell first, then every variable."""
    example = '$env:GROQ_API_KEY = "your-key"   (PowerShell)' if windows else "export GROQ_API_KEY=your-key"
    return (f"No LLM provider configured. For example:\n  {example}\n"
            "This lasts until the terminal window is closed. Or set one of: WANDB_API_KEY + "
            "WANDB_PROJECT=<team>/<project>, GROQ_API_KEY, OPENROUTER_API_KEY, or REDSTRING_BASE_URL "
            "(+ REDSTRING_API_KEY) + REDSTRING_MODEL for any OpenAI-compatible endpoint; REDSTRING_PROVIDER picks one "
            "when several are set. `redstring search` needs no key.")


CACHE_DIR = Path(os.environ.get("REDSTRING_CACHE", ".redstring/cache"))


class CacheMiss(RuntimeError):
    """REDSTRING_CACHE_ONLY=1 and the reply is not cached: no API call is made."""


class EmptyResponse(Exception):
    """Provider answered 200 with no choices (OpenRouter does this for upstream errors)."""


FAILOVER_ERRORS = (openai.RateLimitError, openai.InternalServerError, openai.APIConnectionError, EmptyResponse)


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def resolve(provider: str | None = None, model: str | None = None) -> tuple[str, str]:
    """(provider, model) for the package: argument, else REDSTRING_PROVIDER / REDSTRING_MODEL, else the first preset
    whose key is set (W&B, Groq, OpenRouter), else a custom endpoint if REDSTRING_BASE_URL is set."""
    provider = provider or os.environ.get("REDSTRING_PROVIDER") or None
    if provider is None:
        provider = next((p for p in PRESETS if os.environ.get(PROVIDERS[p][1])), None)
        provider = provider or ("custom" if os.environ.get("REDSTRING_BASE_URL") else None)
    if provider is None:
        raise RuntimeError(no_provider())
    if provider not in (*PRESETS, "custom"):
        raise ValueError(f"Unknown provider {provider!r}: use one of {', '.join((*PRESETS, 'custom'))}")
    model = model or os.environ.get("REDSTRING_MODEL") or PRESETS.get(provider)
    if not model:
        raise RuntimeError("Provider custom needs a model: set REDSTRING_MODEL")
    return provider, model


def _tracing() -> bool:
    return os.environ.get("REDSTRING_TRACING") == "1"


def _openai_class():
    if not _tracing():
        return openai.OpenAI
    try:
        from langfuse.openai import OpenAI  # drop-in client: traces every call with the LANGFUSE_* keys
    except ImportError:
        raise RuntimeError("REDSTRING_TRACING=1 needs the tracing extra: pip install 'redstring-kg[tracing]'") from None
    return OpenAI


def _trace_kwargs(task: str, prompt_version: str, content_hash: str) -> dict:
    """Langfuse-only arguments; plain OpenAI-compatible endpoints would reject them."""
    if not _tracing():
        return {}
    return {"name": task, "metadata": {"prompt_version": prompt_version, "chunk_hash": content_hash}}


def _client(provider: str):
    base_url, key_env = PROVIDERS[provider]
    api_key = os.environ.get(key_env)
    if provider == "custom":
        base_url = os.environ.get("REDSTRING_BASE_URL")
        if not base_url:
            raise RuntimeError("Provider custom needs REDSTRING_BASE_URL")
        api_key = api_key or "not-needed"  # local servers often take no key; the SDK needs a non-empty string
    elif not api_key:
        raise RuntimeError(f"No API key: set {key_env}")
    project = None
    if provider == "wandb":  # W&B bills and tracks usage per <team>/<project>
        project = os.environ.get("WANDB_PROJECT")
        if not project or "/" not in project:
            raise RuntimeError("Set WANDB_PROJECT=<team>/redstring for provider wandb")
    # SDK retries 429/5xx/connection errors with exponential backoff
    return _openai_class()(base_url=base_url, api_key=api_key, project=project, max_retries=3)


@functools.cache
def litellm_backend(alias: str) -> str:
    """Fail-fast proxy check: reachable, master key accepted, alias served by one backend model. Returns that model."""
    base_url, key_env = PROVIDERS["litellm"]
    if not os.environ.get(key_env):
        raise RuntimeError(f"{key_env} is not set. {START_LITELLM}")
    try:
        r = httpx.get(f"{base_url}/v1/model/info", headers={"Authorization": f"Bearer {os.environ[key_env]}"}, timeout=10)
    except httpx.TransportError as e:
        raise RuntimeError(f"LiteLLM proxy not reachable at {base_url} ({type(e).__name__}). {START_LITELLM}") from None
    if r.status_code in (401, 403):
        raise RuntimeError(f"LiteLLM rejected {key_env} (HTTP {r.status_code}). {START_LITELLM}")
    r.raise_for_status()
    data = r.json()["data"]
    backends = sorted({m["litellm_params"]["model"] for m in data if m["model_name"] == alias})
    if not backends:
        raise RuntimeError(f"LiteLLM does not serve alias {alias!r} (serves {sorted({m['model_name'] for m in data})}). {START_LITELLM}")
    if len(backends) > 1:
        raise RuntimeError(f"LiteLLM alias {alias!r} maps to several backend models {backends}; one run needs one model")
    return backends[0]


def complete(task, messages, prompt_version, chunk_hash=None, evaluation=None, provider=None, model=None,
             cache_dir=None, **params):
    """Return {"text", "provider", "model", "backend_model", "deployment_id", "usage", "cached"}.

    Cache key = prompt_version + model + chunk_hash (+ params). Without chunk_hash, the messages are hashed.
    evaluation=True (or REDSTRING_EVAL=1) disables provider failover so results stay on the pinned model.
    provider="groq"|"openrouter"|"wandb" (or REDSTRING_PROVIDER) pins one provider: no failover, error if its key is missing.
    provider="litellm" sends every task to the local proxy alias `model` (default redstring-main), never failing over;
    "model" is then the alias, "backend_model" the deployment model (x-litellm-model-name), "deployment_id" x-litellm-model-id.
    provider + model (both given): that one route, e.g. the package's resolve(); provider "custom" = REDSTRING_BASE_URL.
    A pinned provider's cached reply is served even without its key. REDSTRING_CACHE_ONLY=1: a miss raises CacheMiss.
    """
    cache_dir = Path(cache_dir) if cache_dir else CACHE_DIR
    if evaluation is None:
        evaluation = os.environ.get("REDSTRING_EVAL") == "1"
    content_hash = chunk_hash or sha256(json.dumps(messages, sort_keys=True))
    provider = provider or os.environ.get("REDSTRING_PROVIDER") or None
    if provider == "litellm":
        return _complete_litellm(task, messages, prompt_version, content_hash, model or LITELLM_DEFAULT_ALIAS, params)
    if provider and model:
        routes = [(provider, model)]
    else:
        routes = [r for r in ROUTES[task] if provider == r[0] or (provider is None and r[0] != "wandb")]
    if not routes:
        raise ValueError(f"Task {task!r} has no route for provider {provider!r}: {ROUTES[task]}")
    if not provider:
        routes = [r for r in routes if os.environ.get(PROVIDERS[r[0]][1])]
        if not routes:
            raise RuntimeError(f"No API key set for any provider of task {task!r}: {ROUTES[task]}")
    if evaluation or provider:
        routes = routes[:1]

    for i, (provider, model) in enumerate(routes):
        cache_provider = f"custom:{os.environ.get('REDSTRING_BASE_URL')}" if provider == "custom" else provider
        key = sha256(json.dumps([prompt_version, cache_provider, model, content_hash, params], sort_keys=True))
        path = cache_dir / f"{key}.json"
        if path.exists():
            return {**json.loads(path.read_text(encoding="utf-8")), "cached": True}
        if os.environ.get("REDSTRING_CACHE_ONLY") == "1":
            raise CacheMiss(f"{task} reply not cached ({provider} {model}, prompt {prompt_version}) and REDSTRING_CACHE_ONLY=1")
        if provider != "custom" and not os.environ.get(PROVIDERS[provider][1]):
            raise RuntimeError(f"No API key set for provider {provider!r} ({PROVIDERS[provider][1]})")
        start = time.perf_counter()
        try:
            resp = _client(provider).chat.completions.create(
                model=model, messages=messages, **_trace_kwargs(task, prompt_version, content_hash), **params)
            if not resp.choices:
                raise EmptyResponse(f"{provider} {model}: {resp}")
        except FAILOVER_ERRORS:
            if i == len(routes) - 1:
                raise
            continue
        out = {"text": resp.choices[0].message.content, "provider": provider, "model": model,
               "backend_model": getattr(resp, "model", None) or model,
               "served_by": getattr(resp, "provider", None),  # OpenRouter: the upstream provider that answered
               "latency_ms": round((time.perf_counter() - start) * 1000),  # incl. SDK retries
               "usage": resp.usage.model_dump() if resp.usage else None}
        if "tools" in params:  # tool calling: the calls are part of the reply (cached); calls without tools unchanged
            msg = resp.choices[0].message
            out["tool_calls"] = [{"id": c.id, "name": c.function.name, "arguments": c.function.arguments}
                                 for c in msg.tool_calls or []]
            out["finish_reason"] = resp.choices[0].finish_reason
        return _store(path, out)


def _store(path: Path, out: dict) -> dict:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")  # write-then-rename so a crash never leaves a half cache file
    tmp.write_text(json.dumps(out), encoding="utf-8")
    tmp.replace(path)
    return {**out, "cached": False}


def _complete_litellm(task, messages, prompt_version, content_hash, alias, params):
    backend = litellm_backend(alias)  # fails fast before any call; also isolates the cache from direct-Groq entries
    key = sha256(json.dumps([prompt_version, "litellm", alias, backend, content_hash, params], sort_keys=True))
    path = CACHE_DIR / f"{key}.json"
    if path.exists():
        return {**json.loads(path.read_text(encoding="utf-8")), "cached": True}
    if os.environ.get("REDSTRING_CACHE_ONLY") == "1":
        raise CacheMiss(f"{task} reply not cached (litellm {alias}) and REDSTRING_CACHE_ONLY=1")
    start = time.perf_counter()
    try:
        raw = _client("litellm").chat.completions.with_raw_response.create(
            model=alias, messages=messages, **_trace_kwargs(task, prompt_version, content_hash), **params)
    except openai.APIConnectionError:
        raise RuntimeError(f"LiteLLM proxy stopped responding. {START_LITELLM}") from None
    except openai.AuthenticationError:
        raise RuntimeError(f"LiteLLM rejected LITELLM_MASTER_KEY. {START_LITELLM}") from None
    resp = raw.parse()
    if not resp.choices:
        raise EmptyResponse(f"litellm {alias}: {resp}")
    # The proxy rewrites the body's model field to the alias; the deployment's real model is in x-litellm-model-name.
    out = {"text": resp.choices[0].message.content, "provider": "litellm", "model": alias,
           "backend_model": raw.headers.get("x-litellm-model-name") or resp.model, "response_model": resp.model,
           "deployment_id": raw.headers.get("x-litellm-model-id"),
           "attempted_fallbacks": int(raw.headers.get("x-litellm-attempted-fallbacks") or 0),
           "attempted_retries": int(raw.headers.get("x-litellm-attempted-retries") or 0),  # proxy-side retries
           "client_retries": raw.retries_taken,  # OpenAI SDK retries (429/5xx/connection) before this response
           "latency_ms": round((time.perf_counter() - start) * 1000),  # client wall time incl. SDK + proxy retries
           "usage": resp.usage.model_dump() if resp.usage else None}
    return _store(path, out)


if __name__ == "__main__":  # Phase 0 gate: one traced call, then the same call served from cache
    msgs = [{"role": "user", "content": "Reply with exactly: redstring ok"}]
    for _ in range(2):
        r = complete("answer", msgs, prompt_version="smoke-v1")
        print(r["provider"], r["model"], "cached" if r["cached"] else "live", repr(r["text"]), r["usage"])
    if _tracing():
        from langfuse import get_client
        get_client().flush()
