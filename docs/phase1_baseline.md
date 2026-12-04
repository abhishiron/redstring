# Phase 1 baseline (MultiHop-RAG dev)

All numbers come from the result files in `results/`. Dev split only: 50 questions per type, 200 total, same
questions in every run (seed 0). **The test split is untouched**: every result file has `"split": "dev"`.

Model: `openai/gpt-oss-120b` on Groq (direct API, one account), `reasoning_effort="low"`, **temperature 0**
(recorded in each file's `meta.temperature` and part of the cache key). Prompt `baseline-v2`. Accuracy is
normalised exact match on canonical labels; unparseable replies count as wrong (there were 0).
CIs are 95% percentile bootstrap (2,000 resamples). Majority = accuracy of always answering the type's most
common gold label. McNemar tests are exact two-sided (binomial on discordant pairs).

| run | file |
|---|---|
| closed-book | `results/dev_groq_closed_book_t0_n200.json` |
| vector-2000 | `results/dev_groq_vector-2000_t0_n200.json` |
| closed-book, W&B | `results/dev_wandb_closed_book_t0_n200.json` |
| vector-2000, W&B | `results/dev_wandb_vector-2000_t0_n200.json` |

Notes on the reruns:

- **The temperature-1.0 runs were replaced.** The earlier baseline used the Groq default temperature (1.0), so
  answers were sampled. The headline numbers below come from the temperature-0 files only.
- **Temperature 0 can still vary slightly between runs.** It is greedy decoding, but the hosted model is not
  guaranteed bit-for-bit deterministic. Every answer is cached on disk, so reruns of these files reuse the same
  answers.
- **The LiteLLM temperature-1.0 runs are kept only as the provider-equivalence check** (section 3). The direct-Groq
  temperature-1.0 closed-book file is kept for the same reason.

## 1. Results

Groq columns are the headline baseline. The W&B columns are the same model, prompt, settings and questions on
W&B Inference (2026-12-04), as a provider check (section 3).

| type | n | majority | closed-book | vector-2000 | closed-book, W&B | vector-2000, W&B |
|---|---|---|---|---|---|---|
| comparison | 50 | 74% | 26% (14–38) | 52% (38–66) | 22% (12–34) | 48% (34–62) |
| inference | 50 | 42% | 82% (70–92) | 96% (90–100) | 90% (82–98) | 96% (90–100) |
| temporal | 50 | 60% | 32% (20–44) | 44% (30–58) | 30% (18–42) | 40% (26–54) |
| null | 50 | 100% | 52% (38–64) | 82% (70–92) | 60% (46–72) | 90% (82–98) |
| all | 200 | — | 48.0% (41.5–55.0) | 68.5% (62.0–75.0) | 50.5% (43.5–57.5) | 68.5% (62.0–75.0) |
| false refusals (answerable) | 150 | — | 42.7% | 27.3% | 46.7% | 30.0% |
| prompt tokens / question | | — | 226 | 2,131 | 227 | 2,132 |
| McNemar vs Groq (only Groq right / only W&B right) | | | | | 11 / 16, p = 0.44 | 6 / 6, p = 1.0 |

## 2. Findings

1. **Retrieval helps overall.** Vector-2000 vs closed-book, paired McNemar: 54 questions right only with
   retrieval, 13 right only closed-book, p < 0.0001.
2. **Per type: comparison, inference and null improve; temporal does not.** McNemar by type (vector-only vs
   closed-only): comparison 18 vs 5, p = 0.011; inference 7 vs 0, p = 0.016; temporal 14 vs 8, p = 0.29;
   null 15 vs 0, p = 0.0001. With a Bonferroni correction for 4 tests (α = 0.0125), inference is not significant.
3. **Vector-2000 is still below the majority baseline on comparison (52% vs 74%), temporal (44% vs 60%) and
   null (82% vs 100%).** It beats majority only on inference.
4. **Inference is largely answerable without the documents** (82% closed-book). Likely training-data overlap with
   the news corpus; this inflates any system's inference score and makes it a weak signal for GraphRAG.
5. **Retrieval gains are not just memorised answers.** On the 104 questions closed-book gets wrong, vector-2000
   gets 51.9% (95% CI 42.3–61.5) right; on the 96 closed-book gets right, 86.5%. By type, on closed-book-wrong
   questions: comparison 48.6% (n = 37), temporal 41.2% (n = 34), null 62.5% (n = 24), inference 77.8% (n = 9).
6. **Missing evidence explains most failures.** Of the 150 answerable vector-2000 questions, 47 had every gold
   evidence document inside the 2,000-token context: accuracy 83.0% (95% CI 70.2–93.6), 2 refusals. The other
   103: 55.3% (45.6–65.0), 39 refusals. Caveat: this is an observational split, not an intervention: questions
   whose evidence retrieves easily may also be easier to answer.

## 3. Provider and temperature checks

| comparison (same 200 questions) | accuracy | discordant | McNemar p | labels changed |
|---|---|---|---|---|
| closed-book: LiteLLM vs direct Groq, both temp 1.0 | 53.0% vs 53.0% | 14 vs 14 | 1.0 | 40 |
| closed-book: direct Groq temp 1.0 vs temp 0 | 53.0% vs 48.0% | 20 vs 10 | 0.099 | 44 |
| closed-book: LiteLLM temp 1.0 vs direct Groq temp 0 | 53.0% vs 48.0% | 23 vs 13 | 0.13 | 48 |
| vector-2000: LiteLLM temp 1.0 vs direct Groq temp 0 | 67.5% vs 68.5% | 4 vs 6 | 0.75 | 13 |
| closed-book: direct Groq vs W&B Inference, both temp 0 | 48.0% vs 50.5% | 11 vs 16 | 0.44 | 39 |
| vector-2000: direct Groq vs W&B Inference, both temp 0 | 68.5% vs 68.5% | 6 vs 6 | 1.0 | 15 |

- The clean provider check is the first row: same temperature, closed-book, no difference.
- With the direct-Groq vector run, vector mode is now covered too. That comparison mixes provider and
  temperature, so it cannot separate them, but neither shows a significant difference (p = 0.75).
- **W&B Inference matches Groq** at temperature 0 (rows 5–6): no significant difference in either mode, identical
  overall vector-2000 accuracy. Yet 39 closed-book and 15 vector-2000 labels differ, so temperature 0 is not
  deterministic across providers; compare providers only with paired tests, never answer by answer.
- **W&B cost**: both runs together $0.083 at list prices ($0.15 / $0.60 per 1M input / output tokens for
  gpt-oss-120b): closed-book 45,379 + 11,566 tokens = $0.014, vector-2000 426,325 + 9,470 = $0.070.
  Median latency 1.25 s (closed-book) and 1.08 s (vector-2000) per question, one request at a time; no 429s.
  W&B returns no rate-limit headers; its only documented limit is concurrent requests per project.
- Closed-book changes more between temperatures (44–48 labels) than vector-2000 between runs (13 labels):
  without context the model is less certain, so sampling moves more answers.

## 4. Why a 2,000-token context

- The first vector run used ~800 tokens (k = 10, chars/4 token estimate). On the smoke run, refusals traced to
  retrieval. That `vector-800` run stopped at 150/200 on Groq's daily token limit and has no result file, so no
  accuracy from it is reported.
- The retrieval recall sweep (`results/retrieval_recall.json`, 677 non-null dev questions, no LLM calls) showed
  gold-document recall still rising with k: 47.0% at k = 4 (642 tokens), 65.5% at k = 12 (1,957), 74.6% at k = 20
  (3,275). With no plateau, k = 12 was chosen as the largest k within the 2,000-token cap.
- Tokens are counted with tiktoken `o200k_base`. Chunks: 100 words, 20 overlap, `BAAI/bge-small-en-v1.5`.

## 5. Gate

Phase 1 gate: **passed**. Vector-2000 at temperature 0 (68.5%, 62.0–75.0 on dev) is the baseline GraphRAG must
beat, on the same questions, with paired tests per type, and against the majority baseline.
