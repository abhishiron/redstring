# Phase 5 design, part 1: fixing what user testing found

Status: **draft, waiting for approval.** Step 1 (the regression harness, no fixes) is built and run; this document is
step 2. Nothing below is implemented yet.

Rules carried over: W&B Inference `openai/gpt-oss-120b`, temperature 0, everything cached, for every evaluation; the
MultiHop-RAG test split is never touched; every change sits behind a setting, so v0.1 behaviour stays reproducible;
commit locally, push only when asked, and check CI after every push.

**Measuring.** Rounds 1–2 (26 questions) are the design set: the fixes are built while looking at them, so they can
show regressions but not that a fix works. Success is judged once, at the end of the phase, on the sealed Round 3,
together with no regressions on Rounds 1–2 and on the 200-question MultiHop-RAG benchmark (section 8).

## 1. Step 1: what was built and what it shows

**Harness.** `research/eval_sets/northstar/` holds the 26 corpus documents (byte-identical to the user-testing copy;
the dataset README is kept beside the corpus and not indexed), the 26 questions with corrected expected answers,
evidence lines, round scores and failure tags, the two round reports and the recorded Round 2 outputs.
`python -m research.northstar run --name X` asks all 26 through the public `Redstring.ask` and saves the answer,
context, citations, sub-queries, usage, cost and the citation check for each question (`results/northstar/X.json`).

**Round 1 data.** The report gives the questions verbatim, a summary of each answer, scores and evidence files, but
no failure tags and no raw answers or contexts. Tags were derived from each test's "Limitations" text with the
Round 2 categories and are marked as derived; the verdict follows the Round 2 rubric (pass ≥ 8). The expected
answers were checked line by line against the documents. Corrections: Test 2's draft proposal is a trial default
"for all new tenants", not for all tenants (23 L11); Test 11's premise is false (no pilot or cost was ever
approved), and its evidence list lacked 08 L12; Test 9's lacked 19, 23 and 25; Test 4's research note (29 Aug)
predates the incident (8 Sep), so it records the chosen approach, not the incident fix. Derived tags: citation
(1, 3, 4, 11), reasoning (3, 4, 7, 9), calibration (2, 6, 7); Test 7 is the only one below 8 (4/10, reasoning).

**Citation check** (`research/citecheck.py`, local, no LLM). Each answer sentence with `[n]` (or, without one, the
citations at the end of its paragraph) is checked: do its key items (numbers, names, dates, quoted phrases) occur in
the cited passages, header included? Differences and relative changes of numbers in the cited passages count as
supported, so arithmetic is not flagged. For an unsupported sentence it lists the other context passages that contain
every missing item (re-cite candidates).

Agreement with Round 2 (on the recorded Groq outputs; human label = the report's "citations are not claim-level":
Tests 12, 13, 15, 21, 22):

| | flagged by the check | not flagged |
|---|---|---|
| human: citation problem | 12, 13 | 15, 21, 22 |
| human: no citation problem | — | 10 tests |

12 / 15 agree, **no false flags**, 2 of 5 problems found; Spearman between a test's unsupported-sentence share and its
Round 2 evidence score −0.41 (the right sign, n = 15). The three misses are paraphrases: "was renamed" for "agreed to
rename" (15), "could produce misleading reports" cited to a passage on the same topic (21), "the default for new
tenants" added to a January fact (22). A word check cannot see those; they need an entailment judgement (section 3).
Both flags are real: Test 13's "not part of the Core MVP" is cited to [2][9], which don't contain it, and the check
proposes [6] (`04_feb_decisions`, D-015), the passage that does.

**Same-provider baseline: v0.1 on W&B** (`results/northstar/v0.1_wandb.json`, 26 new answers, $0.017):

| | Round 1 (11) | Round 2 (15) | all 26 |
|---|---|---|---|
| every gold file in context | 9 | 10 (Groq: 10) | 19 |
| gold files in context that the answer cites | 21 / 27 | 29 / 40 (Groq: 28 / 40) | 50 / 67 = 75% |
| answers citing every in-context gold file | 7 | 7 (Groq: 7) | 14 |
| cited sentences: supported / unsupported / no key items | | | 67 / 5 / 14 (55 sentences uncited) |
| invalid citation numbers | | | 0 |
| context | | | 14.1 passages from 10.3 files, 2,188 prompt tokens |

The W&B answers were not yet scored with the rubric (see section 7). What they show at a glance:

- **Test 7 reproduces on W&B:** "The December 2 meeting did not make any decisions on those items", from the 18 Nov
  "no decisions yet" and the 28 Nov draft. Same wrong inference, other provider.
- **Evidence in context but unused:** Test 9 has the 18 Nov update (customer SMS disabled in production) in context
  and does not use it; Test 21 again omits that the ETA discovery spike is only proposed; Test 23 again misses
  Priya's acceptance role (02 L24 in context; 22 and 19 not retrieved). A quarter of the in-context gold files go
  uncited, on both providers.
- **Status blur:** Test 2 ends "the current, approved configuration is a 60-second default for all tenants" right
  after saying Harborline runs at 30 s.
- **Units:** Test 17 now says "+0.1 percentage points" but still reports "+3.5 %" with no word that the absolute
  cost change cannot be computed.
- Retrieval: the same files are missing as on Groq (Test 23: the ownership table; Test 1: the January kickoff;
  Test 25: the draft), plus the September and November records for Test 11.

## 2. How settings keep v0.1 reproducible

One mechanism for all the fixes in this document:

- **Answer side:** `Redstring.ask(..., profile="v0.1" | "v0.2", **overrides)` and the same on the CLI
  (`--profile`, and one flag per fix, e.g. `--no-verify-citations`). A profile is a frozen dict of named settings
  (`verify_citations`, `context_order`, `evidence_first`, `answer_prompt`, `recency_boost`, `temporal_note`). `v0.1`
  is exactly today's behaviour and stays the default until the end of the phase; switching the default to `v0.2` is
  a release decision for you. Every prompt change gets a new prompt version (`answer-cited-v2`, ...), and the cache
  key already contains the prompt version and the exact messages, so v0.1 replies are never overwritten or reused
  by mistake.
- **Index side:** chunking is a property of the index. The store's `meta` table gets a `chunker` key (`words-v1` =
  today's 100-word / 20-overlap windows, `sentences-v2` = section 6). An existing index without the key is read as
  `words-v1`, so every v0.1 index opens unchanged. `redstring index <folder> --chunker sentences-v2` builds a new
  index; opening an index with a different chunker than asked for raises the existing "built with other settings,
  delete it and index again" error. `.redstringignore` changes which files are indexed, not how; with no file, scan
  is exactly as today.
- **Benchmark mode is pinned:** `style="label"` with `profile="v0.1"` and `chunker words-v1` is the frozen-200
  reproduction. The CI test that the label-mode messages are byte-identical to the Phase 3 benchmark code stays, and
  `research.phase4_repro` must still give 200 / 200 cache hits and 84.0% (section 8).

Each fix below is measured on its own (one setting on, rest v0.1) and in the combined `v0.2` profile.

## 3. Citation verification

**Problem.** Claims cited to a passage on the same topic that does not state them, while the passage that does is in
context (Round 2 Tests 13, 15, 21, 22, 12; Round 1 Tests 1, 3, 4). The most frequent defect in both rounds.

**Fix**, setting `verify_citations` (local, no extra call by default):

1. After the answer, run the citation check of section 1 (moved from `research/` into the package as
   `redstring/verify.py`) on every sentence.
2. **Supported:** keep. **Unsupported, and another context passage contains every missing item:** re-cite: replace
   the sentence's citation with the best such passage (the one also containing most of the sentence's other items;
   ties: the later-dated passage). **Unsupported, nothing in the context supports it:** keep the sentence and mark
   it `[unsupported]` in the text, and list it in `Answer.unsupported`. Never delete or reword a sentence: a silent
   edit is harder to trust than a visible mark.
3. **Weak citations** (a cited passage holding none of the sentence's items, e.g. six passages cited as a block):
   drop that number from the sentence when the remaining citations support it.
4. Optional setting `verify_citations="llm"`: one extra call that judges entailment for the sentences the word check
   cannot judge (no numbers or names: 14 of 86 cited sentences in the baseline), returning supported / unsupported /
   which passage supports it. Off by default (+1 call per question); measured, not shipped unless it earns its cost.

The answer prompt also changes (in `answer-cited-v2`, section 5): "cite the passage that states the fact, not one on
the same topic; one claim per sentence; cite each sentence."

**Expected effect.** Lexical: in the baseline, 4 of the 5 unsupported sentences have a re-cite candidate; after
re-citing, unsupported cited sentences should fall from 5 to about 1, plus marks where no passage supports a claim.
It will not fix paraphrase errors (Tests 15, 21, 22 type); only the LLM option can, and the prompt change may help.

**Measured by.** The word check cannot measure its own fix (it would pass by construction). Independent measures:
(a) an LLM entailment judge, run offline on every cited sentence of the baseline and of the candidate, as a metric
only (W&B gpt-oss-120b; it judges, it does not answer; agreement with the human Round 2 labels reported first), and
(b) the rubric's evidence score (0–3) on Rounds 1–2, and on Round 3 at the end. Also reported: re-cites, marks, and
how often a re-cite picked a passage that the judge says does not support the sentence (the fix's error rate).

## 4. Evidence use

**Problem.** Evidence the question needed was in context and unused: draft proposals, agenda items, caveats, the
latest status (Round 2 Tests 14, 18, 21, 23; Round 1 Test 9; baseline Test 9). In the baseline only 75% of the
in-context gold files are cited, and 12 of 26 answers leave at least one uncited. Contributing: 14 passages from 10
files in an order set by retrieval, overlapping chunks of the same document shown as separate passages (20 words
repeated), and passages that stop mid-sentence (09, 21, 23 end mid-sentence in their first chunk).

**Fix**, two settings, measured separately and together:

- `context_order="by_document"`: after retrieval and before packing, group the selected chunks by document; merge
  chunks of one document that overlap or touch into one passage (one header, joined text without the repeated
  words, the combined line range); order documents by date, oldest first, undated last; ties by best retrieval rank.
  Each header carries the document date (already there) and its source type ("planning draft, not approved").
  The token budget is applied to the same chunk selection as v0.1, so retrieval is unchanged and only presentation
  differs; merging frees the repeated words, which go to the next-ranked chunk.
- `evidence_first=True`: the answer prompt asks for two parts in one reply: `Evidence:` one line per relevant
  passage (number, date, what it says that bears on the question, including status words), then `Answer:` built
  from those lines only. The package shows only the answer part (`--show-evidence` prints both). One call, as now;
  about +150 completion tokens. If the reply has no `Answer:` part, the whole reply is shown (no failure).

**Expected effect.** More in-context gold files cited (Tests 9, 14, 18, 21, 23 type), fewer omissions of the latest
status, and fewer mid-sentence cuts. Risk: a date-sorted context puts the oldest documents first, which could pull
attention to superseded facts; the evidence list and the temporal rules (section 5) are meant to counter that, and
the measurement below would show it.

**Measured by.** Automatic, every run: share of in-context gold files cited (baseline 50 / 67) and answers citing
all of them (baseline 14 / 26); passages per context and prompt tokens. Rubric completeness score (0–2). On the
benchmark (section 8) for the ordering only, since it changes label-mode contexts too.

## 5. Answer rules

**Problems.** Proposals and approvals blurred (Round 2 Tests 14, 21; baseline Test 2); a pre-event document used as
the outcome of the event (Round 1 Test 7, reproduced on W&B); percent vs percentage points, and an absolute change
given without a baseline (Round 2 Test 17, baseline Test 17).

**Fix**, setting `answer_prompt="answer-cited-v2"` plus the `temporal_note` setting:

1. **Status.** "Keep each fact's status as the passage states it: proposed, recommended, tested, approved, shipped /
   live, deferred, rejected. Never upgrade it (a proposal is not a decision, a recommendation is not an
   implementation, a test is not a default). When a later passage changes a status, say which is the latest and
   when."
2. **Dates.** "A passage dated before an event cannot tell what happened at it. If the question asks about an event
   later than every passage, say the documents end on <date> and the outcome is not recorded, then give the latest
   known status." To make this checkable rather than left to the model:
   `temporal_note=True` adds one line at the top of the context, computed in code: "Latest passage date: 2026-11-28.
   The question mentions 2026-12-02, after every passage." The question's dates come from the decomposition reply
   (it already extracts dates and labels them publish / content); the note is only added when a question date is
   later than every passage's date. The context also states the latest document date in the whole index, so
   "current" has a reference point.
3. **Numbers.** "A change between two percentages is in percentage points; give the relative change separately and
   label it. Give an absolute change only when the passages give both values; otherwise say it cannot be computed
   and why. Show the values you computed from."

**Expected effect.** Test 7 abstains instead of concluding "no decisions" (the note gives the model the date
comparison that Test 8's question supplied by hand); Test 2 / 14 / 21 keep "proposed" and "approved" apart; Test 17
says the cost change has no baseline.

**Measured by.** Rubric factual and calibration scores on Rounds 1–2 (diagnostic) and Round 3 (decisive). Automatic
checks for the cases that are crisp: Test 7 / 6 / 8 must not state an outcome of the 2 Dec meeting; Test 17 must
say percentage point(s) and must flag the missing cost baseline; Test 3 / 18 differences in pp. These will be added
to `questions.json` as `checks` (regexes, reviewed by hand when they fire), so a rerun shows them at once. The
`temporal_note` fires (or not) deterministically, and how often it fires on the benchmark is reported.

## 6. Retrieval and indexing

Four independent settings:

- **Sentence-aware chunks (`chunker="sentences-v2"`).** Units are markdown blocks: a heading line, a bullet, a table
  row, or a sentence of a paragraph. Chunks are consecutive units up to 100 words, never cut inside a unit (a single
  unit over 150 words is cut at word boundaries, as today), overlapping by the last whole unit instead of 20 words;
  a chunk starts with its section heading when it is not the first chunk of the section (embedded text and
  context, not the cited line range). Positions (char and line ranges) stay exact. Effect: no passage ends in
  "A test using fake", qualifiers stay with their sentence.
- **Tables (part of `sentences-v2`).** A markdown table is chunked by rows, each chunk repeating the header row (and
  separator) above its rows, up to 100 words; `|` and `---` do not count as words. Today the ownership directory is
  two chunks, the second without its header, and the table's pipes take a third of each window. Effect expected on
  ownership questions (Round 2 Test 23, where the table was not retrieved, and Test 20); needs testing (Round 2
  hypothesis 5).
- **Recency boost (`recency_boost`).** For questions asking for the latest or current state ("latest", "current",
  "currently", "now", "as of the latest", "still", "most recent"; matched in code, not by the model), re-rank each
  sub-query's top 60: score = cosine + β × (document date rank among the candidates, 0 = oldest, 1 = newest), with β
  fixed in advance at 0.05 (about the cosine gap between neighbouring ranks here) and not tuned on Rounds 1–2.
  Undated chunks get 0. Effect: the latest status document wins near-ties (Round 1 Test 9: the 18 Nov update).
  Risk: the newest document is often the unapproved draft (28 Nov), so the boost brings drafts forward too; that is
  only safe together with the status rule (section 5), and Round 2 Test 25 ("do not substitute proposals") is the
  check.
- **`.redstringignore`.** gitignore-style file at the folder root: one pattern per line, `#` comments, `dir/` for
  folders, `*`, `**` and `?` globs (stdlib `fnmatch` on the relative path and each parent), `!` to re-include. Ignored
  files are skipped like hidden files and reported in `index` and `inspect` ("ignored: 1 file"). Effect: the
  dataset-README case (an undated meta-instruction file in the corpus) is handled by the user, not by copying files;
  the harness gets a variant corpus with the README present and ignored, which must index to the same 53 chunks.

**Measured by.** Retrieval only, no LLM: gold files in context (baseline 19 / 26 all) and their rank; for the
chunker, also chunks per document, passages ending mid-sentence (count by regex), and context tokens. Then answers,
as above. On the benchmark: section 8.

## 7. Grading Rounds 1–2

Rounds 1 and 2 were graded by Claude Code with the 0–10 rubric (factual 4, evidence 3, completeness 2, calibration
1). Plan: grade the W&B v0.1 baseline and each candidate profile with the same rubric and the corrected expected
answers, **blind**: for each question the grader sees the two answers as A and B in random order, with their
contexts, and scores each. Same disclosure as Round 2 (subjective diagnostic, grader had the documents). The
automatic metrics (sections 3–6) are computed for every run without grading.

**No regression on Rounds 1–2** means: no question's score drops by more than 1 point against the W&B v0.1 baseline,
the total does not fall, no `fail_if` is triggered that the baseline did not trigger, and the automatic checks do
not get worse. Improvements on Rounds 1–2 are reported but do not count as evidence that the fixes work.

## 8. Effect on the MultiHop-RAG benchmark

The 200 frozen dev questions run in label mode (`baseline-v2-vector` prompt, short labels). The answer-side fixes
(sections 3 and 5, evidence-first) do not touch label mode: its prompt is frozen and verification applies only to
`style="answer"`. Three changes do reach it: the chunker, context ordering, and the recency boost (the decomposition
and ranking code is shared).

1. **v0.1 stays reproducible.** `research.phase4_repro` (chunker `words-v1`, `profile="v0.1"`, cache-only) must still
   give 13,441 identical chunks, 200 / 200 cache hits, the same contexts and 84.0%. Run after every change that
   touches shared code, and in CI the byte-identity test of label-mode messages stays.
2. **Non-regression of the new settings.** Export the 609 articles to a second folder, index with `sentences-v2`
   (local, about 20 minutes), and on the 527 tuning questions measure fact recall at 2,000 tokens for v0.1 and for
   each retrieval setting (no answer calls; decompositions are cached). Then the frozen 200 in label mode with the
   final `v0.2` profile: 200 new answer calls (≈ $0.08) plus cached decompositions.
   **Pass:** 95% paired-bootstrap CI of the accuracy difference (v0.2 − v0.1) has its lower bound above −3 points (the
   Phase 4 rule), and fact recall on the tuning set likewise. Reported by question type with McNemar counts.
   MultiHop has almost no "latest"/"current" questions, so the recency boost will rarely fire there; how often it
   fires is reported.
3. Free-form answers on the benchmark (the 527 tuning questions, `style="answer"`): citation validity and gold
   document coverage as in Phase 4 (98.7% with a valid citation, 95.5% citing a gold document), plus re-cite and
   `[unsupported]` rates; ≈ $0.25. Not an accuracy number, a check that verification does not strip good citations.

## 9. Round 3 (sealed) at the end

Run once, after the v0.2 profile is frozen and committed: first check the folder against
`round3_sealed.sha256.txt`, then ask every Round 3 question with **both** v0.1 and v0.2 on W&B (same index, cached),
and grade them blind as pairs with the rubric (by you or an independent grader; if Claude Code grades, it is
disclosed and done before the system identities are revealed). Pre-registered success: v0.2's mean score is higher
on the paired comparison, and the failure types this phase targets (citation, reasoning, calibration) are fewer;
retrieval failures are reported separately. Plus no regressions (sections 7 and 8).

## 10. Order of work, cost

1. Settings plumbing (`profile`, chunker key, CI test that `profile="v0.1"` sends byte-identical messages to today's).
2. Citation verification (package `verify.py`, lexical) and the LLM entailment judge as a research metric.
3. Answer rules (`answer-cited-v2`, temporal note).
4. Evidence use (context ordering, evidence-first).
5. Retrieval (chunker v2 with tables, recency boost, `.redstringignore`).
6. Rounds 1–2 per-setting runs, blind grading, benchmark checks (section 8), README and limits.
7. Round 3 (section 9).

Cost: Rounds 1–2 runs ≈ $0.02 per profile (26 questions × 2 calls); the entailment judge ≈ $0.01 per run; benchmark
≈ $0.35 in total; Round 3 two profiles ≈ $0.02 per 15 questions. Under $1 for the phase.

## 11. Decisions for you

1. **Default profile:** keep `v0.1` the default until Round 3, then decide whether v0.2 becomes the default (proposed).
2. **Unsupported sentences:** mark with `[unsupported]` and keep (proposed), or drop them from the answer.
3. **LLM entailment check in the package** (`verify_citations="llm"`, +1 call): off by default and only measured
   (proposed), or on by default if it wins.
4. **Grader for Rounds 1–2 and Round 3:** Claude Code with blind A/B pairs, disclosed (proposed for 1–2); you or
   someone independent for Round 3.
5. **β = 0.05** for the recency boost, fixed without tuning (proposed), or tuned on MultiHop tuning questions only.

## 12. Approved decisions and what changed while building (2026-12-06)

Approved: v0.1 stays the default until Round 3 decides; unsupported sentences are marked `[unsupported]`, never
dropped, shown in the CLI with a count line, counted in `--json` (`unsupported_count`); the LLM check is opt-in
(`--verify`), its cost printed separately; recency β = 0.05; Rounds 1–2 graded blind as A/B pairs by Claude Code
(regression only); Round 3 graded by a fresh session from a randomised, unlabelled package; local commits only.

Deviations from sections 2–8, as built:

- **Settings.** `--set KEY=VALUE` overrides any profile setting (no per-fix flags). Profile keys:
  `decompose_prompt, recency_boost, context_order, answer_prompt, evidence_first, temporal_note, verify_citations`.
  The LLM check is the `verify_llm` argument / `--verify`, not a value of `verify_citations`.
- **Recency trigger.** Not a keyword list: the `decompose-docs-v2` prompt returns `"latest": true` when the question
  asks for the latest / current / most recent state, and only then is the boost applied. The boost is added to the
  cosine of sub-query and chunk, over each sub-query's top 60 (`SUB_K`), source/date-filtered chunks kept first.
- **Temporal note.** The question's dates come from the decomposition (`sub_dates`): ISO values, `YYYY-MM`, ranges,
  else the date text ("December 2", "2 Dec") with the corpus's latest year when no year is named. The note always
  states the passages' date span and the collection's latest date, and adds the "later than every passage" line
  only when a question date is later. The general rule "evidence dated before an event cannot establish its
  outcome" is in `answer-cited-v2` independently of the note.
- **Evidence-first.** Prompt suffix `+ef2`: the first version (`+ef`) let the model cite only in the evidence list and
  write an uncited answer; `ef2` tells it the reader sees only the answer and must get the citations there.
- **Chunker headings.** The section heading goes into the embedded text only, not into the passage text shown to
  the model (the passage text stays the exact body slice, plus a repeated table header where rows are cut from it).
- **Not built:** the README-present-and-ignored variant corpus (`.redstringignore` is unit-tested instead).

## 13. Frozen v0.2 and the Round 3 decision rule (written before Round 3 runs)

One fix round after the first Rounds 1–2 results (general rules only, nothing aimed at single questions):

- **Abstentions cite:** `answer-cited-v2.1` and evidence-first `+ef3` require citations in every answer, including
  "the documents do not establish this" (cite what is known). Test: `test_abstention_answers_must_cite`.
- **No visible marks by default:** `mark_unsupported=False`. Citation repair moves a citation only when the new
  passage contains the sentence's numbers, dates and quoted items (names alone never move one); sentences it cannot
  repair are reported in `--json` only. Test: `test_no_recite_on_names_alone`.

**Frozen v0.2** (tag `v0.2-candidate`): chunker `words-v1` (sentences-v2 an option); `decompose_prompt=docs-v2`;
`recency_boost=0.05` (latest questions only); `context_order=by_document`; `answer_prompt=v2`
(`answer-cited-v2.1`); `evidence_first=True` (`+ef3`); `temporal_note=True`; `verify_citations=True`;
`mark_unsupported=False`; `cite_guard=True` (added after the fix round: a free-form answer with no valid citation
is re-asked once with a short reminder, prompt suffix `+guard1`; still uncited -> `uncited: true` in `--json`;
label mode never re-asks); `--verify` opt-in.

**Round 3 decision rule.** Both systems answer every Round 3 question (W&B gpt-oss-120b, temperature 0, same index);
a fresh session grades randomised, unlabelled pairs with the rubric and the sealed expected answers. v0.2 becomes
the default **only if all three hold**:

1. v0.2 is preferred on more Round 3 questions than v0.1;
2. v0.2's mean score is at least v0.1's;
3. no question's v0.2 score is 3 points or more below its v0.1 score.

Otherwise v0.1 stays the default and the v0.2 features ship as options (`--profile v0.2`, `--set`).
