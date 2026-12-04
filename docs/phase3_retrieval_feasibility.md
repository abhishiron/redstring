# Phase 3 step 1: retrieval feasibility (MultiHop-RAG dev, no LLM calls)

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
   article and content dates ("as of July 2023") are mistaken for publish dates. Entity resolution (aliases such as SBF) matters less here: of 31 questions with no linked entity,
   most are inference questions that name no entity at all.

Caveats: 150 questions, one seed; entity names come from claims that cover 14.5% of gold facts, but the
mention index searches all chunks, so linking quality depends on the name list, not on claim coverage. No
answer accuracy was measured; this is retrieval only.
