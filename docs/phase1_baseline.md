# Phase 1 baseline (MultiHop-RAG dev)

All numbers come from the result files in `results/`. Dev split only: 50 questions per type, 200 total, same
questions in every run (seed 0). **The test split is untouched**: every result file has `"split": "dev"`.

Model: `openai/gpt-oss-120b` on Groq, `reasoning_effort="low"`. Temperature is not set in any request, so the
Groq API default (1.0) applies; answers are sampled, not deterministic. Prompt `baseline-v2`. Accuracy is
normalised exact match on canonical labels; unparseable replies count as wrong (there were 0).
CIs are 95% percentile bootstrap (2,000 resamples). Majority = accuracy of always answering the type's most
common gold label.

| run | file |
|---|---|
| closed-book, direct Groq | `results/dev_groq_closed_book_n200.json` |
| closed-book, LiteLLM → Groq | `results/dev_litellm-redstring-main_closed_book_n200.json` |
| vector-2000, LiteLLM → Groq | `results/dev_litellm-redstring-main_vector-2000_n200.json` |

The two LiteLLM runs went through the `redstring-main` alias, which spread requests over 4 Groq deployments
(one per key). Backend model `groq/openai/gpt-oss-120b` in every row.

## 1. Results

| type | n | majority | closed-book (Groq) | closed-book (LiteLLM) | vector-2000 (LiteLLM) |
|---|---|---|---|---|---|
| comparison | 50 | 74% | 18% (8–28) | 24% (12–36) | 46% (32–60) |
| inference | 50 | 42% | 90% (82–98) | 84% (72–94) | 94% (88–100) |
| temporal | 50 | 60% | 40% (26–54) | 36% (24–50) | 46% (32–60) |
| null | 50 | 100% | 64% (50–76) | 68% (56–80) | 84% (74–94) |
| all | 200 | — | 53.0% (46.0–60.0) | 53.0% (46.0–60.0) | 67.5% (61.5–74.0) |
| false refusals (answerable) | 150 | — | 41.3% | 42.7% | 26.0% |
| prompt tokens / question | | — | 226 | 226 | 2,131 |

## 2. Findings

1. **Retrieval helps overall.** Vector-2000 vs LiteLLM closed-book, paired McNemar (exact): 45 questions right
   only with retrieval, 16 right only closed-book, p = 0.0003.
2. **Per type, only comparison is significant.** McNemar by type: comparison 16 vs 5, p = 0.027; inference
   6 vs 1, p = 0.125; temporal 12 vs 7, p = 0.36; null 11 vs 3, p = 0.057. With n = 50 per type, the gains on
   inference, temporal and null are not established.
3. **Vector-2000 is still below the majority baseline on comparison (46% vs 74%), temporal (46% vs 60%) and
   null (84% vs 100%).** It beats majority only on inference.
4. **Inference is answerable without the documents** (84–90% closed-book). Likely training-data overlap with the
   news corpus; this inflates any system's inference score and makes it a weak signal for GraphRAG.
5. **Missing evidence explains most failures.** Of the 150 answerable vector-2000 questions, 47 had every gold
   evidence document inside the 2,000-token context: accuracy 80.9% (95% CI 70.2–91.5), 0 refusals. The other
   103: 53.4% (43.7–63.1), 39 refusals. Caveat: this is an observational split, not an intervention: questions
   whose evidence retrieves easily may also be easier to answer.
6. **Provider path does not change closed-book accuracy.** LiteLLM vs direct Groq, same 200 questions: 53.0% vs
   53.0%, discordant 14 vs 14, McNemar p = 1.0. 44 raw replies differ and 40 normalised answers differ, which is
   consistent with sampling at temperature 1.0. Caveat: this equivalence is shown for closed-book only; no
   direct-Groq vector-2000 run exists.

## 3. Why a 2,000-token context

- The first vector run used ~800 tokens (k = 10, chars/4 token estimate). On the smoke run, refusals traced to
  retrieval. That `vector-800` run stopped at 150/200 on Groq's daily token limit and has no result file, so no
  accuracy from it is reported.
- The retrieval recall sweep (`results/retrieval_recall.json`, 677 non-null dev questions, no LLM calls) showed
  gold-document recall still rising with k: 47.0% at k = 4 (642 tokens), 65.5% at k = 12 (1,957), 74.6% at k = 20
  (3,275). With no plateau, k = 12 was chosen as the largest k within the 2,000-token cap.
- Tokens are counted with tiktoken `o200k_base`. Chunks: 100 words, 20 overlap, `BAAI/bge-small-en-v1.5`.

## 4. Gate

Phase 1 gate: **passed**. Vector-2000 (67.5%, 61.5–74.0 on dev) is the baseline GraphRAG must beat, on the same
questions, with paired tests per type, and against the majority baseline.
