# The v0.2 answer profile (opt-in)

This page covers the opt-in `v0.2` answer profile and the opt-in `sentences-v2` chunker: what they change, how they
were measured, and their limits. Back to the [README](../README.md).

`redstring ask "..." --profile v0.2` turns on the Phase 5 answer fixes ([phase5_design.md](phase5_design.md));
`--set KEY=VALUE` overrides one setting. v0.1 stayed the default until 0.4.1; since 0.5.0 the default is v0.5
(v0.1 plus hybrid ranking), and v0.2 keeps v0.1's vector ranking.

## Held-out result (Round 3)

15 held-out questions, graded blind; [phase5_round3_results.md](phase5_round3_results.md).

| | v0.1 | v0.2 |
|-|------|------|
| mean score (0–10) | 8.27 | 8.53 |
| pass (score ≥ 8) | 12/15 | 13/15 |
| preferred | 5 | 5 (5 ties) |

On the fixed dev comparison set (200 MultiHop-RAG questions, label mode) v0.2 scores 85.0% (170/200) vs v0.1 84.0%
(168/200), within noise (exact McNemar p = 0.77). v0.2 did not meet the pre-set rule for becoming the default:
- It was not preferred on more questions.
- On one question it scored 5 points lower: it called two figures from different periods "directly comparable".

What v0.2 does improve:
- Every answer sentence is cited (v0.1 left 7 of 38 uncited on Round 3).
- It says "not recorded" for an event dated after the newest document.
- It puts more of the needed facts in context (+4.9 points fact recall on MultiHop-RAG tuning questions).

On 15 questions, overall answer quality cannot be told apart. Neither version should be trusted on whether
something has or has not happened since the last document. Both said the pilot "never" used real data when the
documents stop in March.

On the MultiHop-RAG test split, `ask --profile v0.2` (1 run) scored 83.0% overall; see the main results table in the
[README](../README.md#results-multihop-rag-test-split).

## Limits

- **The citation check reads words, not meaning.** It compares a sentence's numbers, dates, quoted phrases and
  names with the passages it cites. It cannot judge a paraphrase, and on news text most of the sentences it flags
  are in fact supported (an LLM judge called about two thirds of them supported). So it only moves a citation when
  another passage contains the sentence's numbers, dates and quoted items; sentences it cannot fix are left as
  written and listed in `--json` (`unsupported_count`, `verification`), not marked in the answer
  (`--set mark_unsupported=true` marks them).
- `--verify` adds one LLM call (same model) for the sentences the word check cannot judge; it costs about 20% more
  per question and is a check by the same model, not an independent one.
- **Answers without citations.** The model sometimes answers with no citation at all, mostly "the documents do not
  establish this" answers. v0.2 then asks once more with a reminder (one extra call, only for those answers); if the
  answer is still uncited it is returned as is, with `uncited: true` in `--json`.
- The date note relies on the dates the decomposition finds in the question; a date it misses gets no note. A
  question about an event after the newest document should be answered "not recorded", but this is a prompt rule,
  not a guarantee.
- The recency boost only applies when the decomposition flags a "latest / current" question.
- The regression set (26 questions from user testing) was also the design set, graded by Claude Code; it shows no
  more than that nothing obvious broke. The decisive test was the held-out Round 3, graded independently.

## Sentence-aware chunks (`sentences-v2`)

Sentence-aware chunks (`redstring index <folder> --chunker sentences-v2`, a new index) put more of the needed
facts in context on MultiHop-RAG (+9.6 points fact recall) but did not hold label-mode accuracy within the
non-regression bound (83.5% vs 84.0%, 167 vs 168 of 200; 95% CI down to −5 points), so they are an option, not the
default.
