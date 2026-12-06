import json
from types import SimpleNamespace

import pytest

from redstring import llm

MSGS = [{"role": "user", "content": "hi"}]
KEY = "sk-LEAKCHECK-7f3a9"
ALL_KEYS = ("WANDB_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY", "REDSTRING_API_KEY", "REDSTRING_BASE_URL",
            "REDSTRING_PROVIDER", "REDSTRING_MODEL", "REDSTRING_CACHE_ONLY", "REDSTRING_TRACING")


class Recorder:
    def __init__(self):
        self.calls = []

    def client(self, provider):
        def create(model, messages, **kw):
            self.calls.append((provider, model, kw))
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="ok"))],
                                   usage=None, model=model)
        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))


@pytest.fixture
def env(monkeypatch, tmp_path):
    for k in ALL_KEYS:
        monkeypatch.delenv(k, raising=False)
    rec = Recorder()
    monkeypatch.setattr(llm, "_client", rec.client)
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path / "cache")
    return rec


def test_resolve_order(env, monkeypatch):
    with pytest.raises(RuntimeError, match="No LLM provider configured"):
        llm.resolve()
    monkeypatch.setenv("OPENROUTER_API_KEY", "k")
    monkeypatch.setenv("GROQ_API_KEY", "k")
    assert llm.resolve() == ("groq", "openai/gpt-oss-120b")  # W&B, Groq, OpenRouter in that order
    monkeypatch.setenv("REDSTRING_PROVIDER", "openrouter")
    monkeypatch.setenv("REDSTRING_MODEL", "x/y")
    assert llm.resolve() == ("openrouter", "x/y")
    assert llm.resolve("wandb", "m") == ("wandb", "m")  # arguments win
    with pytest.raises(ValueError, match="Unknown provider"):
        llm.resolve("litellm")


def test_custom_endpoint_needs_url_and_model(env, monkeypatch):
    monkeypatch.setenv("REDSTRING_BASE_URL", "http://localhost:8000/v1")
    with pytest.raises(RuntimeError, match="REDSTRING_MODEL"):
        llm.resolve()
    monkeypatch.setenv("REDSTRING_MODEL", "local-model")
    assert llm.resolve() == ("custom", "local-model")
    r = llm.complete("answer", MSGS, prompt_version="v", provider="custom", model="local-model")
    assert (r["provider"], r["model"]) == ("custom", "local-model")
    monkeypatch.setenv("REDSTRING_BASE_URL", "http://other:9000/v1")  # other endpoint, same model: own cache entry
    assert not llm.complete("answer", MSGS, prompt_version="v", provider="custom", model="local-model")["cached"]


def test_explicit_route_keeps_the_phase3_cache_key(env, monkeypatch, tmp_path):
    monkeypatch.setenv("WANDB_API_KEY", "k")
    llm.complete("answer", MSGS, prompt_version="v", provider="wandb", model="openai/gpt-oss-120b",
                 reasoning_effort="low", temperature=0)
    key = llm.sha256(json.dumps(["v", "wandb", "openai/gpt-oss-120b", llm.sha256(json.dumps(MSGS, sort_keys=True)),
                                 {"reasoning_effort": "low", "temperature": 0}], sort_keys=True))
    assert (tmp_path / "cache" / f"{key}.json").exists()


def test_no_trace_arguments_unless_tracing(env, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "k")
    llm.complete("answer", MSGS, prompt_version="v", provider="groq", model="m", temperature=0)
    assert env.calls[-1][2] == {"temperature": 0}  # no name= / metadata= for plain endpoints


def test_cache_only_never_calls_and_cached_replies_need_no_key(env, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "k")
    llm.complete("answer", MSGS, prompt_version="v", provider="groq", model="m")
    monkeypatch.delenv("GROQ_API_KEY")
    monkeypatch.setenv("REDSTRING_CACHE_ONLY", "1")
    assert llm.complete("answer", MSGS, prompt_version="v", provider="groq", model="m")["cached"]
    with pytest.raises(llm.CacheMiss):
        llm.complete("answer", MSGS, prompt_version="other", provider="groq", model="m")
    assert len(env.calls) == 1
    monkeypatch.delenv("REDSTRING_CACHE_ONLY")
    with pytest.raises(RuntimeError, match="No API key set for provider 'groq'"):
        llm.complete("answer", MSGS, prompt_version="other", provider="groq", model="m")


def test_real_client_gets_the_key_from_env_only(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", KEY)
    monkeypatch.delenv("REDSTRING_TRACING", raising=False)
    c = llm._client("groq")
    assert c.api_key == KEY and type(c).__module__.startswith("openai")  # plain OpenAI client, no Langfuse
    monkeypatch.delenv("GROQ_API_KEY")
    with pytest.raises(RuntimeError, match="No API key: set GROQ_API_KEY"):
        llm._client("groq")


def test_key_is_never_written_to_cache(env, monkeypatch, tmp_path):
    monkeypatch.setenv("WANDB_API_KEY", KEY)
    monkeypatch.setenv("WANDB_PROJECT", "team/p")
    llm.complete("answer", MSGS, prompt_version="v", provider="wandb", model="m", cache_dir=tmp_path / "c")
    files = list((tmp_path / "c").glob("*"))
    assert files and all(KEY.encode() not in f.read_bytes() for f in files)
