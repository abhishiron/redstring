"""LiteLLM provider against a fake OpenAI-compatible proxy on localhost. No real API calls."""
import json
import re
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
import yaml

from redstring import llm
from research import evaluate

MSGS = [{"role": "user", "content": "hi"}]
KEY = "sk-test"


class FakeProxy(BaseHTTPRequestHandler):
    aliases = {"redstring-main": "groq/openai/gpt-oss-120b", "redstring-other": "groq/openai/gpt-oss-20b"}
    requests: list = []

    def _send(self, code, body, headers=()):
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def _authorized(self):
        if self.headers.get("Authorization") != f"Bearer {KEY}":
            self._send(401, {"error": {"message": "Authentication Error", "type": "auth_error", "code": "401"}})
            return False
        return True

    def do_GET(self):
        if self._authorized():
            self._send(200, {"data": [{"model_name": a, "litellm_params": {"model": m}, "model_info": {"id": f"{a}-1"}}
                                      for a, m in self.aliases.items()]})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if not self._authorized():
            return
        type(self).requests.append(body)
        # like the real proxy: body model = alias, deployment model in x-litellm-model-name
        self._send(200, {"id": "x", "object": "chat.completion", "created": 0, "model": body["model"],
                         "choices": [{"index": 0, "finish_reason": "stop",
                                      "message": {"role": "assistant", "content": f"via {body['model']}"}}],
                         "usage": {"prompt_tokens": 11, "completion_tokens": 3, "total_tokens": 14}},
                   headers=[("x-litellm-model-id", f"{body['model']}-1"), ("x-litellm-attempted-fallbacks", "0"),
                            ("x-litellm-attempted-retries", "2"),
                            ("x-litellm-model-name", self.aliases[body["model"]])])

    def log_message(self, *a):
        pass


@pytest.fixture
def proxy(tmp_path, monkeypatch):
    FakeProxy.requests = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeProxy)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setitem(llm.PROVIDERS, "litellm", (f"http://127.0.0.1:{server.server_port}", "LITELLM_MASTER_KEY"))
    monkeypatch.setenv("LITELLM_MASTER_KEY", KEY)
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path)
    for var in ("REDSTRING_EVAL", "REDSTRING_PROVIDER", "LANGFUSE_SECRET_KEY", "LANGFUSE_PUBLIC_KEY"):
        monkeypatch.delenv(var, raising=False)
    llm.litellm_backend.cache_clear()
    yield FakeProxy
    llm.litellm_backend.cache_clear()
    server.shutdown()


def test_success_records_alias_backend_deployment_and_tokens(proxy):
    r = llm.complete("answer", MSGS, prompt_version="v1", provider="litellm")
    assert (r["text"], r["provider"], r["model"], r["cached"]) == ("via redstring-main", "litellm", "redstring-main", False)
    assert (r["backend_model"], r["response_model"], r["deployment_id"], r["attempted_fallbacks"]) == (
        "groq/openai/gpt-oss-120b", "redstring-main", "redstring-main-1", 0)
    assert (r["attempted_retries"], r["client_retries"]) == (2, 0) and r["latency_ms"] >= 0
    assert (r["usage"]["prompt_tokens"], r["usage"]["completion_tokens"], r["usage"]["total_tokens"]) == (11, 3, 14)
    assert proxy.requests[0]["model"] == "redstring-main"


def test_env_selects_litellm_and_model_selects_alias(proxy, monkeypatch):
    monkeypatch.setenv("REDSTRING_PROVIDER", "litellm")
    r = llm.complete("answer", MSGS, prompt_version="v1", model="redstring-other")
    assert (r["provider"], r["model"], proxy.requests[-1]["model"]) == ("litellm", "redstring-other", "redstring-other")


def test_unknown_alias_fails_fast(proxy):
    with pytest.raises(RuntimeError, match="does not serve alias 'nope'.*Start LiteLLM: scripts/start_litellm.ps1"):
        llm.complete("answer", MSGS, prompt_version="v1", provider="litellm", model="nope")
    assert proxy.requests == []


def test_unreachable_proxy_fails_fast(proxy, monkeypatch):
    with socket.socket() as s:  # a port nothing listens on
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    monkeypatch.setitem(llm.PROVIDERS, "litellm", (f"http://127.0.0.1:{port}", "LITELLM_MASTER_KEY"))
    with pytest.raises(RuntimeError, match="not reachable.*Start LiteLLM: scripts/start_litellm.ps1"):
        llm.complete("answer", MSGS, prompt_version="v1", provider="litellm")


def test_wrong_or_missing_master_key_fails_without_leaking_it(proxy, monkeypatch):
    monkeypatch.setenv("LITELLM_MASTER_KEY", "sk-wrong-secret")
    with pytest.raises(RuntimeError, match="rejected LITELLM_MASTER_KEY") as e:
        llm.complete("answer", MSGS, prompt_version="v1", provider="litellm")
    assert "sk-wrong-secret" not in str(e.value)
    monkeypatch.delenv("LITELLM_MASTER_KEY")
    llm.litellm_backend.cache_clear()
    with pytest.raises(RuntimeError, match="LITELLM_MASTER_KEY is not set"):
        llm.complete("answer", MSGS, prompt_version="v1", provider="litellm")


def test_no_fallback_to_direct_providers(proxy, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "k")
    monkeypatch.setattr(llm, "_client", lambda p: pytest.fail(f"direct provider {p} called"))
    monkeypatch.setitem(llm.PROVIDERS, "litellm", ("http://127.0.0.1:1", "LITELLM_MASTER_KEY"))
    with pytest.raises(RuntimeError, match="Start LiteLLM"):
        llm.complete("answer", MSGS, prompt_version="v1", provider="litellm")


def test_cache_is_isolated_from_groq_and_per_backend(proxy, monkeypatch, tmp_path):
    from test_llm import FakeClient  # pytest rootdir-relative import (tests/ has no __init__)
    log = []
    real_client = llm._client
    monkeypatch.setattr(llm, "_client", lambda p: real_client(p) if p == "litellm" else FakeClient(p, log))
    monkeypatch.setenv("GROQ_API_KEY", "k")
    g = llm.complete("answer", MSGS, prompt_version="v1", provider="groq")
    a = llm.complete("answer", MSGS, prompt_version="v1", provider="litellm")
    b = llm.complete("answer", MSGS, prompt_version="v1", provider="litellm")
    assert (g["provider"], a["provider"], a["cached"], b["cached"]) == ("groq", "litellm", False, True)
    assert b["backend_model"] == "groq/openai/gpt-oss-120b" and len(proxy.requests) == 1
    monkeypatch.setattr(proxy, "aliases", {**proxy.aliases, "redstring-main": "groq/openai/gpt-oss-20b"})  # remapped
    llm.litellm_backend.cache_clear()
    assert llm.complete("answer", MSGS, prompt_version="v1", provider="litellm")["cached"] is False
    assert len(list(tmp_path.glob("*.json"))) == 3


def test_mixed_backend_models_abort_the_run(monkeypatch):
    backends = iter(["openai/gpt-oss-120b", "openai/gpt-oss-120b", "openai/gpt-oss-20b"])
    monkeypatch.setattr(evaluate, "complete", lambda *a, **kw: {
        "text": "Yes", "provider": "litellm", "model": "redstring-main", "backend_model": next(backends),
        "deployment_id": "groq-key-1", "usage": {"prompt_tokens": 5, "completion_tokens": 1, "total_tokens": 6}})
    qs = [{"query": f"q{i}", "question_type": "comparison_query", "answer": "Yes"} for i in range(3)]
    with pytest.raises(RuntimeError, match="Backend model changed mid-run"):
        evaluate.run("closed_book", "litellm", [0, 1, 2], qs, model="redstring-main")


def test_run_rows_record_backend_and_tokens(proxy):
    qs = [{"query": "q", "question_type": "comparison_query", "answer": "Yes"}]
    [row] = evaluate.run("closed_book", "litellm", [0], qs, model="redstring-main")
    assert {k: row[k] for k in ("provider", "model", "backend_model", "deployment_id", "prompt_tokens",
                                "completion_tokens", "tokens")} == {
        "provider": "litellm", "model": "redstring-main", "backend_model": "groq/openai/gpt-oss-120b",
        "deployment_id": "redstring-main-1", "prompt_tokens": 11, "completion_tokens": 3, "tokens": 14}


def test_config_one_alias_groq_only_env_keys_and_router_settings():
    text = (Path(__file__).parents[1] / "litellm.config.yaml").read_text(encoding="utf-8")
    cfg = yaml.safe_load(text)
    deps = cfg["model_list"]
    assert {d["model_name"] for d in deps} == {"redstring-main"}
    assert {d["litellm_params"]["model"] for d in deps} == {"groq/openai/gpt-oss-120b"}
    keys = [d["litellm_params"]["api_key"] for d in deps]
    assert all(re.fullmatch(r"os\.environ/GROQ_API_KEY\w*", k) for k in keys) and len(set(keys)) == len(keys)
    assert len({d["model_info"]["id"] for d in deps}) == len(deps)  # distinct deployment ids for x-litellm-model-id
    assert all(d["litellm_params"]["rpm"] <= 30 and d["litellm_params"]["tpm"] <= 8000 for d in deps)
    assert not re.search(r"gsk_|sk-or-", text)  # no literal Groq/OpenRouter keys
    rs = cfg["router_settings"]
    # routing strategies valid in LiteLLM 1.112.0 (litellm/types/litellm_params.py RoutingStrategyName)
    assert rs["routing_strategy"] in {"simple-shuffle", "least-busy", "usage-based-routing", "latency-based-routing",
                                      "cost-based-routing", "usage-based-routing-v2", "lar1"}
    assert (rs["num_retries"], rs["retry_after"]) == (3, 30) and "fallbacks" not in rs
    assert cfg["litellm_settings"] == {"drop_params": True, "cache": False}
    assert cfg["general_settings"]["master_key"] == "os.environ/LITELLM_MASTER_KEY"
