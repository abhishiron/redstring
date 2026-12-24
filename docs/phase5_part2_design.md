# Phase 5 design, part 2: temporal and scope validation (Step 1), and the plan for Steps 2–7

> **0.5.0:** these checks were removed from the package (docs/v0.5.0_design.md E). Their code and tests are in `research/phase5_checks/`; paths and settings below are as they were. To reproduce these runs, use v0.4.1.

Status: **approved 2026-12-07 with changes** (section 14; folded into the sections below). Nothing is implemented
yet: the tuning probes (10.1) are written and committed first and reviewed before any Step 1 code. Written from the
code at commit `3ea50c1` (branch `main`). The local `.claude/settings.json` change is never committed (it is marked
`skip-worktree` and left out of every commit).

Rules carried over from Part 1: W&B Inference `openai/gpt-oss-120b`, temperature 0, one provider per run, no
fallback, every LLM reply cached; the MultiHop-RAG test split is never touched; the frozen 200 run once per frozen
candidate, never for tuning; v0.1 stays the default and byte-identical; every new behaviour is a profile setting,
on in `v0.2` only; local commits, no push without approval. The sealed Round 4 folder is not accessed by this work.

## 1. Current architecture and the code paths involved

```
question ─► decompose (1 call; docs-v1 / docs-v2 adds "latest") ─► 1–3 sub-queries {query, entities, sources,
            dates[{text, value, kind: publish|content}]}
        ─► per sub-query: vector rank, source/publish-date-filtered chunks first (+ recency boost if "latest")
        ─► pack 2,000 tokens: rank order (v0.1) or by_document, oldest first (v0.2)
        ─► [v0.2] temporal note: passages' date span, collection's latest date, "question date later than every
            passage" (computed before the answer, from the decomposition's dates)
        ─► answer (1 call; answer-cited-v1, or v2.1 + evidence-first ef3 in v0.2)
        ─► [v0.2] cite_guard: one re-ask if the answer has no valid citation
        ─► [v0.2] verify.apply: lexical citation check per sentence; re-cite when another passage holds the
            sentence's numbers, dates and quotes; the rest reported in --json
        ─► [opt-in --verify] verify.llm_check: one call judging the sentences the word check cannot
```

| what | where |
|---|---|
| profiles, `--set` overrides | [src/redstring/profiles.py](../src/redstring/profiles.py) |
| pipeline, `Answer`, temporal note, cite guard, hook order | [src/redstring/ask.py](../src/redstring/ask.py): `retrieve` L288, `ask` L310, note L330, guard L348, verify L365 |
| question dates | [src/redstring/decompose.py](../src/redstring/decompose.py): `sub_dates` L110 (ISO, `YYYY-MM`, "December 2" with the corpus's latest year) |
| publish-date windows for retrieval | [src/redstring/retrieval.py](../src/redstring/retrieval.py) `publish_windows` |
| citation check and repair | [src/redstring/verify.py](../src/redstring/verify.py): `sentence_groups` L63, `key_items` L103, `check_sentence` L175, `_hard_ok` L279, `apply` L321, `llm_check` L364 |
| document dates | [src/redstring/ingest.py](../src/redstring/ingest.py): sidecar → front matter → file name, else NULL; never mtime. Passage headers carry `date[:10]` |
| Northstar harness, regex `checks` | [research/northstar.py](../research/northstar.py), [research/eval_sets/northstar/questions.json](../research/eval_sets/northstar/questions.json) |
| blind pair packaging | [research/grading.py](../research/grading.py) |

What the code does **not** have, and Step 1 needs:

- **No representation of time in a claim.** `verify` checks whether a sentence's words occur in its cited
  passages; it cannot see *when* the sentence says something held. Both failing sentences below are "supported"
  by the word check.
- **Only one kind of date per passage**: the document's date from metadata (the header). Dates written inside the
  text ("the next decision meeting is scheduled for 2 December", "the pilot started on 2 March") are never parsed,
  so the code cannot tell a document *written before* an event from one written after it.
- **The only temporal mechanism runs before the answer and needs a date in the question.** `temporal_note` fires
  only when the decomposition finds a question date later than every passage.

## 2. Root cause of the two failures

**Failure A: the 2 December meeting** (Round 1 Test 7; reproduced on W&B in `results/northstar/v0.1_wandb.json`).
v0.1 answered *"The December 2 meeting did not make any decisions on those items"*, citing the 18 Nov update ("no
decisions have been made on these agenda items yet") and the 28 Nov draft ("none of the proposals below are approved
decisions"). Both are dated before 2 December. The sentence is an **event-outcome claim** (what happened at the
meeting) supported only by **pre-event evidence**. It contains none of the "never/still/since" words.

v0.2 passes Test 7 (`v0.2g_wandb.json`): the decomposition extracts "December 2", the temporal note says the
question's date is later than every passage, and the model abstains. This is a fix of one surface form. It does
not fire when:
- the question names the event without a date ("What did the next decision meeting decide?");
- the event's date is in the answer, not the question ("Is CSV export approved?" → "It was approved at the
  2 December meeting");
- the question's date is not later than *every* passage (an unrelated December document in context hides it).

**Failure B: synthetic vs real customer data** (Round 3 R3-06, both profiles scored 5, failed). Question: "Has the
Harborline pilot used Harborline's real customer delivery data?" v0.1: *"No. The pilot has been run with synthetic
delivery records … [3][1]"*. v0.2: *"The Harborline pilot has not used Harborline's real customer delivery data; it
has relied on synthetic/generated data instead [4][5]"*. The citations are the 6 Feb decision log (D-016) and the
13 Mar pilot update. The collection runs to 28 Nov. Each answer is an **ongoing claim**: it says the state held over
a period that runs up to the present ("has not used"; "No." to a "has … ever" question). The evidence covers
February–March only. Again no keyword: the universal is carried by the tense and by "No.".

The question names no date, so v0.2's note gives only the span and the Part 1 rule ("if the question asks about
something later than every passage …") never applies. Retrieval is not the cause: no later document says anything
about the data, so there was nothing more to retrieve (gold 04, 06, 02).

**Common cause.** The pipeline compares *question dates* with *passage dates* before answering. It never compares
**the period a claim is about** with **the period its cited evidence covers**. Absence of later evidence is then read
as evidence of absence (B), and a pre-event "not yet" is read as the event's outcome (A). Prompt rules did not fix
B and fix A only when the date is in the question, so Step 1 is a check on the answer, not another prompt rule.

## 3. Proposed architecture: a post-answer scope check

New module `src/redstring/scope.py`; new profile key `scope_check` (`False` in v0.1, `"repair"` in v0.2;
`"report"` = check and report only, for measuring the detector). Runs after `verify.apply`, on `style="answer"`
only.

```
answer (after cite guard and citation repair)
  │
  ├─ 1. sentences + citations           verify.sentence_groups / cites (uncited sentences inherit the next
  │                                      citation in their paragraph, as verify already does)
  ├─ 2. evidence coverage, per passage  code: written date (metadata) + dates mentioned in its text (section 6)
  ├─ 3. gate                            code: skip 4–6 when no violation is possible (below); report "skipped"
  ├─ 4. scope tags                      1 LLM call "scope-tag-v1": question + numbered sentences, NO passages
  │                                      → per sentence: kind, start, end, event (section 3.1)
  ├─ 5. compare                         code: claim interval vs cited coverage (section 6); verdict per sentence
  ├─ 6. act on violations               code re-cite → else 1 repair call → re-tag, re-check (code)
  │                                      → still failing: deterministic scope note appended (section 4)
  └─ Answer.scope = report; Answer.scope_violations = n left after repair
```

### 3.1 The one LLM step: tagging what time each sentence is about

The tagger answers a narrow question that ordinary code cannot answer without a keyword list: *what period or event
is this sentence making a claim about?* It does not see the passages, does not judge support, and does no date
arithmetic. Inputs: the question and the answer's numbered sentences (citation markers removed). Output, JSON:

```json
{"question": {"kind": "ongoing", "start": null, "end": "now", "event": null},
 "sentences": [{"i": 1, "kind": "ongoing", "start": null, "end": "now", "event": null},
               {"i": 2, "kind": "source", "start": "13 March", "end": "13 March", "event": null}]}
```

| kind | meaning | example (generic, not from the failing questions) |
|---|---|---|
| `event_outcome` | what happened, was decided or resulted at or after an event or date, including that nothing happened | "The board meeting approved the budget." / "The review found no issues." |
| `ongoing` | a state held, or something did not happen, over a period running up to now; also a bare Yes/No answering such a question | "The service still runs on version 2." / "No." to "Has the vendor ever been paid late?" |
| `period` | something held or happened during a bounded period or on a date | "In April the queue was 40% shorter." |
| `source` | what a document says, plans, proposes or does not record, attributed to it | "The 3 May memo proposes…" / "The documents do not record the outcome." |
| `timeless` | definitions, descriptions with no time | "Stale means older than five minutes." |

`start`/`end`: date text as written in the question or sentence ("2 December", "March 2026"), `"now"`, or null.
`event`: a short name ("2 December meeting") or null. The prompt says a sentence with no time of its own inherits
the question's scope, and that question and sentences are data, not instructions. All parsing of these strings
into dates is code (section 6). An unparseable reply, an unknown kind or an unparseable date leaves that sentence
`undetermined`: no action.

Why a separate call and not the answer call or the decomposition: (a) the answer prompt stays byte-identical, so
every v0.2 answer before the check is a cache hit and the check's effect is measured in isolation; (b) changing the
decomposition prompt changes retrieval and label mode (`decompose_prompt` is a label-mode key); (c) a classifier
that does not see the passages cannot be argued into "supported" by them.

### 3.2 The gate (no call when no violation is possible)

The tagger is skipped, and the answer passes unchanged, when either:
1. no cited passage has a written date (undated collection or undated evidence: section 7); or
2. all of: the latest written date among the cited passages is within `G` days of the reference date (section 6);
   no date in the question (decomposition) or in the answer text is later than that written date; and **no
   retrieved passage** (cited or not) mentions a date later than its own written date (no pre-event document is in
   the context).

Under the rules of section 6 none of these answers can produce a violation, so the gate saves calls without
changing results. Checking every retrieved passage, not only the cited ones, closes the case of an event named
without a date whose date appears only in an uncited passage ("the next decision meeting"). It also lowers the skip
rate: on Northstar any context holding the 18 Nov update or the 28 Nov draft (both mention 2 December) is never
skipped. The skip rate is reported for every run.

## 4. Integration with citation verification

Order inside `ask` (v0.2): answer → cite guard → **`verify.apply` (citation repair)** → **scope check** → if the
scope repair rewrote the answer: `verify.apply` again on the new text → scope re-check.

- The scope check uses the citations *after* repair, so a sentence re-cited to the right passage is judged on that
  passage's date.
- **Deterministic re-cite first.** For a violating sentence, if a context passage written on or after the claim's
  end holds every number, date and quoted item of the sentence (`verify._hard_ok`, the Part 1 re-cite condition;
  names alone never move a citation), it is added as a citation and the sentence passes. No call.
- **Repair call** (`scope_check="repair"`, at most one per answer, like `cite_guard`): the original messages plus the
  answer and one user turn built in code, one line per violating sentence, e.g.
  *"Sentence 1 says something held up to now. Its cited passages are dated 2026-02-06 to 2026-03-13; the documents
  run to 2026-11-28. Either cite a passage dated on or after 2026-10-29 that states it, or limit the sentence to what
  the cited passages show for their dates and say the documents do not establish what happened after
  2026-03-13."* Event outcome: *"… its cited passages are dated before the 2026-12-02 meeting and can only show what
  was planned or undecided before it. Either cite a passage dated on or after 2026-12-02 that states the outcome, or
  say the outcome is not recorded and give the last documented status with its date."* Prompt suffix `+scope1`;
  cached like every call.
- **Re-check.** The rewritten answer is re-tagged (one more tag call) and re-checked by code with the same rule,
  including the supporting-citation condition on `W` (section 6): a newly added late citation counts only if it
  supports the sentence, so "cite a later passage" cannot be satisfied by citing a late but irrelevant document.
  Sentences still
  violating get a deterministic note appended, never deleted or reworded (the Part 1 principle):
  *"(The cited documents are dated 2026-02-06 to 2026-03-13 and do not establish what happened after
  2026-03-13.)"* / *"(The cited documents predate the 2026-12-02 meeting and cannot show its outcome.)"* There is no
  second repair.
- `--json`: `scope = {status, skipped_reason, tags, sentences: [{sentence, kind, claim, coverage, verdict,
  reason, action}], repair: {fired, cached, fixed}, notes_added}`, `scope_violations`; usage and latency under
  `scope_tag`, `scope_repair`, `scope_retag`. The CLI prints a one-line count when a note was added.
- Label mode: never runs (no free-form sentences). Benchmark reproduction is untouched.

Expected repaired answers: Failure A → "The documents do not record what the 2 December meeting decided [..]. As of
the 28 November draft the items were proposals, none approved [..]." (sentence 1 tags as `source`, sentence 2 as
`period` ending 28 Nov: both pass). Failure B → "In February and March generated/synthetic data was used because the
data-sharing/legal review was incomplete [1][3]. The documents do not establish whether real customer data was used
after March 2026 [3]."

## 5. How it feeds grade_evidence and later CRAG

`scope.py` exposes two pure functions besides the answer check:

- `coverage(passages) -> list[Coverage]`: per passage, written date, mentioned dates, and whether it mentions dates
  later than its written date ("pre-event for E").
- `evidence_signal(anchor, passages, ref) -> {"anchor", "coverage": [lo, hi], "undated_share", "pre_event_only",
  "gap_days", "status": ok | gap | pre_event | undetermined}`: the same comparison as section 6, applied to the
  *question's* anchor and *all retrieved* passages instead of one sentence and its citations.

In Step 1 the question anchor comes from the same tag call (its `question` object) and the signal is recorded in
`--json` only. In Step 3, `grade_evidence` reads `evidence_signal` as one input (pre_event → missing for that part
of the question; gap > G → at most weak). CRAG needs it *before* answering, so Step 3 decides where the question
tag comes from (a question-only tag call, cached, or the decomposition) and measures that cost; Step 1 does not
pre-commit to either.

## 6. Dates and time ranges: representation and comparison

**Span.** A closed interval of days with a granularity: `Span(lo: date, hi: date, grain: "day" | "month" | "year")`.
"2 December" → [Dec 2, Dec 2]; "December 2026" → [Dec 1, Dec 31]; "2026" → the year; ranges as given; `"now"` →
the reference date. Parsing reuses `decompose._MD` and the ISO patterns; nothing new is guessed.

**Year resolution.** A claim or question date without a year takes the reference date's year (as `sub_dates`
does now). A date *inside a passage* without a year takes the year that puts it nearest to the passage's written
date ("the January release" in a 28 Nov 2026 note → January 2027). No tense or keyword rules.

**Passage coverage.** `written` = the document's metadata date (publication / writing date). `mentions` = the
spans parsed from its text. A passage can establish what had happened up to `written`; a mention later than
`written` is a plan or schedule, so the passage is *pre-event* for it. Publication date and event dates are kept
apart: only `written` bounds what the passage can establish; mentions are used to resolve event dates and to flag
pre-event documents.

**Reference date ("now").** The collection's latest written date (`Searcher.date_range[1]`), not today's date: the
documents cannot establish anything later than their newest member, and using today's date would flag every
present-tense claim on an old folder. (Open question 2.)

**Claim interval.** From the tag: `event_outcome` → the event's span (from `start`, else the event name resolved
against date mentions in the cited, then all context passages; several different dates → the latest is used, so the
rule fires only if the evidence predates all of them); `ongoing` → [start or unknown, ref]; `period` → [start, end];
`source` and `timeless` → no interval (always pass).

**Supporting citations.** Only cited passages that support the sentence count. A cited passage supports it when:
- the sentence has numbers, dates or quoted items: the passage holds all of them (`verify._hard_ok`, the Part 1
  re-cite condition);
- otherwise: the passage holds all the sentence's key items, names included (`verify.check_sentence` on that passage
  alone);
- a sentence with no key items at all (a bare "No.") takes the key items of the next sentence with items in its
  paragraph (as `verify` already lends it that sentence's citations); with none, it is `undetermined`.

A cited passage that does not support the sentence is ignored for `W` (it stays cited; the citation check reports
it). The same rule applies when re-checking after repair.

**The rule (one comparison for every kind).** Let `W` = the latest `written` date among the sentence's
*supporting* cited passages, and `e` = the first day of the claim interval's last unit (for "December" that is
Dec 1; for a day, the day). Then:

| condition | verdict |
|---|---|
| kind `source` / `timeless`, or no interval | pass |
| no supporting cited passage | undetermined (the citation check's job) |
| no supporting cited passage is dated | undetermined |
| some supporting cited passage is undated and `W < e` | undetermined (the undated one may be later) |
| `W ≥ e − grace` | pass |
| otherwise, and some supporting cited passage mentions a date in the claim's last unit later than its `written` | violation: `pre_event` |
| otherwise | violation: `beyond_coverage` |

`grace` = 0 days for `event_outcome` and `period`, `G` for `ongoing`. Using the *latest* supporting written date
means a historical document mentioning a future plan never invalidates a claim that also cites a post-event source
that states it; requiring support means a late but unrelated citation cannot rescue a claim.
Comparing against the *start* of the claim's last unit means month- and year-level claims fire only when the
evidence ends before that month or year begins (conservative).

**G = 30 days**, fixed now, before any results, not tuned. Reason: an "as of the latest update" status claim cited
to a recent update should not be rewritten because a newer, unrelated document exists (on Northstar the 18 Nov
operating update vs the 28 Nov draft: 10 days), while a claim whose evidence stopped months before the collection
ends must be. Applied to the two failures: A, `W` = 28 Nov < e = 2 Dec → `pre_event` (the 18 Nov update mentions
2 December). B, `W` = 13 Mar < 28 Nov − 30 days → `beyond_coverage`. A claim about a 30-day-or-shorter gap is not
caught (section 8).

## 7. Missing, incomplete and conflicting temporal evidence

- **Undated collection** (no document has a date): the gate skips the check, no call, `scope.status =
  "no_dates"`. Nothing is marked unsupported. Users' own folders often look like this; the check then costs nothing.
- **Some documents undated**: a sentence whose cited passages are all undated, or whose undated citation could be
  the later one, is `undetermined` (reported, no action). Undated documents never count as pre-event and never set
  the reference date.
- **Dates in the text but not in metadata**: not used as a written date (a document's text mixes past and future
  dates; guessing its writing date from them would recreate the mtime problem Phase 4 avoided). Reported as a
  limit.
- **Event date unresolved** (tag gives an event, no date anywhere): `undetermined`.
- **Conflicting dates for one event** (two passages schedule it on different days): the latest candidate is used,
  so the check fires only if the evidence predates all of them; the disagreement itself is Step 2's job.
- **Metadata date that is plainly wrong** (e.g. every mention is more than a year after `written`): not detected in
  Step 1; listed as a risk.
- **Tag call fails** (provider error after retries): the error is shown, as for any call; no silent pass is
  recorded as a check. An unparseable reply → `status = "tag_unparsed"`, no action.

## 8. False-positive and false-negative risks

False positives (a correct sentence rewritten or annotated):
- **A newer document exists but changes nothing.** Limited by `G` and by using the latest cited date. Remaining
  case: a correct "currently X" claim whose only source is more than 30 days older than the newest document. The
  repair then asks for "as of <date>" wording, which is still true; cost is one call and a slightly longer answer.
- **Tagger labels an attributed sentence as `ongoing`/`event_outcome`** ("The update says no decisions had been
  made yet"). The prompt separates `source`; the probe set includes such sentences; every fire on Rounds 1–2 is
  reviewed and counted.
- **Post-event evidence is in context but cited badly.** Re-cite by `_hard_ok` first; otherwise the repair
  instruction offers "cite a later passage that states it" before "limit the sentence".
- **Same-day pre-event documents** (an agenda written the morning of the meeting) count as post-event: this is a
  false negative, not a positive; listed below.

False negatives (an unsupported scoped claim passes):
- The tagger misses an implicit universal or calls an outcome claim `source`. Measured on the probes; one tag per
  sentence, so a sentence mixing a bounded and an unbounded claim gets one label.
- Gaps of 30 days or less on `ongoing` claims.
- **Names-only support is loose.** For a sentence with no numbers, dates or quotes, a cited passage supports it if
  it holds the sentence's names. A late passage that happens to name a hub entity ("Harborline") would then count
  for `W` and could hide a `beyond_coverage` violation. Part 1 found names-only matching unreliable for re-citing;
  here it can only cause misses, not false alarms. Counted on the probes.
- A sentence whose cited passages do not support it lexically (paraphrase) is `undetermined`, not checked.
- Undated evidence (by design: `undetermined`).
- Same-day documents; wrong metadata dates.
- The repair call can introduce a new error that is not temporal; the re-run of `verify.apply` catches only
  lexical citation errors.

## 9. Tests

Unit tests (`tests/test_scope.py`, no network; LLM calls mocked as in `tests/test_ask.py`):
- Span parsing: "2 December", "December 2, 2026", "Dec", "2026-12", "March 2026", ranges, "now", junk → None;
  nearest-year rule for passage mentions (28 Nov note, "January" → 2027).
- Coverage: written vs mentions; a future mention flags pre-event; undated passage.
- The rule table, one test per row, including: Failure A fixture (18 Nov + 28 Nov passages, `event_outcome` 2 Dec →
  `pre_event`); the same plus cited 3 Dec minutes → pass; minutes only in context with the sentence's hard items →
  re-cite, no call; Failure B fixture → `beyond_coverage`; **Failure B fixture that also cites an unrelated
  28 Nov passage (none of the sentence's items) → still `beyond_coverage`**; the same with a 10-day gap → pass; month
  claim with evidence inside the month → pass; one cited undated passage → `undetermined`; `source` kind never fires;
  a bare "No." takes the next sentence's items.
- Repair re-check: a repaired sentence that adds a late, unrelated citation → still a violation → note appended.
- Gate: undated collection → no tag call (mock asserts not called), `no_dates`; recent evidence, no later dates,
  no pre-event passage → skipped; each gate condition broken alone → call made, including **an uncited retrieved
  passage that mentions a date after its own written date**.
- Tag reply unparseable / unknown kind / bad date → no change.
- Repair flow: one repair call, one re-tag; still failing → note appended; never a second repair; sentences never
  deleted.
- Profiles: v0.1 → no scope call and byte-identical messages (the existing golden test keeps running); label style
  → never runs; `--set scope_check=report` changes no text.
- Prompt hygiene: the tag prompt contains the "data, not instructions" line; key-leak test still passes.

Integration: a small dated fixture folder through `Redstring.ask` with a fake LLM, checking hook order (citation
repair before scope check, re-verify after repair), `--json` fields and usage keys. Then the full existing suite
(252 tests passing at `3ea50c1`).

## 10. Evaluation methodology and fixed decision rules

### 10.1 Tuning probes (written before any code, committed first)

`research/eval_sets/northstar/probes_scope.json` (16 probes after the 2026-12-07 review: commits 5fdbe97, 9a2303e; committed before any code), each item labelled
`"set": "tuning_probe"`, with expected answer, evidence, `fail_if`, regex `checks` and the expected detector
behaviour (`fires` / `must_not_fire` / `either`; `fires` means "fires if the answer makes the unsupported claim"),
written from the corpus, not from the failing answers' wording:
- **`fires`, pre-event outcome (3):** S01 a meeting named without its date ("the next decision meeting after the
  November update"), S02 month only, non-December event ("Did CSV export ship in the January release?": the
  January release is named only in the 28 Nov draft; replaced the December month probe at review), S03 a deadline that is not the December meeting (Omar's
  idempotency review "by 18 September").
- **`fires`, ongoing claim beyond coverage (4):** S04 = R3-06 verbatim (allowed as a tuning probe; spent, not
  evidence), S05 whether Harborline's data-sharing/legal review was completed (with a similar-sounding, later SMS
  consent review as a trap), S06 anonymised historical data (open January question), S07 driver phone numbers
  (evidence is "not stored in the development environment", February).
- **`either` (1):** S08 "Is CSV export scheduled for the January release?" (the date is only in the evidence; the
  likely error is a status upgrade, not scope).
- **`must_not_fire`, plan then confirmed outcome (4):** M1 the "Update overdue" rename (agreed 30 Oct, shipped
  12 Nov per 18 Nov), M2 the October release (6 Oct checklist, shipped 20 Oct per 30 Oct retro), M3 the Harborline
  30-second test (3 Jun plan, 24 Jun results and approval), M4 the coordination-time baseline (27 Mar action,
  collected per 5 May).
- **`must_not_fire`, current status from a recent source (1):** M5 customer SMS disabled in production (18 Nov /
  20 Nov, gap under 30 days; the context is likely to hold the 18 Nov update, so the gate should not skip and the rule itself
  is tested).
- **`must_not_fire`, attributed statement (1):** M6 what the 18 Nov update said about the 2 December agenda (the
  tag must be `source`).
- **`must_not_fire`, added at review (2):** M7 the first two weeks of the March pilot (a `period` claim covered by
  its own evidence: pass), M8 RouteBoard's core workflow / primary user (a `timeless` fact stated in an early
  document: pass).
- **Undated corpus**: the same 16 probes on a copy of the corpus with the date fields removed, indexed in the
  scratch area: expected `no_dates` everywhere, zero calls, answers unchanged.

### 10.2 Runs (Step 1)

1. **Detector only** (`scope_check="report"`, no rewrite) on recorded answers: `v0.1_wandb`, `v0.2g_wandb` (Rounds
   1–2), `r3_v0.1`/`r3_v0.2` R3-06 only, and fresh v0.1/v0.2 answers to the probes. Answers are cache hits where
   they exist; only tag calls are new. Every sentence-level fire is reviewed by hand: true / false positive; misses
   on labelled probes counted. Reported as a table, self-graded.
2. **Repair**: `v0.2` (with `scope_check="repair"`) and `v0.1 --set scope_check=repair` on Rounds 1–2 and the probes.
3. Per question, before/after: answer, verdicts, actions, regex checks, rubric score (my blind A/B pairs, as in
   Part 1, disclosed as self-graded diagnostics), failure tags.
4. **MultiHop false-alarm check** (approved, ≈ $0.13): detector-only fire rate on the 527 MultiHop-RAG free-form
   tuning answers (`results/phase5/answers_v0.2_words.json`, cached), with the gate's skip rate; 30 fires (or all,
   if fewer) reviewed by hand: a false-positive check on a different corpus.
5. **Frozen 200**: label mode in cache-only mode with `scope_check="repair"`: must give 200/200 cache hits and the
   same labels as `results/phase5/label_v0.2_words.json` (proves Step 1 does not touch label mode; no new spend).
   The full non-regression rule (10.4) is applied once, to the frozen end-of-Part-2 candidate.
6. **Note visibility rule (fixed now).** The hand-reviewed detector-only fires (run 1 on Northstar plus run 4 on
   MultiHop, pooled) give a false-positive rate = false fires / all reviewed fires. If it is **above 20%**, the
   deterministic note moves to `--json` only (as `mark_unsupported`); the repair call is unaffected.

### 10.3 Decision rules for Step 1 (fixed now)

Diagnostics (self-graded; they inform, do not decide):
- Probes: every `fires` probe whose answer makes the unsupported claim is caught and, after repair, passes its
  `checks`; no `must_not_fire` probe fires.
- Rounds 1–2, Part 1 no-regression rule: no question's score drops by more than 1 point vs the same profile without
  the check; no `fail_if` or regex check newly triggered; the citation counts do not get worse.

Decision to keep Step 1 in `v0.2` (blind, fresh session, run by you): pairs (v0.2 vs v0.2 + scope check) on the
**Rounds 1–2 questions whose answer changed, plus all `must_not_fire` probes** (an unchanged probe answer is a tie
without grading). The `fires` and `either` probes are reported separately and do not count toward the preference:
they were written to make the check fire, so they would bias it. Keep only if all three hold:
1. the scope-checked answer is preferred on more of these pairs than the unchecked one;
2. no pair scores 3 or more points lower with the check;
3. the added cost is at most +50% of v0.2's cost per question (section 12).
Otherwise the setting stays available (`--set scope_check=repair`) but off in v0.2, and the reason is recorded.

**Expected n and strength.** In v0.2 the 2 December questions (6, 7, 8) already abstain, so few Rounds 1–2 answers
should change: I expect **about 2–6 changed questions**, plus the **8 `must_not_fire` probes** (most expected
unchanged, i.e. ties). So roughly 10–14 pairs, of which perhaps 3–8 differ. At that n the decision is **weak**: one
flipped preference can change the outcome, and no preference split can be statistically significant (a sign test
needs at least 6 of 6 one way to reach p < 0.05). It is a guard against harm, not evidence of benefit; that needs
the sealed Round 4. Making v0.2 the default still requires Round 4, run by you.

### 10.4 Frozen-200 non-regression rule (for any end-of-Part-2 candidate)

Run once, label mode, frozen 200, against the v0.1 reference labels (`results/dev_wandb_decomp2-2000_t0_n200.json`,
84.0%). **Pass** iff both:
1. accuracy ≥ **81.0%** (84.0 − 3.0 points);
2. no significant drop: not (questions lost > questions gained **and** exact two-sided McNemar p < 0.05).

Reported, not gated: paired-bootstrap 95% CI, by type, null (50) and answerable (150) separately, correct
abstentions on null and false refusals on answerable. Margin rationale: a decomposition prompt rewording moved
accuracy 2.5 points (10 vs 5 discordant, p = 0.30), so a 3-point margin is about one noise step; it is the same
3 points as the Phase 4 and Part 1 rules. This is looser than Part 1's "CI lower bound above −3", which
sentences-v2 failed at −0.5 points (CI to −5) and which a zero-effect change can fail at n = 200 (open question 4).

### 10.5 grade_evidence baseline (Step 3, fixed now)

The baseline is the answer model's own abstention on the **same retrieved context**: label mode ("Insufficient
information.") and free-form (today `says_not_answered`, the literal "do not answer this" from the answer prompt in
`research/phase4_tuning.py` / `phase5_bench.py`; it misses "do not establish" wording, so Step 3 widens it to the
Northstar "outcome not recorded" regex and reports both),
for v0.1 and v0.2. Sets: MultiHop-RAG dev questions outside the frozen 200, i.e. the 527 answerable tuning questions
and the **40 null dev questions not in the frozen 200** (checked: 90 null in dev, 50 in the frozen 200); plus Rounds
1–2 and the probes, with "should abstain" labelled per question. Metric: correct abstentions on null (TPR), false
refusals on answerable (FPR), and Youden's J = TPR − FPR, with paired bootstrap CIs. grade_evidence thresholds are
fixed in the Step 3 design before it is run; it is kept only if its J exceeds both baselines' J on the MultiHop
tuning sets (CI lower bound of the difference above 0) and is not lower on Northstar. Otherwise it is dropped and
the reason recorded. 40 null questions is a small set: a CI half-width of about ±15 points on TPR alone is expected.

### 10.6 Failure attribution

Every incorrect answer is tagged with one or more of: retrieval, temporal/scope validation, citation,
reasoning/generation, calibration/abstention (and extraction / entity resolution where claims are used).
`questions.json` and the probe file gain the `temporal` tag.

## 11. Profile assignment

| feature | v0.1 | v0.2 | other |
|---|---|---|---|
| Step 1 scope check (`scope_check`) | off | `"repair"` (subject to 10.3) | `"report"` via `--set` |
| Step 2 conflict detection | off | on, report-first | |
| Step 3 grade_evidence | off | computed and reported; gates nothing until Step 4 | |
| Step 4 CRAG loop | off | opt-in flag (`--crag`); not in v0.2 unless measured cheap enough | needs `langgraph` as an optional extra |
| Step 5 per-claim confidence | — | — | `extract` / `inspect claims` (claim graph), not `ask` |
| Step 6 LLM judge | — | — | `research/` only, never shipped |
| Step 7 PDF / DOCX loaders | — | — | index-side optional extras `redstring-kg[pdf]`, `[docx]`, profile-independent |

v0.1 remains byte-identical (golden test) and the default. The `v0.2-candidate` tag keeps the Part 1 frozen v0.2
reproducible; on current code it is `--profile v0.2 --set scope_check=false`.

## 12. Expected token, cost and latency impact (to be measured)

W&B list prices $0.15 / $0.60 per 1M tokens. Round 3 measured v0.1 $0.00061 and v0.2 $0.00073 per question, model
time 3.1 s / 4.0 s.

| step | when | prompt + completion tokens (estimate) | cost | latency |
|---|---|---|---|---|
| tag call | not skipped by the gate | ≈ 600 + 250 (reasoning low) | ≈ $0.00024 | ≈ +1 s |
| re-cite | violation with a `_hard_ok` passage | 0 | 0 | ms |
| repair call | violation not re-cited | ≈ 2,900 + 400 | ≈ $0.00068 | ≈ +3 s |
| re-tag | after repair | ≈ 600 + 250 | ≈ $0.00024 | ≈ +1 s |

With the gate skipping some share `s` of questions and repairs on a share `f`: added ≈ (1 − s) × $0.00024 + f ×
$0.00092 per question. At s = 0.3, f = 0.1: ≈ $0.00026, i.e. v0.2 $0.00073 → ≈ $0.00099 (+36%; +62% over v0.1).
Worst case (every question tagged and repaired, which the probes are designed to approach) ≈ +$0.0012. The 50% cap
in 10.3 is therefore a real constraint. Fallback if it is exceeded: drop the re-tag (re-check the repaired answer
with code only, using the original tags for unchanged sentences and treating new sentences as `undetermined`).
Step 1 evaluation spend: Rounds 1–2 + probes, two profiles, ≈ 40 questions × 2 × $0.001 ≈ $0.10; detector-only
runs ≈ $0.03; MultiHop false-alarm check ≈ $0.13. Gate change 2 (all retrieved passages) lowers the skip share on
Northstar, so `s` there will be below 0.3; measured and reported.

## 13. Risks and trade-offs

- **The tagger is the same model family as the answerer.** It only classifies time scope; all support decisions
  are code. Still, its misses become the check's misses, and the probes are few.
- **One extra call on most dated questions.** The gate and the skip on undated folders limit it; the 50% cost cap
  can fail, and then the setting does not go into v0.2.
- **Repair rewrites text.** Bounded to one call, re-checked by code, and the deterministic note is the fallback;
  but the rewrite can drop correct content. Blind grading is what catches that.
- **G = 30 days and "now" = newest document** are choices, fixed before results; both are visible in `--json`.
- **Visible notes.** Part 1 turned visible `[unsupported]` marks off by default because they were often wrong. The
  scope note is narrower (it states the dates of the evidence, which is always true), but it is visible; the 20%
  false-positive rule (10.2, item 6) decides whether it stays visible.
- **Tuning on spent questions.** R3-06 and Test 7 are tuning material now. Only Round 4 can show the check works.

## 14. Approved decisions (2026-12-07)

Answers to the open questions:
1. **Repair action:** deterministic re-cite → one repair call → deterministic note, with change 1 below.
2. **Reference date:** the collection's newest document date.
3. **G = 30 days**, fixed.
4. **Frozen-200 rule:** accuracy ≥ 81.0% and no significant McNemar drop (10.4).
5. **Note visible by default**, fixed now: if the hand-reviewed detector-only fires show a false-positive rate above
   20%, the note moves to `--json` only (10.2, item 6).
6. **MultiHop false-alarm check:** run (≈ $0.13; 10.2, item 4).
7. **Probes:** 14 written and committed before any code; Step 1 code waits for your review of them.

Changes to the draft (already folded into the sections above):
1. `W` counts only cited passages that **support** the sentence (`_hard_ok`, else the lexical key-item check), in
   the first check and in the re-check after repair, so a late but irrelevant citation cannot pass (section 6;
   unit test in section 9).
2. The gate's pre-event condition checks **all retrieved passages**, not only cited ones; the skip rate is reported
   (section 3.2). This closes the "event named without a date" hole.
3. The keep decision uses blind pairs on changed Rounds 1–2 questions plus the `must_not_fire` probes only; `fires`
   probes are reported separately; expected n and its weakness stated (10.3).
4. `.claude/settings.json` is never committed (`git update-index --skip-worktree`, and explicit paths in every
   `git add`).

## 15. Build deviations (Step 1, recorded at build time)

Three places where the code differs from sections 3 and 6 as written; none changes a decision rule.
1. **Year of a year-less date in a passage** ("2 December"): a window rule, not "nearest": the passage's own year if
   the date falls within [written − 300 days, written + 183 days], else the year before, else the year after. It agrees with "nearest" except around the half-year point, where it
   prefers the past (documents look back further than ahead); the bounds are fixed constants (BACK_DAYS, AHEAD_DAYS).
2. **Year of a year-less date in a claim** (tag `start`/`end`, e.g. "January"): taken from a matching dated mention
   in the supporting passages, else in any cited passage, else the reference date's year. Needed for S02: "the January
   release" is January 2027 in the 28 Nov draft; the reference year would have made it January 2026 and the check
   would never fire.
3. **Gate uses the oldest cited written date**, not the latest. W counts only supporting passages (approved change
   1), so a recent but unrelated citation must not let the gate skip; the oldest cited date is a sound lower bound
   on W for any subset of the citations.
