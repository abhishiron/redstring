# Phase 3 retrieval: graph index, ranking fixes, question decomposition (MultiHop-RAG dev)

Sections 1–5: step 1, retrieval feasibility (no LLM calls). Section 6: step 2, answer accuracy of the hybrid.
Sections 7–8: step 3, ranking fixes tuned on other dev questions and checked once on the comparison set.
Section 9: reading of steps 2–3. Section 10: step 4, answers with source/date filtering only (meta).
Section 11: step 5, two-stage chunk selection. Section 12: step 6, LLM question decomposition.
Section 13: where retrieval stood after step 6. Sections 14–15: closing Phase 3 (decomposer leakage fix, ablation
with the hybrid base). **Section 16: selected system. Section 17: what the graph did and didn't add.**

**Summary.** Selected system: **LLM question decomposition (prompt v2, no guessed answers) + per-sub-query vector
search filtered by the parsed source and publish date** (meta base; no entity index). On the frozen 200:
**84.0%** (78–89) vs 68.5% for vector-2000 (37 vs 6 discordant, p < 0.001) and 72.5% for the step 1 hybrid (27 vs 4,
p < 0.001); comparison 74%, temporal 74%; false refusals 6%. One extra call per question, $0.0002. The claim-graph
entity index adds no answer value on MultiHop-RAG (section 17).

## Evaluation protocol (fixed from step 2 on)

- **Frozen comparison set:** the 200 Phase 1 dev questions (`sample_dev(questions, 50)`, seed 0). Checked from the
  data: 200 distinct ids, 50 per type, **150 answerable and 50 null** (every null gold answer is "Insufficient
  information." and has no evidence).
- Retrieval metrics on the 150 answerable questions. Answer accuracy on all 200, and on the answerable 150 and the
  null 50 separately.
- **Tuning set:** every other answerable dev question, in `sample_dev(questions, 0)` order (seed 0): 527 questions
  (207 comparison, 195 inference, 125 temporal; `entity_retrieval.tuning_ids`). Nothing is tuned on the 200.
- Every answer results file records model, provider, temperature, prompt hash (`prompt_sha256` of the system
  prompt), code commit (`+dirty` if `src/` or `scripts/` differ from it), retrieval config and token usage with
  cost (`meta.usage`).

---

# Step 1: retrieval feasibility (no LLM calls)

Question: used as an index from question entities to text, does the Phase 2 graph retrieve better evidence than
plain vector search at the same 2,000-token budget? Run: `python -m redstring.entity_retrieval`
(`src/redstring/entity_retrieval.py`, about 15 s, 0 LLM calls). Result file:
`results/phase3_retrieval_feasibility.json` (per-question parses, contexts and scores).

**Questions:** the 150 answerable questions of the 200-question Phase 1 dev sample (`sample_dev`, 50 per type,
seed 0; null left out). The test split is not touched.

## 1. Setup

- **Chunks:** the vector-2000 chunks (100 words, 20 overlap, 13,441 chunks), so every strategy draws from the same
  pool and the same `build_context` packs it to 2,000 tokens (o200k_base, whole chunks in rank order).
- **Entities:** subject and object names and aliases of the 4,081 kept Phase 2 claims. Kept types: person, org,
  product, event, place (not date, money, quantity). A name needs a capital or digit and 3+ characters.
  Normalisation only: lowercase, punctuation becomes a word break, possessive `'s` and a leading "the" dropped.
  No entity resolution ("Sam Bankman-Fried" and "SBF" stay separate). Outlet names (TechCrunch...) are left to
  source parsing. 3,966 names.
- **Entity-mention index:** every chunk whose text names the entity as whole words, not only the chunks that
  produced claims. 3,947 of the 3,966 names occur in at least one chunk.
- **Question parsing:**
  - entities: longest non-overlapping n-grams (up to 8 words) that start with a capitalised word and equal an
    entity name; then rapidfuzz near-matches (ratio ≥ 90, 2+ words, 6+ characters) on the rest.
  - sources: the 49 corpus source names, plus their head before " | " / " - " ("The Independent" → both
    Independent sections). Matched source text is blanked before entity linking.
  - dates: "Month D, YYYY" / "Month D" (±1 day, publish times are UTC), "Month YYYY" (whole month),
    "between X and Y" (one range). Year-less dates take 2023.
- **Strategies** (all packed to the 2,000-token budget):
  - (a) **vector**: the Phase 1 baseline, top 12 by cosine (bge-small-en-v1.5).
  - (b) **entity**: chunks naming at least one question entity.
  - (c) **filtered**: (b) restricted to articles from the parsed sources and within the parsed date windows (each
    filter applies only when something was parsed).
  - (d) **hybrid**: (c), then vector results (best cosine first, no repeats) up to the budget.
  - Ranking in (b)–(d): number of distinct question entities the chunk names, then cosine similarity.
  - Extra diagnostic, **meta**: no entities; vector results that pass the same source/date filter first, then the
    rest. It separates what the entity index adds from what the metadata filter adds.
- **Metrics:** doc recall = share of gold evidence articles with a chunk in the context; all docs = every gold
  article in the context (Phase 1 found 83.0% answer accuracy when this held vs 55.3% when not); Hits@ctx /
  Hits@4 / Hits@10 = MultiHop-RAG's definition (a gold fact, spaces removed, inside one chunk) over the packed
  context / the top 4 / top 10 of the ranked list; tokens = context tokens actually used.

## 2. Results

| type | strategy | doc recall | all docs | Hits@ctx | Hits@4 | Hits@10 | context tokens |
|---|---|---|---|---|---|---|---|
| comparison (50) | vector | 65.7% | 36.0% | 72.0% | 52.0% | 68.0% | 1,908 |
| | entity | 61.7% | 36.0% | 56.0% | 48.0% | 54.0% | 1,626 |
| | filtered | 62.3% | 40.0% | 60.0% | 50.0% | 56.0% | 1,493 |
| | **hybrid** | **76.0%** | **54.0%** | 72.0% | 58.0% | 66.0% | 1,926 |
| | meta | 67.3% | 40.0% | 74.0% | 58.0% | 68.0% | 1,934 |
| inference (50) | vector | 57.5% | 20.0% | 64.0% | 50.0% | 62.0% | 1,879 |
| | entity | 26.0% | 4.0% | 30.0% | 16.0% | 28.0% | 1,017 |
| | filtered | 28.2% | 6.0% | 34.0% | 20.0% | 30.0% | 995 |
| | **hybrid** | 56.7% | 18.0% | 64.0% | 44.0% | 58.0% | 1,940 |
| | meta | 59.7% | 20.0% | 72.0% | 52.0% | 68.0% | 1,931 |
| temporal (50) | vector | 68.0% | 38.0% | 70.0% | 40.0% | 68.0% | 1,899 |
| | entity | 65.7% | 34.0% | 60.0% | 42.0% | 58.0% | 1,775 |
| | filtered | 69.3% | 38.0% | 78.0% | 48.0% | 68.0% | 1,556 |
| | **hybrid** | **80.3%** | **56.0%** | **86.0%** | 54.0% | 76.0% | 1,934 |
| | meta | 74.3% | 44.0% | 76.0% | 44.0% | 74.0% | 1,919 |
| **all (150)** | vector | 63.7% | 31.3% | 68.7% | 47.3% | 66.0% | 1,895 |
| | entity | 51.1% | 24.7% | 48.7% | 35.3% | 46.7% | 1,473 |
| | filtered | 53.3% | 28.0% | 57.3% | 39.3% | 51.3% | 1,348 |
| | **hybrid** | **71.0%** | **42.7%** | **74.0%** | 52.0% | 66.7% | 1,933 |
| | meta | 67.1% | 34.7% | 74.0% | 51.3% | 70.0% | 1,928 |

Vector "all docs" is 31.3% = 47 of 150, the same count as Phase 1 finding 6, so the baseline is reproduced.
Entity and filtered contexts are short when few chunks match, and empty when no entity is found (31 and 33
questions).

**Paired tests** (exact McNemar; "only X" = questions where only that strategy has the property):

| comparison | all docs: only A / only B, p | Hits@ctx: only A / only B, p |
|---|---|---|
| hybrid vs vector, all | 26 / 9, **p = 0.006** | 17 / 9, p = 0.17 |
| hybrid vs vector, comparison | 12 / 3, p = 0.035 | 3 / 3, p = 1.0 |
| hybrid vs vector, inference | 0 / 1, p = 1.0 | 4 / 4, p = 1.0 |
| hybrid vs vector, temporal | 14 / 5, p = 0.064 | 10 / 2, p = 0.039 |
| meta vs vector, all | 12 / 7, p = 0.36 | 11 / 3, p = 0.057 |
| hybrid vs meta, all | 21 / 9, p = 0.043 | 12 / 12, p = 1.0 |

Per question, hybrid doc recall is higher than vector on 37 questions, lower on 18, equal on 95. With Bonferroni
over the three types (α = 0.017), no single type is significant on its own; the overall all-docs gain is.

**Parsing:**

| type | no entity linked | no source parsed | a gold source not parsed | of which named in the question | no date parsed | date windows cover all / some / no gold articles |
|---|---|---|---|---|---|---|
| comparison | 12.0% | 0% | 2.0% | 0 | 98.0% | 0 / 0 / 2.0% |
| inference | 44.0% | 0% | 6.0% | 0 | 96.0% | 0 / 0 / 4.0% |
| temporal | 6.0% | 0% | 20.0% | 0 | 10.0% | 52.0% / 38.0% / 0% |
| all | 20.7% | 0% | 9.3% | 0 | 68.0% | 17.3% / 12.7% / 2.0% |

- Source parsing never failed on a name the question contains. All 14 misses are gold articles from a source the
  question does not name (the question names 2 outlets, the gold evidence has 3).
- Dates: temporal questions name a date in 90% of cases, but in 38% the windows miss one gold article (the
  question dates two reports and the third gold article is undated, or the date is off: "November 6, 2024" for a
  2023 article). Comparison and inference questions almost never name a date; in the 3 "no gold" cases the date
  is about the content, not the publication ("approved ... as of July 2023", "availability starting November
  16th", "usage during December 2022"), and the filter removes every gold article.
- Entity linking: 1.6 / 0.9 / 1.8 distinct entities per comparison / inference / temporal question. Inference
  questions describe the answer without naming it ("Which company ..."), so 44% link nothing. Only 1 fuzzy match
  survived (`Warren Buffet` → `warren buffett`). Two parser bugs were fixed on these questions before the final
  run: outlet names leaked into entity linking ("The Independent" → `independiente`), and names with a lowercase
  first letter (`eBay`) never linked.

## 3. Examples: hybrid beats vector (largest doc-recall gains)

| id | type | question (shortened) | parse | gold articles | vector → hybrid |
|---|---|---|---|---|---|
| 409 | comparison | Did the TechCrunch article suggest SBF's use of wealth was primarily for selfish purposes, while The Verge article implies he was informed about financial discrepancies, and another TechCrunch article alleges fraud...? | Sam Bankman-Fried; TechCrunch, The Verge | TechCrunch 10-02, TechCrunch 10-07, Verge 10-31 | 0/3 → 3/3 |
| 2036 | temporal | Did 'Sporting News' fail to report on the U.S. men's national team's friendly against Ghana before 'The Roar' reported on Tasmania's second win over Sydney? | U S, Ghana, Sydney; Sporting News, The Roar | Sporting News 10-04, Roar 10-19 | 0/2 → 2/2, Hits ✗ → ✓ |
| 2087 | temporal | Inconsistency in the portrayal of SBF's actions related to the FTX collapse between the TechCrunch reports of October 1 and October 7, 2023? | SBF, FTX; TechCrunch; Sep 30–Oct 8 | TechCrunch 10-01, 10-06, 10-07 | 0/3 → 3/3, Hits ✗ → ✓ |
| 1375 | comparison | Does 'The Roar' suggest the All Blacks' motivation is the same as the Springboks' ..., and confirm the All Blacks' losses to Argentina? | All Blacks, Springboks, Argentina; The Roar | Roar 10-18, 10-26, 10-28 | 1/3 → 3/3 |
| 2166 | temporal | Between the TechCrunch report on SBF's intentions with his wealth (October 2) and the TechCrunch report on the allegations (October 7), was there no change in the portrayal? | SBF; TechCrunch; Oct 1–3, Oct 6–8 | Fortune 10-04, TechCrunch 10-02, 10-07 | 1/3 → 3/3 |

Pattern: the question names a person or team plus outlets, and many articles share the topic. Vector search
finds the topic but from the wrong articles (the SBF trial has dozens of chunks across outlets); entity +
source (+ date) selects the right articles. In 2166 the Fortune article, which the question does not name, comes
in through the vector fill.

## 4. Examples: hybrid loses to vector (largest doc-recall losses)

| id | type | question (shortened) | parse | gold articles | vector → hybrid |
|---|---|---|---|---|---|
| 786 | temporal | Did TechCrunch report on Google's antitrust battle with Epic Games on November 6, **2024**, then on a class action against Google on December 15, 2023...? | Epic Games, Google; TechCrunch; Nov 5–7 2024, Dec 14–16 2023 | TechCrunch 11-06, 12-15, Verge 11-05 | 3/3 → 1/3 |
| 1143 | comparison | Does the TechCrunch article claim Google's Gemini Pro release was incomplete vs Gemini Ultra, while The Verge focuses on Google's impact on the internet's appearance, and another TechCrunch article alleges anticompetitive behaviour...? | Gemini Pro, Gemini Ultra, Google; TechCrunch, The Verge | TechCrunch 12-09, 12-15, Verge 11-01 | 3/3 → 1/3 |
| 27 | comparison | Does the TechCrunch article suggest Amazon's LLM is not trained on kids' responses, while The Age raises concerns about TikTok's pixel? | Amazon, LLM, TikTok; TechCrunch, The Age | TechCrunch 10-25, Age 12-25 | 2/2 → 1/2 |
| 166 | comparison | Does The Verge suggest eBay's fees differ from Discogs' fees, and does the Fortune article indicate that CEOs Scharff, Dimon and Moynihan have different overdraft policies than Citigroup? | eBay, Discogs; Fortune, The Verge | Fortune 12-06, Verge 10-07 | 2/2 → 1/2 |
| 411 | inference | What type of businesses, covered by Sporting News, change betting lines on injuries and adjust NBA Rookie of the Year odds? | NBA; Sporting News | Sporting News 10-04, 11-06 | 2/2 → 1/2 |

Patterns:
- **Hub entities crowd the budget** (1143, 27, 411): "Google" (382 filtered candidates in 1143), "Amazon",
  "NBA" match hundreds of chunks. Ranking by entity count puts every chunk of the one article naming most
  question entities first, so the 2,000 tokens go to one or two articles. Non-empty filtered contexts hold 3.6
  distinct articles on average, vector 4.9, hybrid 4.5.
- **Unbalanced entity linking** (166, 27): one half of a two-part question links (eBay, Discogs; Amazon) and the
  other half does not (Scharff, Dimon and Moynihan are not extracted entities; TikTok matches too little), so
  the linked article fills the budget and the other one only enters through the vector fill, if room is left.
- **Date filter excludes gold** (786): a wrong year in the question removes the November article; the Verge
  article the question does not date is filtered out too.

## 5. Reading

1. **The graph-as-index idea works for questions that name things.** At equal budget, hybrid puts every gold
   article in the context for 42.7% of questions vs 31.3% for vector (26 vs 9 discordant, p = 0.006), and doc
   recall rises from 63.7% to 71.0%. The gain is in comparison (+18 points all docs) and temporal (+18 points, and
   Hits@ctx 70% → 86%). Phase 1 found 83% answer accuracy when all gold articles are in context vs 55% otherwise,
   so this is the property that should move accuracy, but that link is observational until the LLM run.
2. **Entity linking alone is worse than vector** (all docs 24.7%, doc recall 51.1%). The index needs the vector
   fill: it is a re-ranker on top of vector search, not a replacement.
3. **Part of the gain is metadata, not the graph.** Source/date filtering of vector results alone (meta) reaches
   34.7% all docs (not significant vs vector, p = 0.36); entities add the rest (hybrid vs meta 21 vs 9, p = 0.043).
   So the Phase 2 risk ("the graph wins only through source and date filters") is only partly true: the filter
   adds about 3 points of all-docs over vector, the entity index about 8 more over the filter.
4. **Inference gets nothing** (all docs 18% vs 20%; Hits@4 lower). The questions describe the answer entity
   instead of naming it, 44% link no entity, and the ones that link pick hubs (NBA, OpenAI). Graph traversal from
   described attributes, not name lookup, would be needed there; vector should stay the primary path for
   inference.
5. **Hits@ctx moves less than doc recall** (74.0% vs 68.7%, p = 0.17): hybrid finds the right articles but not
   always the chunk with the gold sentence, because ranking within an article is by entity count, not by
   relevance to the question's claim.
6. **Main fixes the losses point to**, in order of size: cap chunks per article (or per entity) so hub entities
   cannot fill the budget; down-weight entities by how many articles mention them (IDF); treat a parsed date as
   a ranking boost rather than a hard filter, since 38% of temporal questions have an undated or misdated gold
   article and content dates ("as of July 2023") are mistaken for publish dates. Entity resolution (aliases such
   as SBF) matters less here: of 31 questions with no linked entity, most are inference questions that name no
   entity at all. (Step 3, sections 7–8, tests the first three: none raises the share of gold evidence in context.)

Caveats: 150 questions, one seed; entity names come from claims that cover 14.5% of gold facts, but the
mention index searches all chunks, so linking quality depends on the name list, not on claim coverage. Answer
accuracy follows in section 6.

---

# Step 2: answer accuracy with the step 1 hybrid

`python -m redstring.evaluate --provider wandb --modes vector hybrid` (code commit `f3f9507`), then
`python scripts/phase3_answers.py`. W&B Inference, `openai/gpt-oss-120b`, temperature 0, `reasoning_effort=low`,
prompt `baseline-v2` with the vector system prompt (`prompt_sha256` 8da2b962…, identical in both files), 2,000-token
context budget. Hybrid = strategy (d) exactly as in step 1 (ranked list cut at 60 chunks, then packed to the
budget; a check confirmed the same context articles as step 1 for all 150). Files:
`results/dev_wandb_vector-2000_t0_n200.json` (rewritten with the new metadata: all 200 answers came from the
cache and are identical to the Phase 1 file), `results/dev_wandb_hybrid-2000_t0_n200.json`,
`results/phase3_answers_hybrid_vs_vector.json`.

## 6. Results

| subset | n | vector-2000 | hybrid-2000 | right only vector / only hybrid | McNemar p | same context articles |
|---|---|---|---|---|---|---|
| comparison | 50 | 48.0% (34–62) | 48.0% (34–62) | 9 / 9 | 1.0 | 7 |
| inference | 50 | 96.0% (90–100) | 96.0% (90–100) | 1 / 1 | 1.0 | 17 |
| temporal | 50 | 40.0% (26–54) | **58.0% (44–72)** | 4 / 13 | **0.049** | 3 |
| null | 50 | 90.0% (80–98) | 88.0% (78–96) | 2 / 1 | 1.0 | 12 |
| **answerable** | 150 | 61.3% (53–69) | **67.3% (59–75)** | 14 / 23 | 0.19 | 27 |
| **all** | 200 | 68.5% (62–75) | **72.5% (66–79)** | 16 / 24 | 0.27 | 39 |

95% bootstrap CIs in brackets. "Same context articles": the two contexts hold the same articles in the same order
(38 of these had byte-identical prompts, so the hybrid answer came from the vector run's cache by construction).

| | vector-2000 | hybrid-2000 |
|---|---|---|
| false refusals (answerable 150) | 30.0% | **18.0%** |
| null accuracy (50) | 90.0% | 88.0% |
| majority baseline: comparison / temporal / null | 74% / 60% / 100% | same |
| prompt + completion tokens (200 questions) | 426,325 + 9,470 | 432,715 + 9,836 |
| context tokens / question | 1,899 | 1,931 |
| cost at W&B list prices ($0.15 / $0.60 per 1M) | $0.070 | $0.071 ($0.058 actually spent: 162 new calls, 38 from cache) |
| median latency, new calls | (cached) | 1.06 s |

**Four groups of the 150 answerable questions** (by which system had every gold article in its context):

| group | n | vector accuracy | hybrid accuracy |
|---|---|---|---|
| A: both have all gold articles | 38 | 76.3% (29/38) | 76.3% (29/38) |
| B: only hybrid has them | 26 | 15.4% (4/26) | **73.1% (19/26)** |
| C: only vector has them | 9 | **100.0% (9/9)** | 44.4% (4/9) |
| D: neither | 77 | 64.9% (50/77) | 63.6% (49/77) |

This is association, not causation: which questions retrieve well is not randomised, and B and C differ in more
than the context. Still, in both discordant groups the system that had all gold articles answered far better
(B: +58 points for hybrid; C: +56 points for vector), and where the two agree on coverage (A, D) accuracy is
equal. Of the hybrid's 23 gains, 15 are in group B (6 in D, 2 in A); of its 14 losses, 5 are in C (7 in D, 2 in A).

---

# Step 3: ranking fixes (no LLM calls)

`python -m redstring.entity_retrieval --tune` → `results/phase3_tuning.json` (all 93 configs, per type);
`--final` → `results/phase3_retrieval_final.json` (both, and the step 1 file, regenerated at code commit `30a7ae5`
with unchanged step 1 numbers). Each change is a field of `entity_retrieval.Config`; the
defaults are the step 1 hybrid.

- **cap** (step 3A): at most `cap` chunks per article in the entity-ranked part; chunks over the cap can still
  return through the vector fill. Grid 1, 2, 3, 4, 6.
- **dates = boost** (step 3A): no date filter; a chunk whose article was published inside a parsed date window
  gets `date_boost` added to its entity score. Only dates after a publication cue count ("published", "reported",
  "report", "article", "story"… within 80 characters, and not right after "as of", "during", "starting", "since",
  "until", "by", "before", "in"), so "as of July 2023" or "starting November 16th" no longer act as publish dates.
  Grid 0.5, 1, 2, 4.
- **idf** (step 3B, **provisional**: retuned after entity resolution): each question entity weighs
  log(609 / articles naming it) ^ a instead of 1. Grid a = 0.5, 1, 2.
- Combinations: every cap × boost (20) and cap × boost × idf (60).
- New metric, **fact recall**: share of a question's gold evidence facts (spaces removed) lying inside one context
  chunk. Hits@ctx is "at least one fact"; fact recall counts all of them.

**Selection rule.** First pass: all-docs, then doc recall, then Hits@ctx. It picked cap = 1, which raised all-docs
by 18 points while lowering fact recall and Hits@ctx (one chunk from each of many articles, chosen by entity count,
is often not the chunk with the gold sentence). Before looking at the 150, the primary rule was changed to **fact
recall, then all-docs, then Hits@ctx**, because the answer needs the gold sentences, not only their articles. The
all-docs pick is kept as a declared alternative and was checked on the 150 alongside.

## 7. Tuning set (527 questions)

All questions:

| config | doc recall | all docs | fact recall | Hits@ctx | Hits@4 | Hits@10 | tokens |
|---|---|---|---|---|---|---|---|
| vector | 65.6% | 34.0% | 34.1% | 67.0% | 45.7% | 64.5% | 1,899 |
| meta (vector + source/date filter) | 69.1% | 38.9% | **38.1%** | 72.1% | 50.1% | 69.4% | 1,928 |
| **hybrid as built** | 70.6% | 42.1% | 37.5% | **72.5%** | 49.0% | 69.4% | 1,929 |
| cap 1 | 81.3% | 59.8% | 33.3% | 65.5% | 45.5% | 61.9% | 1,927 |
| cap 2 | 77.7% | 53.1% | 35.9% | 69.1% | 49.3% | 66.0% | 1,930 |
| cap 3 | 74.7% | 48.6% | 36.6% | 70.8% | 48.6% | 68.3% | 1,930 |
| cap 4 | 74.1% | 47.8% | 37.1% | 71.2% | 49.0% | 68.5% | 1,931 |
| cap 6 (best cap by fact recall) | 72.9% | 45.7% | 37.4% | 71.7% | 49.0% | 69.1% | 1,928 |
| boost 0.5 | 70.9% | 42.7% | 36.4% | 71.0% | 48.0% | 68.1% | 1,931 |
| boost 1 (best boost by all docs) | 71.0% | 42.9% | 36.6% | 71.2% | 48.6% | 68.3% | 1,931 |
| boost 2 (best boost by fact recall) | 70.8% | 42.5% | 36.9% | 71.5% | 48.6% | 68.7% | 1,930 |
| boost 4 | 70.6% | 42.1% | 36.9% | 71.5% | 48.6% | 68.7% | 1,930 |
| cap 6 + boost 1 (best cap+boost by fact recall) | 72.8% | 45.4% | 36.9% | 71.0% | 48.6% | 68.1% | 1,930 |
| cap 1 + boost 1 (best cap+boost by all docs) | 81.8% | 60.7% | 32.1% | 62.4% | 44.2% | 59.4% | 1,928 |
| idf 0.5 (provisional) | 68.3% | 38.7% | 36.4% | 72.3% | 48.6% | 68.7% | 1,930 |
| idf 1 (provisional) | 68.5% | 38.7% | 36.3% | 72.1% | 48.6% | 68.5% | 1,929 |
| idf 2 (provisional) | 68.0% | 37.8% | 36.1% | 72.1% | 49.0% | 68.9% | 1,929 |
| cap 6 + boost 2 + idf 0.5 (provisional) | 71.1% | 42.9% | 36.2% | 70.8% | 48.0% | 67.4% | 1,929 |
| cap 1 + boost 4 + idf 1 (provisional) | 81.1% | 59.0% | 31.7% | 62.2% | 44.2% | 59.0% | 1,929 |

By type (doc recall / all docs / fact recall / Hits@ctx):

| config | comparison (207) | inference (195) | temporal (125) |
|---|---|---|---|
| vector | 71.3 / 45.9 / 42.3 / 70.5 | 57.7 / 19.5 / 23.8 / 64.6 | 68.7 / 36.8 / 36.4 / 64.8 |
| meta | 74.0 / 50.7 / 46.9 / 76.8 | 60.2 / 22.6 / 25.7 / 66.7 | 75.1 / 44.8 / 42.9 / 72.8 |
| hybrid as built | 77.2 / 57.0 / 45.2 / 74.4 | 57.0 / 16.4 / 25.6 / 68.2 | 81.1 / 57.6 / 43.6 / 76.0 |
| cap 1 | 90.3 / 80.7 / 40.1 / 66.2 | 66.6 / 28.7 / 22.1 / 60.0 | 89.5 / 73.6 / 39.6 / 72.8 |
| cap 6 | 79.6 / 60.9 / 44.8 / 73.4 | 57.1 / 16.4 / 25.8 / 68.2 | 86.4 / 66.4 / 43.2 / 74.4 |
| boost 1 | 77.2 / 57.0 / 45.4 / 74.4 | 57.0 / 16.4 / 25.4 / 68.2 | 82.5 / 60.8 / 39.3 / 70.4 |
| boost 2 | 77.2 / 57.0 / 45.4 / 74.4 | 57.0 / 16.4 / 25.4 / 68.2 | 81.6 / 59.2 / 40.7 / 72.0 |
| cap 1 + boost 1 | 90.3 / 80.7 / 40.3 / 66.2 | 66.6 / 28.7 / 22.1 / 60.0 | 91.2 / 77.6 / 34.3 / 60.0 |
| idf 1 (provisional) | 74.3 / 50.7 / 42.1 / 73.9 | 55.3 / 15.9 / 25.3 / 67.2 | 79.5 / 54.4 / 43.9 / 76.8 |

**Picks.** By fact recall: cap → 6, boost → 2, cap + boost → cap 6 + boost 1, idf → 0.5, all three → cap 6 +
boost 2 + idf 0.5; **overall best: hybrid as built** (no change beats it). By all-docs: cap 1, boost 1, cap 1 +
boost 1 (overall), idf 1, cap 1 + boost 4 + idf 1.

What each change does:
- **cap** trades evidence for coverage. Every cap raises doc recall and all-docs (cap 1: +18 points) and lowers
  fact recall and Hits@ctx; the tighter the cap, the larger both effects. Cap 6 is a near no-op (−0.1 fact recall).
- **dates as boost** changes only temporal questions (others almost never name a date). There it raises all-docs
  (+3 points at boost 1) but lowers fact recall (43.6% → 39.3%): without the filter, entity chunks from other
  dates compete for the budget. The publication-cue parser removes every content-date miss (dates covering no
  gold article: 0.9% → 0.2% of tuning questions, 2.0% → 0% of the 150) but also drops some real publish dates:
  temporal tuning questions with a parsed date fall from 73.6% to 65.6%.
- **idf** lowers all-docs (42.1% → 38.7%) and fact recall slightly; it helps only temporal fact recall (+0.3).
  Down-weighting hub entities (Google) lets weakly linked chunks of rare names rank first. Provisional: with
  entity resolution the name list, and so the document frequencies, will change.

## 8. Final check on the 150 (run once)

Same table as step 1, plus fact recall. "best" is the primary pick (= hybrid as built); "alt" is the all-docs pick
(cap 1 + boost 1). Both were fixed on the tuning set before this run.

| type | strategy | doc recall | all docs | fact recall | Hits@ctx | Hits@4 | Hits@10 | context tokens |
|---|---|---|---|---|---|---|---|---|
| comparison (50) | vector | 65.7% | 36.0% | 42.3% | 72.0% | 52.0% | 68.0% | 1,908 |
| | hybrid = best | 76.0% | 54.0% | 42.0% | 72.0% | 58.0% | 66.0% | 1,926 |
| | meta | 67.3% | 40.0% | 46.0% | 74.0% | 58.0% | 68.0% | 1,934 |
| | alt (cap 1 + boost 1) | 85.7% | 72.0% | 42.0% | 64.0% | 46.0% | 60.0% | 1,934 |
| inference (50) | vector | 57.5% | 20.0% | 24.0% | 64.0% | 50.0% | 62.0% | 1,879 |
| | hybrid = best | 56.7% | 18.0% | 25.8% | 64.0% | 44.0% | 58.0% | 1,940 |
| | meta | 59.7% | 20.0% | 27.3% | 72.0% | 52.0% | 68.0% | 1,931 |
| | alt (cap 1 + boost 1) | 66.7% | 30.0% | 22.0% | 62.0% | 36.0% | 60.0% | 1,919 |
| temporal (50) | vector | 68.0% | 38.0% | 42.7% | 70.0% | 40.0% | 68.0% | 1,899 |
| | hybrid = best | 80.3% | 56.0% | 48.7% | 86.0% | 54.0% | 76.0% | 1,934 |
| | meta | 74.3% | 44.0% | 45.0% | 76.0% | 44.0% | 74.0% | 1,919 |
| | alt (cap 1 + boost 1) | 94.0% | 84.0% | 34.7% | 58.0% | 50.0% | 52.0% | 1,925 |
| **all (150)** | vector | 63.7% | 31.3% | 36.3% | 68.7% | 47.3% | 66.0% | 1,895 |
| | **hybrid = best** | 71.0% | 42.7% | 38.8% | 74.0% | 52.0% | 66.7% | 1,933 |
| | meta | 67.1% | 34.7% | 39.4% | 74.0% | 51.3% | 70.0% | 1,928 |
| | alt (cap 1 + boost 1) | 82.1% | 62.0% | 32.9% | 61.3% | 44.0% | 57.3% | 1,926 |

Paired (exact McNemar; fact recall: questions higher / lower):

| comparison | all docs | Hits@ctx | fact recall higher / lower |
|---|---|---|---|
| best vs vector | 26 / 9, p = 0.006 | 17 / 9, p = 0.17 | 24 / 14 |
| alt vs vector | 48 / 2, p < 0.001 | 8 / 19, p = 0.052 | 14 / 25 |
| alt vs hybrid | 29 / 0, p < 0.001 | 8 / 27, **p = 0.002** | 14 / 35 |

The 150 reproduce the tuning result: cap 1 + boost 1 puts every gold article in context for 62% of questions
(temporal 84%) but loses the gold sentence on 27 questions where the hybrid had it, gaining it on 8.

## 9. Reading (steps 2–3)

1. **The hybrid improves answers where it improves retrieval.** Temporal accuracy rises from 40% to 58%
   (13 vs 4, p = 0.049) and is now just under the 60% majority baseline; false refusals fall from 30% to 18%.
   Overall +4 points (72.5% vs 68.5%) and answerable +6 points are not significant at n = 200 / 150. Comparison
   stays at 48% (9 vs 9), still well below its 74% majority baseline: the hybrid finds more of the comparison
   articles (all docs 36% → 54%) but not more of their gold sentences (fact recall 42.3% → 42.0%).
2. **The four groups agree with the retrieval story but do not prove it.** In both discordant groups, the system
   with every gold article in context is the one that answers (73% vs 15%, 100% vs 44%).
3. **None of the three ranking fixes improves evidence retrieval.** Each trades gold sentences for more gold
   articles, or (idf) loses both. The selected configuration stays the step 1 hybrid. The real loss in step 1 —
   hub entities filling the budget from one article — is better addressed by choosing *which* chunk of an article
   enters the context (by vector similarity to the question, not by entity count) than by how many: cap 1 shows
   that more articles alone hurt. That is a ranking change, not built here.
4. **Fact recall is the better tuning target than all-docs** for this budget: all-docs can be pushed to 62% while
   the evidence in context falls. Step 2's group analysis used all-docs because that is what Phase 1 measured;
   later steps should tune on fact recall and confirm with answers.
5. **The metadata filter alone (meta) has the highest fact recall** on both sets (38.1% tuning, 39.4% on the 150)
   and the best Hits@10, but a lower all-docs than the hybrid. An answer run of meta would show whether the
   entity index adds anything over source/date filtering at the answer level; not run here.

Caveats: one seed, temperature-0 answers are not bit-for-bit reproducible across runs (Phase 1 section 3), the
group analysis is observational, and the IDF results are provisional until entity resolution.

---

# Step 4: does the entity index add value at the answer level?

`python -m redstring.evaluate --provider wandb --modes meta` (code commit `360a535`), same settings as the hybrid
run (W&B, gpt-oss-120b, temperature 0, reasoning low, vector answer prompt, 2,000 tokens). **meta** = vector ranking
with chunks from the parsed sources and dates first, then the rest; no entities. `scripts/phase3_answers.py hybrid
meta` and `vector meta`; files `results/dev_wandb_meta-2000_t0_n200.json`, `results/phase3_answers_meta_vs_*.json`.

## 10. Results

| subset | n | vector-2000 | hybrid-2000 | meta-2000 | meta vs vector (only vector / only meta), p | meta vs hybrid (only hybrid / only meta), p |
|---|---|---|---|---|---|---|
| comparison | 50 | 48.0% (34–62) | 48.0% (34–62) | 54.0% (40–68) | 0 / 3, 0.25 | 7 / 10, 0.63 |
| inference | 50 | 96.0% (90–100) | 96.0% (90–100) | 92.0% (84–98) | 2 / 0, 0.50 | 2 / 0, 0.50 |
| temporal | 50 | 40.0% (26–54) | 58.0% (44–72) | 60.0% (46–74) | 2 / 12, **0.013** | 5 / 6, 1.0 |
| null | 50 | 90.0% (80–98) | 88.0% (78–96) | 88.0% (78–96) | 1 / 0, 1.0 | 2 / 2, 1.0 |
| answerable | 150 | 61.3% (53–69) | 67.3% (59–75) | 68.7% (61–76) | 4 / 15, **0.019** | 14 / 16, 0.86 |
| all | 200 | 68.5% (62–75) | 72.5% (66–79) | **73.5% (68–80)** | 5 / 15, **0.041** | 16 / 18, 0.86 |

False refusals (answerable): vector 30.0%, hybrid 18.0%, meta 22.7%. Meta cost $0.071 at list prices (96 new
calls; the rest had the vector run's exact prompt). Context tokens per question 1,927.

Four groups, meta vs hybrid (every gold article in context; association only):

| group | n | hybrid | meta |
|---|---|---|---|
| A: both | 43 | 79.1% (34/43) | 81.4% (35/43) |
| B: only meta | 9 | 22.2% (2/9) | 77.8% (7/9) |
| C: only hybrid | 21 | 66.7% (14/21) | 33.3% (7/21) |
| D: neither | 77 | 66.2% (51/77) | 70.1% (54/77) |

**Reading.** No: at the answer level the entity index adds nothing over source/date filtering. Meta matches the
hybrid (73.5% vs 72.5%, 18 vs 16 discordant) and is the one of the two that beats vector significantly. The
hybrid's extra article coverage (group C, 21 questions) did not turn into answers there as often as meta's
smaller coverage gain (group B, 9).

---

# Step 5: two-stage chunk selection (no LLM calls)

`Config(mode="twostage", articles=N, per_article=M)`: stage 1 takes the articles of entity-linked chunks that pass
the source/date filter, ranked by the distinct question entities they name, then by their best chunk's similarity;
the top N stay (0 = all). Stage 2 takes from each its M chunks most similar to the question (any chunk of the
article, linked or not), orders all of them by similarity, then fills with vector results. `python -m
redstring.entity_retrieval --tune-twostage` / `--final-twostage`; files `results/phase3_twostage_tuning.json`,
`results/phase3_twostage_final.json`. Selection by fact recall.

## 11. Results

Grid: N ∈ {2, 3, 4, 5, 6, 8} × M ∈ {1, 2, 3, 4, 6} first. The best (8, 6) was on the grid edge, so N = 10, 12,
16 and M = 8 were added; the best (16, 6) was on the edge again, so N = 24 and "all" were added. Fact recall
plateaus from N = 16 (tuning set, all 527):

| N \ M | 1 | 2 | 3 | 4 | 6 | 8 |
|---|---|---|---|---|---|---|
| 2 | 35.0 | 36.0 | 37.4 | 38.0 | 36.0 | 36.0 |
| 4 | 35.6 | 36.0 | 35.1 | 35.7 | 37.8 | 37.8 |
| 8 | 35.1 | 33.9 | 35.6 | 36.3 | 38.5 | 38.5 |
| 12 | 32.4 | 34.5 | 36.2 | 36.8 | 39.2 | 39.2 |
| 16 | 31.8 | 34.6 | 36.4 | 37.0 | 39.4 | 39.3 |
| all | 31.9 | 34.9 | 36.5 | 37.2 | **39.4** | 39.4 |

Winner: all candidate articles, at most 6 chunks each, by similarity (`twostage[articles=0,per_article=6]`). In
effect "vector search restricted to the entity-linked, source/date-filtered articles": which articles rank first no
longer matters.

| set | strategy | doc recall | all docs | fact recall | Hits@ctx | Hits@4 | Hits@10 | tokens |
|---|---|---|---|---|---|---|---|---|
| tuning (527) | vector | 65.6% | 34.0% | 34.1% | 67.0% | 45.7% | 64.5% | 1,899 |
| | meta | 69.1% | 38.9% | 38.1% | 72.1% | 50.1% | 69.4% | 1,928 |
| | hybrid | 70.6% | 42.1% | 37.5% | 72.5% | 49.0% | 69.4% | 1,929 |
| | **two-stage** | 71.1% | 42.3% | **39.4%** | 73.4% | 48.6% | 71.0% | 1,928 |
| **150, once** | vector | 63.7% | 31.3% | 36.3% | 68.7% | 47.3% | 66.0% | 1,895 |
| | hybrid | 71.0% | 42.7% | **38.8%** | 74.0% | 52.0% | 66.7% | 1,933 |
| | meta | 67.1% | 34.7% | 39.4% | 74.0% | 51.3% | 70.0% | 1,928 |
| | two-stage | 70.7% | 42.0% | 38.0% | 72.0% | 49.3% | 68.0% | 1,932 |

On the 150 by type, two-stage vs hybrid fact recall: comparison 41.3% vs 42.0%, inference 24.0% vs 25.8%,
temporal 48.7% vs 48.7%. Paired vs hybrid: all docs 10 / 11 (p = 1.0), Hits@ctx 8 / 11 (p = 0.65), fact recall
higher on 17 questions, lower on 19.

**Reading.** The +1.9-point tuning gain did not hold on the 150 (−0.8). Two-stage does not beat the hybrid on
fact recall, so **no answer run** (the step's condition). Choosing chunks by similarity instead of entity count
helps on the tuning set's comparison and temporal questions (+2.5 and +4.8 points) and nowhere on the 150.

---

# Step 6: LLM question decomposition

`src/redstring/decompose.py`. One call per question: W&B `openai/gpt-oss-120b`, temperature 0, reasoning low,
prompt `decompose-v1` (`decompose_prompt_sha256` 0186b0f7…), JSON reply, cached like every call. It returns 1–3
sub-queries, each with its entities, source names and dates labelled `publish` or `content`. Mapping: entities go
through the step 1 linker against the claim-entity index; sources through the source parser; only `publish`
dates become windows (day ±1, month, or range). Retrieval: each sub-query is run through a base retriever on its
own share of the budget (2,000 / number of sub-queries; chunks already taken are skipped); leftover budget is
filled with vector results for the whole question. A reply that does not parse falls back to the base retriever
on the question (0 cases).

The base retriever was a tuning choice: step 5's tuning winner (two-stage) did not hold on the 150, so hybrid,
meta and two-stage were all tried under decomposition on the tuning set, by fact recall.

## 12.1 Parse check: 20 tuning questions (7 comparison, 7 inference, 6 temporal)

Output: `.redstring/decomp_check20.txt` (`python -m redstring.decompose --check 20`).

- **Splits and sources: right in all 20.** Every comparison and temporal question got one sub-query per article
  it names, each with the right outlet; short names map ("Business Today", "Live Science", "CNBC").
- **Dates: right in all 20.** All 10 dated temporal sub-queries were labelled `publish` with the right day,
  including ISO dates in the question; the one content date ("banned ... in 1999") was labelled `content`.
- **The model inserts its own guess of the answer** into 3 of 7 inference questions: "Google" (right), "China"
  (right), and "Apple" for an antitrust suit that is Google's (wrong). A wrong guess steers that sub-query's
  vector search; with the meta base it does not filter anything, but it is closed-book knowledge entering
  retrieval.
- **Single broad sub-query for multi-outlet inference questions** (3 of 7): "individual facing criminal trial ...
  reported by TechCrunch, The Verge and CNBC" becomes one sub-query with three sources rather than one per
  report.
- **Entities missing from the claim-entity index** (6 of 20 questions): A.J. Dillon, Samaje Perine, Derrick
  Henry, Scharff/Dimon/Moynihan/Citigroup, Falun Gong, Jane Street. A graph coverage gap, not a parse error.
- **Generic phrases and outlets as entities** (6 of 20): "news publisher", "aquatic organisms", "Inflammation in
  dogs", "Sporting News", "Music Business Worldwide". Harmless (they link to nothing).
- **Premise copied into sub-queries**: "claims Google's behaviour ... is supportive" keeps the question's possibly
  false claim in the search text. No visible harm.

Over all 527 tuning questions: 0 parse failures; 127 questions got 1 sub-query, 329 got 2, 71 got 3.

## 12.2 Tuning (527 questions)

| strategy | doc recall | all docs | fact recall | Hits@ctx | Hits@4 | Hits@10 |
|---|---|---|---|---|---|---|
| meta (no decomposition) | 69.1% | 38.9% | 38.1% | 72.1% | 50.1% | 69.4% |
| hybrid (no decomposition) | 70.6% | 42.1% | 37.5% | 72.5% | 49.0% | 69.4% |
| decomp + hybrid | 81.4% | **61.5%** | 47.1% | 78.4% | 52.8% | 75.3% |
| **decomp + meta** | 80.8% | 59.4% | **50.0%** | **82.2%** | **54.1%** | **80.1%** |
| decomp + two-stage | 79.7% | 57.3% | 49.3% | 81.2% | 52.8% | 78.9% |

By type, fact recall, decomp + meta vs meta: comparison 64.7% vs 46.9%, inference 32.6% vs 25.7%, temporal 52.5%
vs 42.9%. Winner: **decomp + meta**. Decomposition cost on the tuning set: 219,336 prompt + 120,596 completion
tokens, $0.105 (527 calls).

## 12.3 Retrieval, once on the 150

| type | strategy | doc recall | all docs | fact recall | Hits@ctx | Hits@4 | Hits@10 | tokens |
|---|---|---|---|---|---|---|---|---|
| comparison (50) | vector | 65.7% | 36.0% | 42.3% | 72.0% | 52.0% | 68.0% | 1,908 |
| | hybrid | 76.0% | 54.0% | 42.0% | 72.0% | 58.0% | 66.0% | 1,926 |
| | meta | 67.3% | 40.0% | 46.0% | 74.0% | 58.0% | 68.0% | 1,934 |
| | **decomp + meta** | **91.0%** | **80.0%** | **63.0%** | **88.0%** | 58.0% | **84.0%** | 1,935 |
| inference (50) | vector | 57.5% | 20.0% | 24.0% | 64.0% | 50.0% | 62.0% | 1,879 |
| | hybrid | 56.7% | 18.0% | 25.8% | 64.0% | 44.0% | 58.0% | 1,940 |
| | meta | 59.7% | 20.0% | 27.3% | 72.0% | 52.0% | 68.0% | 1,931 |
| | **decomp + meta** | 58.7% | 20.0% | **34.5%** | **74.0%** | 52.0% | 68.0% | 1,935 |
| temporal (50) | vector | 68.0% | 38.0% | 42.7% | 70.0% | 40.0% | 68.0% | 1,899 |
| | hybrid | 80.3% | 56.0% | 48.7% | **86.0%** | **54.0%** | 76.0% | 1,934 |
| | meta | 74.3% | 44.0% | 45.0% | 76.0% | 44.0% | 74.0% | 1,919 |
| | **decomp + meta** | **86.7%** | **62.0%** | **52.0%** | 80.0% | 50.0% | **78.0%** | 1,915 |
| **all (150)** | vector | 63.7% | 31.3% | 36.3% | 68.7% | 47.3% | 66.0% | 1,895 |
| | hybrid | 71.0% | 42.7% | 38.8% | 74.0% | 52.0% | 66.7% | 1,933 |
| | meta | 67.1% | 34.7% | 39.4% | 74.0% | 51.3% | 70.0% | 1,928 |
| | **decomp + meta** | **78.8%** | **54.0%** | **49.8%** | **80.7%** | **53.3%** | **76.7%** | 1,928 |

Paired, all 150: vs vector all docs 44 / 10 (p < 0.001), Hits@ctx 24 / 6 (p = 0.001), fact recall higher on 53
questions, lower on 8; vs hybrid all docs 30 / 13 (p = 0.014), Hits@ctx 19 / 9 (p = 0.087), fact recall higher
51 / lower 17. The tuning gain holds (fact recall +11 points on both sets).

## 12.4 Answers on the 200

`python -m redstring.evaluate --provider wandb --modes decomp` (code commit `3061a29`); answer settings as before.
The context articles match the retrieval check for all 150. File `results/dev_wandb_decomp-2000_t0_n200.json`,
comparisons `results/phase3_answers_decomp_vs_*.json`.

| subset | n | vector-2000 | hybrid-2000 | meta-2000 | **decomp-2000** | decomp vs hybrid (only hybrid / only decomp), p | decomp vs vector, p | decomp vs meta, p |
|---|---|---|---|---|---|---|---|---|
| comparison | 50 | 48.0% (34–62) | 48.0% (34–62) | 54.0% (40–68) | **80.0% (68–90)** | 1 / 17, p < 0.001 | 2 / 18, p < 0.001 | 2 / 15, p = 0.002 |
| inference | 50 | 96.0% (90–100) | 96.0% (90–100) | 92.0% (84–98) | 94.0% (86–100) | 2 / 1, 1.0 | 3 / 2, 1.0 | 2 / 3, 1.0 |
| temporal | 50 | 40.0% (26–54) | 58.0% (44–72) | 60.0% (46–74) | **82.0% (70–92)** | 0 / 12, p < 0.001 | 1 / 22, p < 0.001 | 3 / 14, p = 0.013 |
| null | 50 | 90.0% (80–98) | 88.0% (78–96) | 88.0% (78–96) | 90.0% (80–98) | 1 / 2, 1.0 | 2 / 2, 1.0 | 1 / 2, 1.0 |
| answerable | 150 | 61.3% (53–69) | 67.3% (59–75) | 68.7% (61–76) | **85.3% (79–91)** | 3 / 30, p < 0.001 | 6 / 42, p < 0.001 | 7 / 32, p < 0.001 |
| **all** | 200 | 68.5% (62–75) | 72.5% (66–79) | 73.5% (68–80) | **86.5% (82–91)** | 4 / 32, p < 0.001 | 8 / 44, p < 0.001 | 8 / 34, p < 0.001 |

Exact p: decomp vs hybrid on all 200, 1.9 × 10⁻⁶; vs vector, 4 × 10⁻⁷. Majority baselines: comparison 74%,
temporal 60%, null 100%; decomposition is the first system above majority on comparison and temporal.

| | vector | hybrid | meta | decomp |
|---|---|---|---|---|
| false refusals (answerable 150) | 30.0% | 18.0% | 22.7% | **2.0%** |
| null accuracy (50) | 90.0% | 88.0% | 88.0% | 90.0% |
| answer tokens (prompt + completion, 200 q) | 426,325 + 9,470 | 432,715 + 9,836 | 431,849 + 9,850 | 431,789 + 10,531 |
| decomposition tokens (200 q) | — | — | — | 83,179 + 46,281 |
| cost at list prices, 200 q | $0.070 | $0.071 | $0.071 | $0.071 + $0.040 = $0.111 |
| **added cost per question** | | | | **$0.00020** (416 prompt + 231 completion tokens), +57% |

Four groups, decomp vs hybrid (every gold article in context; association only):

| group | n | hybrid | decomp |
|---|---|---|---|
| A: both | 51 | 70.6% (36/51) | 86.3% (44/51) |
| B: only decomp | 30 | 30.0% (9/30) | **83.3% (25/30)** |
| C: only hybrid | 13 | 92.3% (12/13) | 92.3% (12/13) |
| D: neither | 56 | 78.6% (44/56) | 83.9% (47/56) |

**Not majority guessing.** Of the 29 comparison and temporal questions decomp gets right and the hybrid does not,
21 were hybrid refusals. Decomp's comparison answers are 31 Yes / 19 No (gold 37 / 13), and it gets more
gold-"No" questions right than the hybrid (comparison 11/13 vs 8/13; temporal 14/20 vs 8/20), so the gain is not
a shift towards the majority label.

## 13. Where Phase 3 retrieval stands

1. **Decomposition is the large win**: +18 points over vector-2000 and +14 over the hybrid on all 200, all of it
   on comparison (+32 vs the hybrid) and temporal (+24); inference and null unchanged. One sub-query per article
   with that article's outlet and publish date is what the multi-article questions needed; splitting the budget
   evenly guarantees each article gets context instead of one article filling it.
2. **The claim graph is not on the winning path.** The best base retriever under decomposition is meta, which
   uses sources and dates but no entities (decomp + hybrid has the best all-docs, 61.5% on tuning, but lower fact
   recall). At the answer level the entity index added nothing over the source/date filter (step 4), and better
   chunk selection inside entity-linked articles did not hold up (step 5). So far the graph's value for
   MultiHop-RAG retrieval is not shown; what helps is parsing the question well (sources, publish dates,
   per-article sub-queries).
3. **Group A improves too** (70.6% → 86.3% with every gold article present in both): decomposition also helps
   once the articles are in context — more of the gold sentences (fact recall +11 points) and a context grouped by
   sub-query.
4. **Open risks**: the decomposer sometimes writes its guess of the answer into inference sub-queries (3 of 7
   checked); all four answer runs are single temperature-0 runs on one seed; the comparison set is 200 questions.
   The test split is still untouched.
5. **Next**, for discussion before building: entity resolution (planned) would mainly serve the graph path, which
   currently adds nothing at the answer level; an answer run of decomp + hybrid (better all-docs) would show
   whether entities help *under* decomposition; the comparison questions' remaining errors (10 of 50) are the
   place to look for what the graph could still add.

---

# Closing Phase 3

## 14. Decomposer leakage: prompt v2 and an entity check

The v1 decomposer wrote its own guess of the answer into sub-queries (section 12.1). Two changes (code commit
`270bf00`):

- **Prompt `decompose-v2`** (`decompose.SYSTEM_V2`): v1 plus "Use only words, names, outlets and dates that appear
  in the question. Never add a name, an answer or a fact that is not in the question, even if you think you know
  it. Where the question describes someone or something without naming it, keep the description and do not name
  it." Entities must be "copied exactly as written" in the question. v1 is kept (and cached) for reproducibility.
- **Check** `decompose.leaked_entities`: flags any sub-query entity whose normalised words do not appear, as whole
  words, in the normalised question. Recorded per row in the retrieval results; `python -m redstring.decompose
  --leaks` counts it for both prompts on the frozen 200 (`results/phase3_decomp_leaks.json`).

Flagged sub-queries on the frozen 200 (all 4 types):

| prompt | sub-queries | flagged sub-queries | flagged entities | questions flagged | by type (comp / inf / temp / null) | parse failures |
|---|---|---|---|---|---|---|
| v1 | 376 | **37** | 42 | 25 | 0 / 20 / 2 / 3 | 0 |
| v2 | 378 | **1** | 1 | 1 | 0 / 0 / 0 / 1 | 0 |

What v1's flags were: 23 questions with a guessed answer (20 inference: "Sam Bankman-Fried" ×9, "Google" ×6,
"Apple" ×2, "Taylor Swift", "OpenAI", "Meta"; 3 null: "Mark Zuckerberg", "Dunkin'", iPhone 14 model names) and 2
temporal misspellings of names in the question ("Sam Bankin-Fried", "Travis Kelke"). v2's single flag is also a
misspelling ("Michelle Gess" for "Michelle Gass"), not a guess. So 40% of v1's inference questions carried a guessed
answer into retrieval; v2 carries none.

Retrieval once on the 150 (`python -m redstring.decompose --final --prompt v2`, `results/phase3_decomp_v2_final.json`):

| prompt | doc recall | all docs | fact recall | Hits@ctx | Hits@4 | Hits@10 | tokens |
|---|---|---|---|---|---|---|---|
| v1 | 78.8% | 54.0% | 49.8% | 80.7% | 53.3% | 76.7% | 1,928 |
| v2 | 80.3% | 54.7% | 49.8% | 82.0% | 51.3% | 76.7% | 1,931 |

By type v2 vs v1: comparison fact recall 61.7% vs 63.0%, inference 35.7% vs 34.5% (Hits@ctx 82% vs 74%), temporal
52.0% vs 52.0%. v2 vs hybrid, paired: all docs 29 / 11 (p = 0.006), fact recall higher 55 / lower 19.

Answers on the 200 (`--modes decomp2`, file `results/dev_wandb_decomp2-2000_t0_n200.json`,
`results/phase3_answers_decomp2_vs_decomp.json`):

| subset | n | decomp v1 | **decomp v2** | only v1 / only v2 | p |
|---|---|---|---|---|---|
| comparison | 50 | 80.0% (68–90) | 74.0% (62–86) | 4 / 1 | 0.38 |
| inference | 50 | 94.0% (86–100) | 96.0% (90–100) | 0 / 1 | 1.0 |
| temporal | 50 | 82.0% (70–92) | 74.0% (62–86) | 5 / 1 | 0.22 |
| null | 50 | 90.0% (80–98) | 92.0% (84–98) | 1 / 2 | 1.0 |
| answerable | 150 | 85.3% (79–91) | 81.3% (75–87) | 9 / 3 | 0.15 |
| all | 200 | 86.5% (82–91) | 84.0% (78–89) | 10 / 5 | 0.30 |

False refusals: v1 2.0%, v2 6.0%. Decomposition cost on the 200: v2 95,979 + 45,274 tokens, $0.042.

**Reading.** The leak did not buy v1 any accuracy: on the 25 questions v1 flagged, v1 answered 22 right and v2 23.
The −2.5 points overall is not significant (10 vs 5) and sits on comparison and temporal, where v1 had no guesses;
there the prompt change only rewords sub-queries (the context articles are the same on 20 of 50 comparison and 22
of 50 temporal questions). This is prompt sensitivity of a single temperature-0 run, and the ±4-point spread is the
honest uncertainty of these numbers. v2 is the version kept: it is the one whose retrieval uses only the question.

## 15. Ablation: decomposition + hybrid base

Reported only; the selection (meta base, chosen on the tuning set in 12.2) does not change. Same v2 decomposition,
hybrid base per sub-query (`--modes decomp2_hybrid`, `results/dev_wandb_decomp2_hybrid-2000_t0_n200.json`).

| subset | n | vector-2000 | hybrid-2000 | decomp v2 + meta | decomp v2 + hybrid | + hybrid vs vector (only vector / only it), p | + hybrid vs hybrid (only hybrid / only it), p | + hybrid vs + meta (only meta / only hybrid), p |
|---|---|---|---|---|---|---|---|---|
| comparison | 50 | 48.0% | 48.0% | 74.0% (62–86) | 68.0% (56–82) | 2 / 12, 0.013 | 3 / 13, 0.021 | 4 / 1, 0.38 |
| inference | 50 | 96.0% | 96.0% | 96.0% (90–100) | 96.0% (90–100) | 2 / 2, 1.0 | 1 / 1, 1.0 | 0 / 0, 1.0 |
| temporal | 50 | 40.0% | 58.0% | 74.0% (62–86) | 70.0% (58–82) | 2 / 17, < 0.001 | 2 / 8, 0.11 | 4 / 2, 0.69 |
| null | 50 | 90.0% | 88.0% | 92.0% (84–98) | 88.0% (78–96) | 2 / 1, 1.0 | 1 / 1, 1.0 | 2 / 0, 0.5 |
| answerable | 150 | 61.3% | 67.3% | 81.3% (75–87) | 78.0% (71–85) | 6 / 31, < 0.001 | 6 / 22, 0.004 | 8 / 3, 0.23 |
| all | 200 | 68.5% | 72.5% | **84.0% (78–89)** | 80.5% (75–86) | 8 / 32, < 0.001 | 7 / 23, 0.005 | 10 / 3, 0.09 |

False refusals: + meta 6.0%, + hybrid 6.7%. Same context articles on 76 of 200 questions.

Four groups, + meta vs + hybrid (every gold article in context; association only):

| group | n | decomp v2 + meta | decomp v2 + hybrid |
|---|---|---|---|
| A: both | 79 | 79.7% (63/79) | 77.2% (61/79) |
| B: only + hybrid | 5 | 80.0% (4/5) | 60.0% (3/5) |
| C: only + meta | 3 | 66.7% (2/3) | 66.7% (2/3) |
| D: neither | 63 | 84.1% (53/63) | 81.0% (51/63) |

**Reading.** Putting the entity index back under decomposition does not help: 3.5 points lower (10 vs 3 discordant,
p = 0.09), lower on comparison, temporal and null, equal on inference. Once the question is decomposed the two
bases bring every gold article for almost the same questions (A + C vs A + B: 82 vs 84). A likely reason, not
tested separately: the hybrid's entity-first ordering spends each sub-query's budget on chunks less similar to it
(meta had the higher fact recall on the tuning set, 50.0% vs 47.1%).

## 16. Selected system

**Decomposition (prompt `decompose-v2`) + meta base**, `python -m redstring.evaluate --provider wandb --modes
decomp2`:

1. One call per question (W&B `openai/gpt-oss-120b`, temperature 0, reasoning low, JSON, cached) returns 1–3
   sub-queries, each with entities, outlets and publish/content dates taken only from the question.
2. Each sub-query gets 2,000 / n tokens: vector search over chunks, with chunks from the sub-query's outlets and
   publish-date windows ranked first (no entities used). Leftover budget: vector search on the whole question.
3. Same answer prompt and settings as vector-2000.

**Why this one.** Decomposition was the only change that moved answer accuracy by more than noise (sections 12–14).
Among bases under decomposition, meta had the best fact recall on the 527 tuning questions (50.0% vs 49.3%
two-stage, 47.1% hybrid; 12.2); the choice was made there, before any answer run, and the hybrid ablation on the
200 (section 15) agrees with it. Prompt v2 over v1: the same base and budget, but retrieval uses only the
question (section 14). Caveat: the base was chosen with v1 decompositions; v2 was not re-tuned.

**Final numbers** (frozen 200, single temperature-0 run, code commit `270bf00`):

| subset | n | vector-2000 | hybrid-2000 | **selected** | selected vs vector (only vector / only selected), p | selected vs hybrid, p |
|---|---|---|---|---|---|---|
| comparison | 50 | 48.0% (34–62) | 48.0% (34–62) | **74.0% (62–86)** | 2 / 15, 0.002 | 3 / 16, 0.004 |
| inference | 50 | 96.0% (90–100) | 96.0% (90–100) | 96.0% (90–100) | 2 / 2, 1.0 | 1 / 1, 1.0 |
| temporal | 50 | 40.0% (26–54) | 58.0% (44–72) | **74.0% (62–86)** | 1 / 18, < 0.001 | 0 / 8, 0.008 |
| null | 50 | 90.0% (80–98) | 88.0% (78–96) | 92.0% (84–98) | 1 / 2, 1.0 | 0 / 2, 0.5 |
| answerable | 150 | 61.3% (53–69) | 67.3% (59–75) | **81.3% (75–87)** | 5 / 35, 1.4 × 10⁻⁶ | 4 / 25, 1 × 10⁻⁴ |
| all | 200 | 68.5% (62–75) | 72.5% (66–79) | **84.0% (78–89)** | 6 / 37, 1.6 × 10⁻⁶ | 4 / 27, 3.4 × 10⁻⁵ |

Retrieval on the 150: doc recall 80.3%, all gold articles 54.7%, fact recall 49.8%, Hits@ctx 82.0% (vector 63.7 /
31.3 / 36.3 / 68.7). False refusals 6.0% (vector 30.0%, hybrid 18.0%). Cost for the 200: answers $0.071 +
decomposition $0.042 = $0.113, i.e. $0.0002 per question added (+59%). Comparison is at its majority baseline
(74%) and temporal above its own (60%). The v1 run (86.5%, section 12.4) is within noise of this and is superseded
because its retrieval used guessed answers.

## 17. What the graph did and didn't add

**The claim-graph entity index adds no answer value on MultiHop-RAG.** Every comparison on the frozen 200 says so:

- Without decomposition: hybrid (entities + source/date) 72.5% vs meta (source/date only) 73.5%, 16 vs 18
  discordant, p = 0.86 (section 10).
- With decomposition: + hybrid 80.5% vs + meta 84.0%, 3 vs 10, p = 0.09 (section 15).
- Better chunk choice inside entity-linked articles (two-stage) gained on the tuning set and lost on the 150
  (section 11). Ranking fixes on the entity index (cap, date boost, IDF) did not beat the plain hybrid (section 8).

What it did add: at the retrieval level the hybrid puts every gold article in context more often than vector
(42.7% vs 31.3%, p = 0.006), and under decomposition it has the best all-docs on the tuning set (61.5%). That
coverage did not turn into answers, because the extra articles came with fewer of the gold evidence sentences
(fact recall).

**Why.** MultiHop-RAG's "multi-hop" is **multi-article, not relation chains**. A comparison or temporal question
names its articles directly, by outlet, publish date and topic ("Did the TechCrunch report on October 7 ... and
The Verge report ..."); an inference question describes one person or company across several reports. None needs
to follow an edge A → B → C from one fact to the next, which is what a graph of claims is for. What the questions
need is (1) one search per named article, (2) that article's outlet and date as a filter, (3) a fair share of the
context budget for each. Decomposition plus metadata does all three; entity links only re-find articles that
outlet + date + topic similarity already find, and the claims cover only 14.5% of the gold evidence facts
(Phase 2), so most of the time they cannot find the fact itself. The 23 v1 decompositions that named the
answer (section 14) show the other half: on inference questions the entity that would matter is the answer,
which a question-side entity lookup cannot know.

So on this benchmark the graph's value is not shown, and Phase 3 does not claim any. Testing whether it helps
needs questions that chain relations across documents (e.g. "the CEO of the company that acquired X"), not
MultiHop-RAG. Test split untouched throughout Phase 3.
