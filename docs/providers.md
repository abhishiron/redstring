# LLM providers

This page covers which LLM endpoints Redstring can use and the environment variables that choose them. Back to the
[README](../README.md).

Any OpenAI-compatible chat endpoint. Keys come from environment variables only: there is no `--api-key` flag, and
keys are never written to the index, the cache or logs.

| provider | set | default model |
|---|---|---|
| W&B Inference | `WANDB_API_KEY`, `WANDB_PROJECT=<team>/<project>` | `openai/gpt-oss-120b` |
| Groq | `GROQ_API_KEY` | `openai/gpt-oss-120b` |
| OpenRouter | `OPENROUTER_API_KEY` | `openai/gpt-oss-120b` |
| any endpoint (vLLM, Ollama, LiteLLM, ...) | `REDSTRING_BASE_URL`, `REDSTRING_MODEL`, `REDSTRING_API_KEY` if it needs one | — |

With several keys set, the first in the table is used; `REDSTRING_PROVIDER` / `--provider` and `REDSTRING_MODEL` /
`--model` choose. One run uses one provider: Redstring never switches to another provider on errors.

Other `REDSTRING_*` variables mentioned in these docs: `REDSTRING_TRACING=1` (optional Langfuse tracing, see Privacy
in the [README](../README.md#privacy)) and `REDSTRING_CACHE_ONLY=1` (research runs, see [dev.md](dev.md)).
