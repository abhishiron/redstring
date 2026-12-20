from types import SimpleNamespace

import httpx
import openai
import pytest

from redstring import llm

MSGS = [{"role": "user", "content": "hi"}]


class FakeClient:
    def __init__(self, provider, log, fail=()):
        self.provider, self.log, self.fail = provider, log, fail
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, model, messages, **kw):
        self.log.append((self.provider, model))
        if self.provider in self.fail:
            raise openai.RateLimitError("429", response=httpx.Response(429, request=httpx.Request("POST", "x")), body=None)
        msg = SimpleNamespace(content=f"from {self.provider}")
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)], usage=None)


@pytest.fixture
def calls(tmp_path, monkeypatch):
    class Log(list):
        fail = ()  # providers that raise 429

    log = Log()
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path)
    monkeypatch.setenv("GROQ_API_KEY", "k")
    monkeypatch.setenv("OPENROUTER_API_KEY", "k")
    monkeypatch.delenv("REDSTRING_EVAL", raising=False)
    monkeypatch.setattr(llm, "_client", lambda p: FakeClient(p, log, fail=log.fail))
    return log


def test_second_call_is_cached(calls):
    a = llm.complete("answer", MSGS, prompt_version="v1")
    b = llm.complete("answer", MSGS, prompt_version="v1")
    assert (a["cached"], b["cached"], b["text"]) == (False, True, "from groq")
    assert len(calls) == 1


def test_cache_key_includes_prompt_version_and_chunk_hash(calls):
    llm.complete("answer", MSGS, prompt_version="v1", chunk_hash="c1")
    llm.complete("answer", MSGS, prompt_version="v2", chunk_hash="c1")
    llm.complete("answer", MSGS, prompt_version="v1", chunk_hash="c2")
    assert len(calls) == 3


def test_failover_on_rate_limit(calls):
    calls.fail = ("groq",)
    r = llm.complete("answer", MSGS, prompt_version="v1")
    assert r["provider"] == "openrouter"
    assert [p for p, _ in calls] == ["groq", "openrouter"]


def test_empty_choices_fail_over_and_are_not_cached(calls, monkeypatch, tmp_path):
    empty = SimpleNamespace(choices=None, usage=None)
    real = FakeClient.create
    monkeypatch.setattr(FakeClient, "create",
                        lambda self, model, messages, **kw: empty if self.provider == "groq" else real(self, model, messages))
    assert llm.complete("answer", MSGS, prompt_version="v1")["provider"] == "openrouter"
    assert len(list(tmp_path.iterdir())) == 1  # only the good openrouter reply


def test_pinned_provider_never_fails_over(calls):
    calls.fail = ("groq",)
    with pytest.raises(openai.RateLimitError):
        llm.complete("answer", MSGS, prompt_version="v1", provider="groq")
    assert [p for p, _ in calls] == ["groq"]  # openrouter key exists, still not used


def test_pinned_provider_uses_its_own_model_and_cache_is_per_provider(calls, monkeypatch):
    a = llm.complete("answer", MSGS, prompt_version="v1", provider="openrouter")
    b = llm.complete("answer", MSGS, prompt_version="v1", provider="groq")
    assert (a["provider"], a["model"], a["cached"]) == ("openrouter", llm.ROUTES["answer"][1][1], False)
    assert (b["provider"], b["cached"]) == ("groq", False)


def test_pinned_provider_via_env_and_errors(calls, monkeypatch):
    monkeypatch.setenv("REDSTRING_PROVIDER", "openrouter")
    assert llm.complete("answer", MSGS, prompt_version="v1")["provider"] == "openrouter"
    with pytest.raises(ValueError, match="no route"):
        llm.complete("answer", MSGS, prompt_version="v1", provider="nope")
    monkeypatch.delenv("GROQ_API_KEY")
    with pytest.raises(RuntimeError, match="No API key"):
        llm.complete("answer", MSGS, prompt_version="v1", provider="groq")


def test_no_failover_during_evaluation(calls):
    calls.fail = ("groq",)
    with pytest.raises(openai.RateLimitError):
        llm.complete("answer", MSGS, prompt_version="v1", evaluation=True)
    assert [p for p, _ in calls] == ["groq"]


def test_missing_keys_raise(calls, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY")
    monkeypatch.delenv("OPENROUTER_API_KEY")
    with pytest.raises(RuntimeError, match="No API key"):
        llm.complete("answer", MSGS, prompt_version="v1")


def test_wandb_only_when_pinned(calls, monkeypatch):
    monkeypatch.setenv("WANDB_API_KEY", "k")
    calls.fail = ("groq", "openrouter")
    with pytest.raises(openai.RateLimitError):  # paid provider is never unpinned failover
        llm.complete("answer", MSGS, prompt_version="v1")
    assert "wandb" not in [p for p, _ in calls]
    calls.fail = ()
    r = llm.complete("extract_small", MSGS, prompt_version="v1", provider="wandb")
    assert (r["provider"], r["model"]) == ("wandb", "openai/gpt-oss-20b")


def test_wandb_client_needs_project(monkeypatch):
    monkeypatch.setenv("WANDB_API_KEY", "k")
    monkeypatch.delenv("WANDB_PROJECT", raising=False)
    with pytest.raises(RuntimeError, match="WANDB_PROJECT"):
        llm._client("wandb")
    monkeypatch.setenv("WANDB_PROJECT", "team/redstring")
    assert llm._client("wandb").project == "team/redstring"


def test_tool_calls_are_returned_and_cached(calls, monkeypatch, tmp_path):
    def create(model, messages, **kw):
        calls.append(kw)
        fn = SimpleNamespace(name="search", arguments='{"query": "x"}')
        msg = SimpleNamespace(content=None, tool_calls=[SimpleNamespace(id="call_1", function=fn)])
        return SimpleNamespace(choices=[SimpleNamespace(message=msg, finish_reason="tool_calls")], usage=None)
    monkeypatch.setattr(llm, "_client", lambda p: SimpleNamespace(chat=SimpleNamespace(
        completions=SimpleNamespace(create=create))))
    tools = [{"type": "function", "function": {"name": "search", "parameters": {"type": "object"}}}]
    a = llm.complete("answer", MSGS, prompt_version="v1", provider="groq", model="m", tools=tools)
    b = llm.complete("answer", MSGS, prompt_version="v1", provider="groq", model="m", tools=tools)
    assert a["tool_calls"] == b["tool_calls"] == [{"id": "call_1", "name": "search", "arguments": '{"query": "x"}'}]
    assert (a["cached"], b["cached"], a["finish_reason"], len(calls)) == (False, True, "tool_calls", 1)
    assert calls[0]["tools"] == tools


def test_calls_without_tools_keep_the_cache_key_and_reply_shape(calls, tmp_path):
    out = llm.complete("answer", MSGS, prompt_version="v1", provider="groq", model="m", temperature=0)
    key = llm.sha256(llm.json.dumps(["v1", "groq", "m", llm.sha256(llm.json.dumps(MSGS, sort_keys=True)),
                                     {"temperature": 0}], sort_keys=True))
    assert (tmp_path / f"{key}.json").exists()
    assert "tool_calls" not in out and "finish_reason" not in out
