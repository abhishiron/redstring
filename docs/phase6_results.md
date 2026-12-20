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
