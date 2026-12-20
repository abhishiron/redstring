# Phase 6 Step C results: three-way agent test

Design: [docs/phase6_design.md](phase6_design.md) C.1–C.6 (criteria and decision rules fixed there, unchanged).
Status: **done 2026-12-20.** Frozen 200 run once at commit `fe31129`; C.6 outcome **"otherwise"**: graph tools ship as
exploration tools; no measured answer benefit on MultiHop-RAG.

## Summary

| frozen 200 (50 per type), gpt-oss-120b via HF / amazon-bedrock | C0 no tools | C1 search | C2 search + graph | *reference: `ask` v0.1* |
|---|---|---|---|---|
| accuracy (95% bootstrap CI) | 52.0% (45.0–59.0) | 68.0% (61.5–74.5) | 71.5% (65.5–77.5) | *85.0%* |
| comparison / inference / temporal / null | 24 / 86 / 38 / 60 | 60 / 94 / 66 / 52 | 70 / 96 / 78 / 42 | *74 / 98 / 82 / 86* |
| false refusals (of 150 answerable) | 65 (43.3%) | 12 (8.0%) | 7 (4.7%) | *3 (2.0%)* |
| tokens per question, mean / median | 277 / 266 | 5,370 / 5,096 | 7,693 / 6,726 | *2 LLM calls* |
| tool calls per question; share at the 6-call cap | – | 1.72; 0% | 1.68; 2.5% | *–* |
| tool choice | – | search 100% | search 100%; **graph tools on 0 of 200 questions** | *–* |
| malformed tool calls / tool errors / label parse failures | 0 / 0 / 0 | 2 / 42 / 0 | 8 / 31 / 2 | *– / – / 0* |
| cost at list price ($0.15 / $0.60 per M) | $0.014 | $0.176 | $0.247 | *$0.111* |

**Same-provider reference run, outside the C.6 rule (report only, no decision attached):** the `ask` pipeline
(profile v0.1, label mode, frozen decompose prompt v2, words-v1 index of `data/multihop_md`), run on the frozen 200
after the C.6 decision with the same provider and host as C0–C2: Hugging Face router, `custom` provider,
`openai/gpt-oss-120b:amazon-bedrock`, temperature 0 (`results/phase5/label_ask_v0.1_hf_bedrock.json`, run at commit
`149c5cb` + the `--provider/--model` option of `research.phase5_bench label`; $0.12 real). **85.0%** (W&B, cached:
84.0%). Paired with C1 on the same 200 questions: `ask` only correct 42, C1 only correct 8, exact McNemar
p = 1.2e-6.

Other reference (W&B, not the same setup): Phase 1 closed-book 50.5% (22 / 90 / 30 / 60).

- **C2 vs C1:** +3.5 points; McNemar exact p = 0.32 (C1-only correct 22, C2-only correct 15); false refusals −3.3
  points. **C1 vs C0:** +16.0 points, p = 6e-5.
- **C.6 decision: "otherwise"** (the "help" rule needs p < 0.05; the "hurt" rule needs C1 ahead). Graph tools stay in
  the server as exploration tools (facts with evidence spans); README: "no measured answer benefit on MultiHop-RAG".
- **Power caveat (fixed in C.6):** with 200 paired questions only differences of roughly 8+ points are reliably
  detectable; this is "no difference shown", not equivalence.
- **The +3.5 points cannot come from graph-tool results: the C2 agent never called a graph tool on the frozen 200**
  (1 call in 567 tuning questions on this host). C2 differs from C1 in its prompt (one extra system line, three more
  tool definitions, +43% prompt tokens), and that alone moves temperature-0 answers. So this test measured "graph
  tools offered", not "graph tools used".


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

## Runs

| run | provider / host | commit | prompt version | C0 | C1 | C2 | cost |
|---|---|---|---|---|---|---|---|
| tuning v1 (567) | W&B | `85e5e2b` | v1 | 40.7% | 74.3% | 77.3% | $1.30 list |
| fix-pass tuning (W&B) | W&B | `a4a9786` | v2 | stopped at ~83% by `402 quota`; not used | | | |
| fix-pass tuning (Groq) | Groq | `a099a7e` | v2 | stopped at ~100 calls (rate limits); not used | | | |
| **fix-pass tuning (567)** | HF / amazon-bedrock | `c03545a` | v2 | 45.7% | 70.4% | 73.2% | $1.07 real |
| **frozen 200, once** | HF / amazon-bedrock | `fe31129` | v2 | 52.0% | 68.0% | 71.5% | $0.44 real |

Hugging Face spend: about $1.52 real for Step C (router-reported per call), $3.79 counted against the owner's $5 cap
(counted at $0.40 / $0.80 per M, high on purpose); the cap never stopped a run. Plus $0.12 for the `ask` reference
run: about $1.64 in all.

Fix-pass tuning detail (HF): false refusals C0 230/527 (43.6%), C1 54 (10.2%), C2 42 (8.0%); null accuracy 57.5 /
27.5 / 32.5%; tool errors C1 41 + 6 malformed, C2 32 + 13 malformed (the `source="news"` errors: 336 in v1 → 0);
graph-tool use 1 of 567 C2 questions; tokens per question 279 / 4,821 / 6,358. McNemar C2 vs C1 p = 0.13.

Files: `results/phase6_agent_tuning.json` (v1, W&B), `results/phase6_agent_tuning_fix_hf.json`,
`results/phase6_agent_frozen200.json` (with the C.6 decision), `results/phase6_probe*.json` (W&B, Groq, HF probes),
`results/phase6_agent_tuning_projection.json` (40-question cost projection). Harness: `research/phase6_agent.py`.

## Tool-call probe (C.4)

W&B `openai/gpt-oss-120b`: native tool calling works (`finish_reason: tool_calls`, valid JSON arguments). Native
tool calling was used throughout; the JSON-action fallback was not needed. Groq and HF / amazon-bedrock: same.
HF / Cerebras: tool calls work, but `tool_choice: "none"` leaks the model's built-in browser calls into the reply
(host not used).

## Against the expected outcome (C.5, written before any run)

| expected | observed (frozen 200) | |
|---|---|---|
| C0 ≈ closed-book ~50%; inference high (~90%), comparison/temporal low (20–30%); many false refusals | 52%; inference 86%, comparison 24%, temporal 38%; 43% false refusals | as expected (temporal a little higher) |
| C1 well above C0 (+20 or more), 75–85%, a little below `ask` | +16 points, 68%; 17 points below `ask` on the same host (85.0%, p = 1.2e-6) | **lower than expected**; the agent's own searches (1.7 per question) do worse than the tuned decomposition |
| C2 vs C1 within ±3 points, not significant | +3.5, p = 0.32 | not significant, as expected; just outside the ±3 band |
| graph tools on a minority (< 30%) of questions, mostly comparison/inference | **0%** | **far below expected**: with search available the agent never chose them |
| more tokens (+10–30%) and more tool calls in C2 | +43% tokens; tool calls 1.68 vs 1.72 | more tokens than expected (the tool definitions); no extra calls |
| possible small temporal loss in C2 | temporal 78% vs 66% (C1) | not seen |
| (not predicted) null accuracy | C0 60%, C1 52%, C2 42% | see "Observed: tools reduce null accuracy" |

## Observed: tools reduce null accuracy (a result, not a decision)

On the 50 null questions of the frozen 200 (gold "Insufficient information."), accuracy falls as tools are added:
**C0 60% → C1 52% → C2 42%**. With passages in hand the agent answers instead of refusing; C2 also has the fewest
false refusals on answerable questions (4.7%), so the same shift shows on both sides. The `ask` pipeline on the same
host refuses correctly on 86% of them. n = 50 per condition (one point = 2 questions); not tested for
significance, and no decision depends on it. On the tuning set the order was different (C0 57.5%, C1 27.5%, C2
32.5%, 40 null questions): both agents with search stay well below C0, the order of C1 and C2 is not stable.

## Limits

- One benchmark (news, 609 articles), one model, one host for the tuning and frozen runs. The design's W&B provider
  was replaced by Hugging Face / amazon-bedrock after the W&B quota ran out (owner's decision, recorded above before
  any call); W&B reference rows are not the same setup.
- n = 200 paired questions: only differences of about 8+ points are reliably detectable.
- Graph tools were offered but not used, so their content was not tested by this experiment. Whether a prompt that
  pushes the agent to use them helps is a different experiment (a C2-only prompt change, which C.4 did not allow).
- Test split and Round 4: not touched.
