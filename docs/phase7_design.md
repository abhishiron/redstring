# Phase 7 design: final evaluation on the held-out MultiHop-RAG test split

Status: **approved 2026-12-20, with the owner's answers and three changes (section 14), applied here before the freeze.**
No test-split question has been loaded, read or run before the freeze (section 11).
Round 4 (sealed set) is not used in Phase 7 and is never accessed.

Read before writing: README.md, [phase1_baseline.md](phase1_baseline.md), [phase3_retrieval.md](phase3_retrieval.md),
[phase4_package_design.md](phase4_package_design.md), [phase5_summary.md](phase5_summary.md),
[phase6_results.md](phase6_results.md), [backlog.md](backlog.md), `data/splits/multihop_rag.json`. The original project
plan (with "break-even point", the Streamlit demo and the optional baselines) is not in this repository; items 9 and 10
below follow the owner's Phase 7 brief.

## 0. The test split (from metadata only)

`data/splits/multihop_rag.json` holds `seed` 0, `dev_fraction` 0.3, `source_sha256` (pinned by `tests/test_data.py`),
767 dev indices and **1,789 test indices** into `MultiHopRAG.json`. It stores indices only, no types and no text.

Type counts were derived without opening any test record. `research.data.make_split` stratifies by type and puts
`round(0.3 × n)` of each type in dev. Dev counts (dev records, which Phases 1–6 used): comparison 257, inference
245, temporal 175, null 90. The upstream totals (MultiHop-RAG dataset card: 2,556 queries) are 856 / 816 / 583 / 301,
and `round(0.3 × n)` of each gives exactly 257 / 245 / 175 / 90. So the test split is:

| type | test n | share | dev n |
|---|---:|---:|---:|
| comparison | 599 | 33.5% | 257 |
| inference | 571 | 31.9% | 245 |
| temporal | 408 | 22.8% | 175 |
| null | 211 | 11.8% | 90 |
| **all** | **1,789** | | 767 |

Answerable (non-null) test questions: 1,578. The runner asserts these four counts when it loads the split (section 11);
a mismatch stops the run before any call.

**The mix is not balanced.** The dev 200 had 50 per type, so its "all" is an equal-weight mean. The test "all" uses the
natural mix above (more comparison, fewer null). Phase 7 reports both: **overall** (natural mix, the test headline) and
**type average** (mean of the four type accuracies). **Every comparison with dev results uses the type average only.**
The natural-mix overall number stands on its own as the test headline and is never shown side by side with a dev
number (such as the dev 84.0%) as if it were the same measure.

## 1. Systems

Main table:

| row | system | what it is (all in label mode, `baseline-v2` answer prompt, 2,000-token context where there is one) |
|---|---|---|
| CB | closed-book | question only, `baseline-v2-closed_book` prompt (`research.evaluate.answer("closed_book", ...)`) |
| VEC | plain vector RAG | k = 12 chunks, 100-word windows, `bge-small-en-v1.5`, packed to 2,000 tokens (`o200k_base`); Phase 1 `vector-2000` (`research.evaluate.answer("vector", ...)`) |
| ASK | Redstring `ask`, v0.1 default | `Redstring("data/multihop_md").ask(q, style="label", decompose_prompt="v2", profile="v0.1")`, words-v1 index; the Phase 3 selected system through the public package (as in `research.phase5_bench label`) |

Secondary rows:

| row | system | |
|---|---|---|
| V02 | `ask`, profile v0.2 | same call with `profile="v0.2"` (in label mode: by-document context order, recency boost 0.05; the decompose prompt stays v2) |
| C1 | Step C search agent | `research.phase6_agent` condition C1, prompt version `phase6-agent-v2`, search tool only, 6-call cap |
| ORC | oracle evidence | section 5 (answerable questions only) |

**C2 is left out.** In Step C the C2 agent was offered the graph tools and called one on 0 of 200 frozen questions (1
of 567 tuning). On MultiHop-RAG C2 is C1 with a longer prompt; it measures "graph tools offered", not "graph tools
used", and adds ~45% tokens to the bill. C0 is also left out: closed-book (CB) covers it with the Phase 1 prompt.

## 2. Provider and host

**Every row, every run: Hugging Face router, `custom` provider, `REDSTRING_BASE_URL=https://router.huggingface.co/v1`,
model `openai/gpt-oss-120b:amazon-bedrock`** (host pinned by the suffix), temperature 0, `reasoning_effort="low"`, no
other parameters, no fallback route.

Why this one:

- It is the host of the most recent same-host dev numbers: `ask` v0.1 85.0% and C1 68.0% on the frozen dev 200
  (`results/phase5/label_ask_v0.1_hf_bedrock.json`, `results/phase6_agent_frozen200.json`), so the hypotheses in
  section 8 rest on the same serving stack.
- It answers tool calls natively and handles `tool_choice: "none"` cleanly (Step C host check; Cerebras did not).
- W&B stopped Step C with `402 quota`; Groq gave ~9 calls a minute (the test run is ~50,000 calls). Neither fits.
- Listed price $0.15 / $0.60 per M input / output tokens; Phase 6 real spend was close to list price (frozen 200: $0.44 real vs $0.44 list).

**Rule if the provider fails mid-run (fixed now):**

1. Transient errors (429, 5xx, timeouts, connection resets): wait and retry, up to 20 waits of 30 s per call (the
   existing `research.evaluate.answer` loop). The request does not change.
2. **Resume:** every reply is written to the run's cache as it arrives. Rerunning the same command at the same frozen
   commit on the same host serves answered questions from cache and calls only the missing ones. A resumed run is the
   same run; the results file records the number of sessions it took.
3. **Per-question permanent failure** (the same question fails all retries in two separate sessions, e.g. a content
   filter or a malformed-reply error): the question is scored wrong (unparsed) for that system and run and listed by
   id. If more than 1% of a system's questions in one run end this way, that run is invalid and the rule in 4 applies.
4. **Host gone or changed:** the host is unavailable for 7 days, or the backend model reported in replies changes
   mid-run (the existing `backend_model` check aborts the run), or more than 1% permanent failures. Then nothing from
   that host enters the main results. Phase 7 restarts **all rows and all runs** on one new host (the owner picks it),
   with new cache namespaces, written as a dated amendment to this document before any call on the new host. The
   partial results are listed in an appendix as incomplete and are not mixed with the new host's numbers.
5. Never: a different host for some rows, some runs or some questions; a silent router choice (the suffix is always
   set); a retry with changed parameters.

## 3. Run-to-run spread

**3 independent runs for each main row (CB, VEC, ASK)** (r1, r2, r3), each with its own cache directory:
`.redstring/cache_phase7/test_r{1,2,3}/` (passed as `REDSTRING_CACHE` / `cache_dir`; git-ignored). **The secondary
rows (V02, C1) and ORC run once** (r1 only, cost; change 1 in section 14); their run-to-run spread is not measured.

What differs between runs, exactly:

- **The cache directory, nothing else.** The cache key (`sha256` of prompt version, provider + base URL, model,
  message hash, parameters) is unchanged, so an empty directory forces every call of a run to go to the host.
- Requests are byte-identical in their first call: same messages, same parameters, no seed, no nonce. No prompt text
  is added to make runs differ.
- Any difference comes from the host's temperature-0 non-determinism (batching and kernels; Phase 1 showed 15–39
  label changes between providers at temperature 0) and from **propagation** in multi-call systems: in ASK and V02 a
  different decomposition changes the retrieved context and then the answer; in C1 a different first reply changes the
  whole tool trajectory. CB, VEC and ORC are one call each, with retrieval (local embeddings) identical across runs.
- Order: r1 of the main rows (CB, VEC, ASK), then the cost projection (section 11), then r2 and r3 of the main rows,
  then V02, C1 and ORC once (in r1's cache directory), so a stop leaves complete run sets.

If the host turns out to be deterministic, runs will be identical; that is reported as a spread of 0, not fixed.

Reported per main-row system: the mean of the 3 run accuracies, the min–max range and the standard deviation, per type and
overall, plus the number of questions whose label changed between any two runs. The 3 runs measure host noise only;
question-sampling uncertainty is the bootstrap CI (section 4).

## 4. Metrics

Scoring is unchanged from Phases 1–6: normalised exact match on canonical labels (`redstring.answer.normalize`,
`parse_answer`); an unparseable reply is wrong. No LLM judge (Phase 5: none validated).

Per system (main rows: mean of 3 runs, plus each run in the JSON; V02, C1, ORC: their single run):

- **Accuracy** overall (natural mix), type average, and per type (comparison, inference, temporal, null), each with a 95%
  bootstrap CI. Unit of resampling: the question; each question's score is its mean correctness over the runs
  (main rows: 0, 1/3, 2/3, 1; single-run rows: 0 or 1). 10,000 resamples, seed 0.
- **Paired bootstrap CIs of differences** (same resampling of questions for both systems): ASK − VEC, ASK − CB,
  ASK − C1, ASK − V02, overall and per type.
- **Paired exact McNemar** (two-sided binomial on discordant pairs, `mcnemar_p` as in `research.phase5_bench`) for
  ASK vs VEC, ASK vs CB: overall and per type, **for each run pair (r1–r1, r2–r2, r3–r3)**, with the discordant
  counts. ASK vs C1: **each of ASK's 3 runs against C1's single run** (r1–C1, r2–C1, r3–C1). Three p-values per
  comparison, never pooled.
- **False refusals:** share of the 1,578 answerable questions answered "Insufficient information." (`is_refusal`).
- **Null accuracy:** share of the 211 null questions answered with the refusal label.
- **Majority baseline** per type (always answering the type's most common gold label), for reference.
- **Tokens and cost per question:** prompt and completion tokens (mean, median), LLM calls per question, cost at list
  price ($0.15 / $0.60), real spend as counted (section 11), **cost per correct answer**, and **incremental cost per
  extra correct answer** vs VEC and vs CB (Δ cost / Δ correct; see section 9).
- **Latency per question:** sum of the LLM calls' `latency_ms` plus local retrieval time; median and p90. All runs use
  the same concurrency (8 workers, as in Phases 4–6). Indicative only: one host, load-dependent.
- C1 only: tool calls per question, share at the cap, malformed tool calls, tool errors.

## 5. Oracle-evidence run (ORC)

The answer model gets the gold evidence directly, with no retrieval and no decomposition.

- **Questions:** the 1,578 answerable test questions. Null questions have an empty `evidence_list`, so there is
  nothing to give; ORC has no null score.
- **Context:** one entry per item of `evidence_list`, in the dataset's order, in the same label-mode format VEC uses:
  `[n] Source: {source} | Published: {published_at} | Title: {title}` (from the gold article in the corpus, matched by
  URL) followed by the item's `fact` text. No budget cut (gold evidence is a few hundred tokens).
- **Call:** the same `baseline-v2` vector answer prompt, model, host and parameters as VEC; one run (section 3).

**Retrieval-vs-reasoning gap** (answerable questions, per type and overall):

- ORC accuracy = the ceiling with perfect evidence in label mode. ORC errors = reasoning, label or gold-label problems
  with the evidence in hand (Phase 5 Step 6 found gold gaps in MultiHop-RAG; ORC errors are not all model errors).
- **Retrieval gap** = ORC − ASK; **reasoning gap** = 100% − ORC. Same for VEC and C1. Paired bootstrap CI of ORC − ASK.
- Caveat written now: ORC gets only the evidence sentences, ASK gets whole chunks with distractors, so the gap also
  includes "distraction"; it is an upper bound on what better retrieval alone could add.

## 6. Automatic failure attribution (every wrong ASK answer, no judge)

Definitions for a question q in one run:

- `gold` = normalised gold label; `pred` = parsed label (None if unparseable); `refused` = `is_refusal(pred)`.
- `G` = the gold evidence documents: corpus indices of the URLs in `evidence_list` (empty for null questions).
- `C` = the documents in the packed context: every document with at least one chunk inside the 2,000-token context
  that was sent to the answer call (label-mode citations = the chunks in context).
- `F` = fact presence (secondary): an evidence item counts as present if its `fact` text, squashed (spaces and
  newlines removed, `research.recall._squash`, the fact-recall rule of Phases 3–5), is a substring of the squashed
  context.

Each wrong answer gets exactly one category, checked in this order:

| # | category | rule |
|---|---|---|
| 0 | unparsed | `pred` is None (expected 0; reported separately) |
| 1 | **wrong answer on a null question** | gold is the refusal label and not `refused` |
| 2 | **retrieval miss** | answerable and `G ⊄ C` (at least one gold document has no chunk in the context); split by whether the model refused or gave a wrong label |
| 3 | **wrong abstention** | answerable, `G ⊆ C`, and `refused` |
| 4 | **reasoning / answer error** | answerable, `G ⊆ C`, not `refused`, and `pred ≠ gold` |

Reported per run and as the mean over ASK's 3 runs: counts and shares by category and by type. Secondary cross-tab: for
categories 3 and 4, how many had every gold fact present (F all true) vs only the documents (a document in context
does not mean its evidence sentence was packed; Test 3 found exactly this failure). Correct answers with `G ⊄ C` are
also counted (right despite a retrieval miss: memorised or inferable).

The same rules, at no extra cost, are applied to VEC (C = its packed chunks) and C1 (C = documents in all passages its
search calls returned), as secondary tables.

## 7. Contamination control

- **CB accuracy per type** (mean of 3 runs): how much is answerable from the model's training data. Phase 1 dev: inference
  82–90% closed-book, so inference is a weak signal for any retrieval system.
- **ASK's gain over VEC on the questions CB gets wrong.** CB-wrong = wrong in at least 2 of the 3 CB runs (fixed
  now). On that subset and on its complement (CB-right): ASK and VEC accuracy (run means), ASK − VEC with a paired
  bootstrap CI, overall and per type (null included: a CB-wrong null question is one CB answered instead of refusing).
- Reading rule, fixed now: if ASK − VEC on CB-wrong questions has a CI above 0, ASK's gain is not explained by
  memorised answers. If it is not above 0 while the overall gain is, the results doc says the gain sits on questions
  the model can answer from memory.

## 8. Hypotheses (written before the run)

Predictions from the dev results (frozen dev 200, 50 per type, so these are type averages: ASK 85.0% HF / 84.0% W&B,
VEC 68.5% W&B, CB 50.5% W&B and C0 52.0% HF, C1 68.0% HF, V02 85.0% W&B). The predicted overall ranges below are for
the natural test mix (dev per-type rates re-weighted by the test shares, e.g. VEC 66.4%, ASK 84.9%, CB 50.0%,
C1 71.3%); they are predictions for the test headline, not dev numbers.

**Tested hypotheses** (each marked **confirmed** or **not shown** in the results doc; a hypothesis that does not meet
its criterion is reported as "not shown", never as refuted; the results doc gives the direction and size observed):

| id | hypothesis | confirmed when (all must hold) |
|---|---|---|
| H1 | ASK beats VEC overall | McNemar p < 0.05 in all 3 run pairs, ASK ahead in each; paired bootstrap CI of ASK − VEC above 0 |
| H2 | ASK beats VEC on comparison | as H1 on the 599 comparison questions, at α = 0.025 (Bonferroni over H2, H3) |
| H3 | ASK beats VEC on temporal | as H1 on the 408 temporal questions, at α = 0.025 |
| H4 | ASK's null accuracy is above C1's | on the 211 null questions, α = 0.05: McNemar p < 0.05 with ASK ahead for **each of ASK's 3 runs against C1's single run**, and the paired bootstrap CI of ASK (3-run mean) − C1 above 0 |

**Predicted ranges** (test, mean of 3 runs; each marked inside or outside in the results doc; no decision attached):

| system | overall | comparison | inference | temporal | null |
|---|---|---|---|---|---|
| CB | 44–56% | 15–35% | 80–93% | 25–42% | 50–70% |
| VEC | 61–72% | 40–58% | 90–98% | 33–50% | 80–95% |
| ASK v0.1 | 80–89% | 65–82% | 92–99% | 70–87% | 80–94% |
| V02 | 80–89%, within ±3 points of ASK | | | | |
| C1 | 64–77% | 52–70% | 88–98% | 55–75% | 40–65% |
| ORC (answerable) | 85–97% | | | | — |

Also predicted (descriptive, not tested): inference ASK ≈ VEC (within ±4 points); ASK beats C1 overall by 8–20 points;
ASK − VEC on CB-wrong questions above 0; retrieval misses are the largest category of ASK errors on comparison and
temporal; run-to-run spread under 2 points overall for every system, largest for C1.

## 9. Why "break-even point" is dropped, and what replaces it

The plan's break-even point compared the cost of graph extraction (a one-off, per-corpus LLM bill: Phase 2 spent
$1.92 for 609 articles) with the accuracy it buys, to find the corpus size or query volume where the graph pays for
itself. **`ask` uses no extraction**: Phase 3 showed the claim-graph entity index adds no answer value on MultiHop-RAG
(section 17 there), so it was kept out of `ask`, and Phase 6 Step C showed agents do not use the graph tools. With no
extraction cost and no graph benefit there is nothing to break even.

Reported instead, per system: tokens per question (prompt / completion, and per call type: decomposition, answer,
agent turns), LLM calls per question, cost per question at list price, cost per correct answer, and the **incremental
cost per extra correct answer** vs VEC and vs CB (Δ cost per question / Δ accuracy). That answers the question
break-even stood for ("what does the better system cost per extra right answer?") for the systems actually compared.
Indexing is local and free (embeddings on the laptop); its one-off time is quoted from Phase 4, not re-measured.

## 10. Optional items

| item | recommendation | cost | why |
|---|---|---|---|
| LangChain `LLMGraphTransformer` baseline | **skip** | ~$3–6 API (extraction of 609 articles plus answers × 3 runs), new dependencies (`langchain`, `langchain-experimental`, a graph store), 2–3 days | a fair baseline needs its own retrieval and answer design tuned on dev, or it is a straw man; Phase 3 already found that graph retrieval adds nothing on this benchmark because its questions span named articles, not relation chains, so the expected result is known and the row would not change any conclusion |
| 2WikiMultiHopQA relation-chain slice | **skip in Phase 7**; record as the first future experiment | ~$2–5 API for ~500 questions × systems × 3 runs, plus extraction for the graph tools; 3–4 days (new loader, corpus, split, dev tuning, own frozen rules) | it is the right test of the graph (backlog 13, Phase 3 §17), but it is a new benchmark: it needs its own dev split, design and decision rules before any test run, which cannot be done inside a final evaluation that must be frozen now. `ask` has no graph path, so on 2Wiki it would test decomposition, not the graph |
| Streamlit demo | **replaced by the project website** (`site/`, one-page landing, 0.4.0) | – | recorded here; no Streamlit app is built |

## 11. Protocol

1. **Approval** of this document (given 2026-12-20; section 14).
2. **Build** `research/phase7.py` (runner and analysis), reusing `research.evaluate.answer`, `VectorIndex`,
   `Redstring.ask`, `research.phase6_agent` (C1), `mcnemar_p`, `paired_bootstrap` (`research.phase4_tuning`), `research.recall._squash`. Unit tests, no network:
   attribution rules (every category on hand-made rows), the bootstrap and McNemar helpers, the oracle context builder
   (on a dev question), and the test-split guard (step 5). Commit.
3. **Dev check (dev only, before the freeze):** the runner on the frozen dev 200 on the Phase 7 host.
   - ASK and C1 in **cache-only mode against the existing caches**: must give 200 / 200 cache hits and the same labels
     as `results/phase5/label_ask_v0.1_hf_bedrock.json` and the C1 rows of `results/phase6_agent_frozen200.json`
     (proves the runner sends byte-identical requests). Cost $0.
   - CB, VEC, V02, ORC live on the dev 200, one run (~$0.22 list): checks the pipeline end to end and gives same-host dev
     numbers. **They do not change section 8**, which is fixed at approval.
   - Written to `results/phase7_dev_check.json`. If a check fails: fix the runner, rerun the check; no change to any
     system, prompt or rule.
4. **Freeze:** commit; record the commit hash (code, prompts, tool descriptions, analysis) and the prompt hashes in
   `results/phase7_freeze.json` and in this document (a docs-only commit).
5. **Test run, once:** `python -m research.phase7 run --split test`. The runner refuses unless `src/`, `research/` and
   `scripts/` equal the freeze commit (`git diff --quiet <freeze> -- src research scripts`) and the split's four type
   counts match section 0. It loads the test split once and runs r1 of CB, VEC, ASK; projects the cost (below); then
   r2 and r3 of CB, VEC, ASK; then V02, C1 and ORC once. Resume after an interruption = the same command (section 2).
6. **Analysis:** `python -m research.phase7 analyze` (frozen code) writes the results JSON; the results doc and README
   table are written from it.
7. **No changes afterwards, whatever the result.** No system, prompt, rule, metric or hypothesis is changed and nothing
   is rerun. Corrections are allowed only for scoring or counting code (no model call re-run, prompts and code paths
   that call the model frozen), published with both numbers and a dated note explaining the bug.

**Every reply cached** (per-run cache directories, section 3), so every number can be recomputed offline in
cache-only mode.

**Spend cap: $12 for all Phase 7 calls (dev check + test runs), counted a third above list price** (owner, change 2).
Estimate from the dev 200 token counts, scaled to the test mix, at list price ($0.15 / $0.60):

| system | runs | per question | per run | total |
|---|---:|---:|---:|---:|
| CB | 3 | $0.00007 | $0.13 | $0.38 |
| VEC | 3 | $0.00035 | $0.63 | $1.88 |
| ASK | 3 | $0.00056 | $1.00 | $3.00 |
| V02 | 1 | $0.00057 | $1.01 | $1.01 |
| C1 | 1 | $0.00088 | $1.57 | $1.57 |
| ORC (1,578 q) | 1 | ~$0.00012 | $0.19 | $0.19 |
| **test total** | | | | **$8.03** |

Plus the dev check (~$0.22): **≈ $8.25 at list price, ≈ $11.0 counted** (every uncached call counted at $0.20 / $0.80
per M), about 31,000 calls. The harness stops at $12 counted. **Stop and ask:** after r1 of the main rows (CB, VEC,
ASK), the runner projects the total = counted spend so far + 2 × counted r1 main-row spend + the secondary rows'
dev-based estimate scaled by r1's actual / estimated ratio. It continues automatically only if the projection is under
$12; otherwise it stops before r2 and asks the owner. If the cap stops a run, the results are reported as incomplete
and nothing is extrapolated.

## 12. Outputs

- `docs/phase7_results.md`: every table above, the hypotheses marked confirmed / not shown, predicted ranges marked
  inside / outside, failure attribution, oracle gap, contamination control, cost and latency, spend, deviations.
- `results/phase7_dev_check.json` (step 3), `results/phase7_freeze.json` (step 4),
  `results/phase7_test_{cb,vec,ask}_r{1,2,3}.json`, `results/phase7_test_{v02,c1,orc}_r1.json` (one row per question: id, type, gold, pred, correct,
  context documents, fact presence, tokens, latency, cached, provider, backend model),
  `results/phase7_summary.json` (all metrics, tests, attribution, hypotheses, spend).
- A **"Main results"** table for README.md, labelled *MultiHop-RAG test split (1,789 held-out questions, run once at
  commit `<freeze>`), gpt-oss-120b via Hugging Face / amazon-bedrock, temperature 0, mean of 3 runs (main rows), 95% bootstrap
  CIs*: rows CB, VEC, ASK (then V02, C1 in a smaller block, single run, ORC as a reference line); columns overall (CI), type average,
  comparison, inference, temporal, null, false refusals, $ per question. The existing dev numbers stay, labelled dev.

## 13. Decisions (owner, 2026-12-20)

1. Host: Hugging Face / Amazon Bedrock (`openai/gpt-oss-120b:amazon-bedrock`), temperature 0, no fallback.
2. Hypothesis criteria as written (section 8); not meeting them = "not shown", not refuted.
3. Oracle with gold evidence sentences only, null questions excluded.
4. Failure attribution by documents first, sentences second.
5. Both optional items skipped (LangChain baseline, 2WikiMultiHopQA slice).
6. Post-run corrections only for scoring / counting code, with both numbers and a dated note (section 11, step 7).

## 14. Changes at approval (2026-12-20, applied before the freeze)

1. **Cost:** CB, VEC and ASK run 3 times; V02, C1 and ORC once each. H4 compares each of ASK's 3 runs with C1's single
   run (sections 3, 4, 8).
2. **Spend cap $12**, counted a third above list ($0.20 / $0.80 per M); estimate ≈ $11.0 counted (section 11).
3. **Dev comparisons use the type average only**; the natural-mix overall number is the test headline on its own
   (section 0).

## 15. Freeze record (2026-12-20)

- Dev check passed (`results/phase7_dev_check.json`, code `edbf92d`): ASK and C1 replayed cache-only on the dev 200,
  200 / 200 cache hits and 200 / 200 identical labels each (85.0%, 68.0%); CB, VEC, V02, ORC ran live on the dev 200
  without errors ($0.28 counted). One runner fix before the check: a re-entrant lock (the first attempt deadlocked in
  the progress print; no model output involved).
- **Frozen commit: `0513cf8619a3283fd46345f6c65add23f7335f05`** (code, prompts, tool descriptions, analysis).
  Prompt hashes in `results/phase7_freeze.json`. The test run refuses if `src/`, `research/` or `scripts/` differ
  from it.
