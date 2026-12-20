# Engineering work and measured results

This page covers the measurements behind the package other than the main test-split table: the MultiHop-RAG
development numbers, the 0.2.1 indexing-memory fix, the real-corpus scale test and Test 3 on real documents. Back to
the [README](../README.md).

Each number below names the package version, data and configuration that produced it. The real-corpus experiments
(indexing stress test, retrieval and answer evaluation) were run in a separate experiment workspace that is not part
of this repository; the full write-up, with more detail per stage, is in
[technical_case_study.md](technical_case_study.md).

## Public benchmark: MultiHop-RAG (v0.1 pipeline)

Development numbers (the test-split results are under Results in the [README](../README.md#results-multihop-rag-test-split)).
On the fixed dev comparison set (200 MultiHop-RAG dev questions: news questions across several articles;
`--style label`, gpt-oss-120b on W&B, temperature 0) the decomposition + source/date-aware pipeline answers **84.0%**
(168/200) correctly (95% CI 78–89) against 68.5% (137/200) for plain vector search. The same 200 answers are
reproduced through the public package ([phase4_package_design.md](phase4_package_design.md)). One benchmark, one
model, English news.

## Indexing memory: v0.2.0 → v0.2.1

Real PDF and DOCX chunks often reach the embedding model's 512-token limit. With 0.2.0's default of 256 texts per
embedding call, indexing 97 real documents peaked at **9,719 MB** resident memory on a 16 GB laptop, and a first
attempt at a larger run (by the timeline also at batch 256; not logged) was stopped by the memory watchdog when
available RAM fell to 194 MB. 0.2.1 embeds 32 texts per call by default.

Controlled before/after on the same 100-file corpus slice ("Stage A", same laptop, CPU only):

| | 0.2.0 (default batch 256) | 0.2.1 (default batch 32) |
|---|---:|---:|
| Documents indexed / scanned PDFs skipped / ignored | 97 / 2 / 1 | 97 / 2 / 1 |
| Chunks | 15,237 | 15,237 |
| Peak RSS | 9,719 MB | **1,741 MB (−82%)** |
| Wall time (one run each) | 34.0 min | 19.5 min |

Equivalence check: all 97 documents had identical fingerprints, titles, sources, dates and chunk counts, and all
**15,237 chunks** had identical text, character/line offsets and pages and **byte-identical embedding vectors**. The
release also changed lone-surrogate handling, per-file error isolation and `extract` for PDF/DOCX, and the test
environment had a pypdf patch bump; none of those changes the embedding batch, and the identical index shows the
input to the embedder did not change. The memory and time difference is attributed to the batch size. One run per
version; the wall-time gain was not investigated separately.

## Real-corpus scale

- **Collected:** 2,000 public documents (700 text PDFs, 300 complex PDFs, 50 scanned PDFs, 400 DOCX, 300 Markdown,
  250 TXT; 133 source organisations), **2.69 GB**, **42,172 PDF pages** (sum of the collection manifest's page
  counts, scanned PDFs included).
- **Indexed:** a cumulative subset, **"Stage B": 487 documents**, 68,906 chunks, about **5.5 million words**
  (5,502,986), 12 scanned PDFs skipped as having no text layer. Built with 0.2.0 and the embedding batch size set to
  32 at run time (the value 0.2.1 later made the default): 98 minutes, peak RSS 2,345 MB, index about 273 MB
  (272.8 MB database file), SQLite `integrity_check` ok, document and chunk counts matching the run log.
- **Not indexed:** the remaining ~1,500 documents. Larger stages were dropped as adding little evidence for the cost on
  this laptop; nothing here claims the full 2,000 were indexed.

How indexing behaves at this size: [indexing.md](indexing.md).

## Retrieval and answers on real documents (Test 3)

40 frozen questions written against the Stage B corpus: 30 answerable, 7 that should be declined (true abstention)
and 3 with a false premise. Default `ask()` of 0.2.1 (profile `v0.1`, 2,000-token context), Groq
`openai/gpt-oss-120b`, temperature 0, one run.

Retrieval (automatic, 30 answerable questions):

| | Result |
|---|---|
| Gold document ranked first | 30/30 |
| Exact evidence quote inside the 2,000-token context | 25/30 |

Answers, **owner-adjudicated** (manual verdicts of each answer against its cited passages):

| Category | Result |
|---|---|
| Answerable: correct and grounded | **28/30** |
| True abstention: correctly declined | **7/7** |
| False premise: fully corrected | **2/3**, 1/3 partial (Q037) |

Answers, **automatic regex rubric** (written before any answer was read; labels unchanged, not merged with the above):

| Category | Labels |
|---|---|
| Answerable (30) | 23 correct-grounded, 4 correct with weak citation, 2 partial, 1 unnecessary abstention |
| True abstention (7) | 6 abstained, 1 review |
| False premise (3) | 1 corrected, 1 refused only, 1 review |

The two answer tables differ because the rubric missed correct paraphrases and once passed a wrong answer (Q014).
Caveats: most answerable questions name or describe their source document, so finding the document is easier than in
open-ended search, and the hard part is getting the exact passage into the context. The set is small (one question
moves a category by 3–33 points), uses one model, one profile and one context budget, and has no confidence
intervals. Failure analysis: [limitations.md](limitations.md).
