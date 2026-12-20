# Phase 6 Step C results: three-way agent test

Design: [docs/phase6_design.md](phase6_design.md) C.1–C.6 (criteria and decision rules fixed there, unchanged).
Status: in progress. This file is completed after the frozen-200 run.

## Fix pass (written 2026-12-20, before the rerun)

Tuning run v1 (`results/phase6_agent_tuning.json`, harness commit `85e5e2b`, prompt version `phase6-agent-v1`):
C0 40.7%, C1 74.3%, C2 77.3%. C1 and C2 returned 198 and 217 tool errors. **336 of the 415 are
`search(source="news")`**: the model read `source` as a category, not as a publisher, and lost about one search call
in four to an "Unknown source" error.

**The one fix pass:** the `search` tool description and its `source` field description now say that `source` is a
publisher name as passages show it (e.g. TechCrunch), never a category such as "news", and is left out unless the
question names a publisher. Nothing else changes: same system prompts, same label rules, same cap (6), same graph
tool descriptions. The change is the same for every condition that has the tool (C1 and C2 share the identical
`search` definition); C0 has no tools, and its prompt is unchanged. All three conditions rerun under prompt version
`phase6-agent-v2` on the same 567 questions. Not changed on purpose: null-question refusals (C1 25%, C2 20% vs C0 60%)
and graph-tool use (0.7% of C2 questions). Changing either needs a condition-specific prompt change or tuning on 40
null questions, and the design does not allow that.

The description change is also a product fix: any MCP client could make the same mistake.

## Provider change: W&B → Groq (owner's decision, 2026-12-20, written before any Groq call)

The fix-pass rerun on W&B stopped at about 3,280 of ~3,970 calls with `402 You exceeded your current quota`. On
the owner's word, **the fix-pass tuning run and the frozen 200 run fully on Groq**, same model `openai/gpt-oss-120b`,
same parameters (temperature 0, `reasoning_effort` low), same prompts, descriptions, cap and code. This deviates from
the design's "W&B for any evaluation".

- One provider per run still holds: every call of the fix-pass run and of the frozen run goes to Groq, no fallback.
  The partial W&B fix-pass calls are not used (the cache key includes the provider).
- Tuning run v1 (W&B) stays as the diagnosis record that motivated the fix; its numbers are not compared with the Groq
  runs as if they were the same setup.
- Same weights, different serving stack: Groq answers at temperature 0 will differ from W&B. Cross-provider
  references (the `ask` pipeline's 84.0% and the W&B closed-book baseline in C.5) are shown as W&B numbers, not as
  conditions.
- Cost at $0.15 / $0.60 per million input / output tokens: Groq's newest docs list that price (the same as W&B's);
  not confirmed against Groq's live pricing page.
- Probe first: one Groq call with the `search` tool (`results/phase6_probe_groq.json`).

## Provider change 2: Groq → Hugging Face router, host pinned (owner's decision, 2026-12-20, before any HF call)

Groq's rate limits gave about 9 calls a minute (tuning alone ~7 hours); the Groq run was stopped at about 100 calls and
is not used. On the owner's word, **the fix-pass tuning run and the frozen 200 run fully through the Hugging Face
router** (`https://router.huggingface.co/v1`, the `custom` provider), model **`openai/gpt-oss-120b:amazon-bedrock`** (first planned: `:cerebras`, see below): the
same model, with the host pinned to Amazon Bedrock so every call of a run goes to one host (the router would otherwise
pick a host per call). Same parameters, prompts, descriptions, cap and code as above.

**Spend cap: $5 in total for the Hugging Face calls (owner's hard cap).** The harness counts every new (uncached)
call at $0.40 / $0.80 per million input / output tokens, above the listed price of any host of this model, and stops
the run once the counted spend reaches the run's `--budget`. Budgets: probe (cents), tuning `--budget 3.4`, frozen
`--budget` = $5 minus everything counted before it. If the cap stops a run, the run is reported as incomplete and
nothing is extrapolated. Costs in the results tables are at the W&B list price ($0.15 / $0.60), so they stay
comparable; the counted cap spend is reported beside them.

**Host check before any evaluation call.** Cerebras returned tool calls, but with `tool_choice: "none"` (the call
after the cap) it wrote gpt-oss's built-in browser calls into the reply as text (`{"query": ..., "topn": 5}...`), which
the label parser cannot read. W&B and Groq answered that call cleanly. Tested the same call on nebius, amazon-bedrock
and deepinfra: all three answered cleanly. **Pinned host: amazon-bedrock** (listed $0.15 / $0.60, the W&B price;
probe: native tool call, `results/phase6_probe_custom.json`). Spend on probes and host checks: under $0.01.
