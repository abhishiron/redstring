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

Set a key in the terminal you run Redstring from. It lasts only until that window is closed:

```bash
export GROQ_API_KEY=your-key             # macOS / Linux
```

```powershell
$env:GROQ_API_KEY = "your-key"           # Windows PowerShell
```

To keep it for every new terminal: on Windows run `setx GROQ_API_KEY "your-key"`, then open a new terminal (`setx`
does not change the window it runs in). On macOS / Linux, add the `export` line to `~/.zshrc` or `~/.bashrc`. The key
is then stored in plain text in your user environment or that file.

With several keys set, the first in the table is used; `REDSTRING_PROVIDER` / `--provider` and `REDSTRING_MODEL` /
`--model` choose. One run uses one provider: Redstring never switches to another provider on errors.

Other `REDSTRING_*` variables mentioned in these docs: `REDSTRING_TRACING=1` (optional Langfuse tracing, see Privacy
in the [README](../README.md#privacy)) and `REDSTRING_CACHE_ONLY=1` (research runs, see [dev.md](dev.md)).
