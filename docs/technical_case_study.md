# Building Redstring: Practical Lessons from Retrieval, Ingestion and Grounded Answering

Redstring 0.2.1 (`pip install redstring-kg`). This case study covers the engineering decisions behind the package
and what a stress test on real documents showed. Every number names the version, data and configuration that
produced it. The real-corpus runs were done in a separate experiment workspace whose raw outputs (per-question JSONL
files, resource samples, hashes) are not part of this repository.

## 1. Problem and motivation

A folder of notes, reports and regulations answers questions badly through keyword search, and a chatbot's answer
cannot be checked. The goal was a tool that:

- runs on a laptop, with no server or vector database to operate;
- answers questions that need facts from several files, taking each file's source and date into account;
- shows exactly where each statement came from (file and line range, or PDF page);
- says so when the documents do not contain the answer.

It is a portfolio project. The aim is to show measured engineering decisions, including the ones that did not work,
not to build a product.

## 2. System architecture

Two paths share one SQLite file ([architecture.md](architecture.md) has the full diagram):

- **index** (local, free): read files → clean PDF/DOCX text → attach title/source/date → split into 100-word chunks
  (20-word overlap) with line and page positions → embed locally with `BAAI/bge-small-en-v1.5` → store chunks and
  float32 vectors.
- **ask** (two LLM calls): an LLM splits the question into 1–3 sub-queries, each with the sources and dates the
  question names → per sub-query, cosine ranking over all chunks with chunks from matching sources/dates first → pack
  whole chunks into a 2,000-token context shared between the sub-queries → an answer call that may use only the
  numbered passages and must cite them → `[n]` mapped back to file, lines and pages.

A third command, `extract`, writes LLM-extracted claims and entities into the same file. It started the project (the
"kg" in `redstring-kg`), but **`ask` does not read its output**: on the MultiHop-RAG benchmark an entity index built
from those claims added no answer value (Phase 3), so the shipped question-answering path is decomposition plus
metadata-aware vector retrieval, not graph retrieval.

## 3. Technical stack and design decisions

| Decision | Why | Cost |
|---|---|---|
| SQLite file + brute-force cosine search | One file to copy or delete; no service to run; exact search | All vectors are loaded per query; comfortable to about 200,000 chunks |
| Local ONNX embeddings (fastembed, bge-small, 384-d) | Indexing is free and private; no network after the model download | English-only, small model; embedding on a CPU dominates indexing time |
| 100-word chunks, 20 overlap | The setting the benchmark results were tuned and reproduced with | Long documents produce many similar chunks (see §11) |
| LLM decomposition with sources and dates | Questions like "what did the CRS brief say in March?" need a source and date, not only similarity. On MultiHop-RAG (200 dev questions, label style) this raised accuracy from 68.5% (137/200, plain vector search) to 84.0% (168/200) | One extra LLM call; a wrong source choice can push the right document down (§9) |
| Source/date match as priority, not a hard filter | A missed or wrong source name should not empty the result | Matching but irrelevant chunks still come first |
| Fixed 2,000-token context | Cheap, predictable answer calls (about $0.0005–0.0007 per question on Groq in Test 3) | The answer passage can miss the budget (§9, §11) |
| Answer prompt: only these passages, cite each statement, say when they do not answer | Makes answers checkable and makes "no answer" a normal outcome | Relies on the model following the prompt; verified only by evaluation |
| Keys from environment variables only; reply cache under `.redstring/` | No secrets in files Redstring writes; repeatable, cheap evaluation runs | Users must set variables themselves |

## 4. Ingestion memory problem

The 0.2.0 stress test collected 2,000 public documents (PDF, DOCX, Markdown, TXT) and indexed them in cumulative
stages on a 16 GB Windows laptop, under a watchdog that stops the run if available RAM stays low.

- **Stage A** (100 files: 97 indexed, 2 scanned PDFs skipped, 1 ignored; 15,237 chunks) finished, but peaked at
  **9,719 MB resident memory** with 0.2.0's defaults.
- A first attempt at **Stage B** (500 files) was stopped by the watchdog's emergency rule when available RAM fell to
  **194 MB**. Its batch size was not logged; the timeline indicates it was still the default 256.
- The first Stage A attempt had also died after 144 s on an unrelated bug: pypdf produced lone surrogate characters
  in a PDF's text, the tokenizer raised, and the whole run stopped with nothing stored.

A tool that needs 9.7 GB to index 100 documents is not usable on the laptops it was meant for.

## 5. Diagnosing the high-memory behaviour

Memory during the extract phase of Stage A stayed near 314 MB, so reading PDFs was not the cause; the peak came during
embedding. Three facts pointed at the embedding batch:

1. `vector.embed_passages` passed 256 texts per call to fastembed.
2. A token-length pre-check over all chunks showed real PDF/DOCX chunks are long: in Stage A, 60 chunks hit the
   model's 512-token limit, and the mean padded length of the 256-text batches, in index order, was 307.6 tokens
   (10 of 60 batches padded to 512).
3. A transformer batch is padded to its longest text, so activation memory grows with batch size × padded length,
   and attention buffers with the square of the padded length. A 256 × 512 batch is far larger than a 32 × 512
   batch.

This is the explanation consistent with the measurements below; individual ONNX buffers were not profiled.

**Isolated check** (0.2.0, package unchanged, batch size passed at run time): a workload of 2,078 chunks
from 17 complex PDFs (mean 204 tokens; 11 chunks at the 512-token limit; 4 of 65 batches padded to 512), embedded
at batch 32, peaked at **1,700 MB RSS** at 10.7 chunks/s.
The vectors were compared against batch-256 vectors: 2,048 of 2,048 compared vectors were exactly equal (cosine 1.0,
max absolute difference 0.0), as were the 300 longest Stage A chunks (300 of 300, 332–512 tokens). This was a
sample; the full 15,237-chunk comparison is in §7.

## 6. Reducing embedding batch size

The fix was a constant, not a redesign:

- `EMBED_BATCH_SIZE = 32` in `vector.py`, exposed as `redstring index --embed-batch-size N` and
  `Redstring(folder).index(embed_batch_size=N)` for machines with more memory.

Stage B was then run with 0.2.0 and batch size 32 passed at run time: 487 documents indexed, **68,906 chunks**,
**peak RSS 2,345 MB**, flat across all 30 embedding groups (2,206 → 2,345 MB), 98 minutes, 12.7 chunks/s.

The same release (0.2.1) fixed the other failures found by the stress test:

- lone surrogate characters from PDF/DOCX text become U+FFFD instead of crashing the tokenizer;
- a file that fails to read or embed is skipped with its reason and the run continues (a failing embedding group is
  retried per document so only the bad document is lost);
- `extract` reads PDF and DOCX files (0.2.0 had skipped them).

## 7. v0.2.1 measured results

A controlled before/after: the same 100-file Stage A slice, re-indexed with 0.2.1 from PyPI, **no batch-size
override** (the package's own default), into a new database, on the same laptop.

| | 0.2.0 (default 256) | 0.2.1 (default 32) |
|---|---:|---:|
| Documents indexed / skipped / ignored | 97 / 2 / 1 | 97 / 2 / 1 |
| Chunks | 15,237 | 15,237 |
| Peak RSS | 9,719 MB | **1,741 MB (−82%)** |
| Wall time (one run each) | 2,038 s | 1,172 s |
| Embedding throughput (one run each) | 7.8 chunks/s | 13.9 chunks/s |
| Database size | 62,345,216 bytes | 62,345,216 bytes |

**Equivalence.** Every document's fingerprint, title, source, date and chunk count matched. All **15,237 chunks**
matched on text, character and line offsets and page numbers, and all 15,237 embedding vectors were
**byte-identical**. So the change altered memory and speed, not the index.

**Attribution.** 0.2.1 also changed surrogate handling, error isolation and `extract`, and the test environment had a
pypdf patch bump (7.3.0 → 7.3.1). None of these changes how many texts go into one embedding call, and the identical
chunks show the embedder received the same input. The memory reduction is therefore attributed principally to the
batch size. Caveats: one run per version, and 0.2.0's Stage A ran under memory pressure, which probably inflated its
wall time; the speed gain was not investigated separately.

A small robustness run with 0.2.1 also passed: the two PDFs that had crashed 0.2.0 were indexed (16 and 54 chunks,
with 3 and 2 chunks containing U+FFFD), and a truncated PDF was skipped with a reason while the run continued. It did
not exercise the new catch-all branch for unexpected exception types.

## 8. Real-world corpus experiment

| | Value |
|---|---|
| Documents collected | **2,000** public documents: 700 text PDFs, 300 complex PDFs (papers, statistical reports), 50 scanned PDFs, 400 DOCX, 300 Markdown, 250 TXT; 133 source organisations; licences and provenance recorded |
| Size | **2.69 GB**; **42,172 PDF pages** (sum of the manifest's page counts, scanned PDFs included) |
| Indexed | **Stage B: 487 documents** (cumulative, contains Stage A), **68,906 chunks**, **5,502,986 words**, 12 scanned PDFs skipped, index about 273 MB (272.8 MB database file; the 17.2 MB write-ahead log present during the run is temporary), `integrity_check` ok |
| Not indexed | About 1,500 documents. Larger stages were dropped: the chunk counts for every document were already known from a pre-check, memory at batch 32 was flat, and more legislation chunks would not have tested anything new on this laptop |

Stage B is the corpus the retrieval and answer evaluation below ran on. Nothing here claims all 2,000 documents were
indexed.

## 9. Retrieval benchmark methodology and results

**Questions (`real_v1`).** 40 questions written against Stage B documents and frozen with hashes before any run: 20
answerable from Stage A documents, 10 answerable only from Stage B documents, 7 that should be declined (the
documents do not contain the answer, often with a tempting near-miss in a similar document), and 3 with a false
premise. A separate answer key holds the gold document, quote and page/line reference; the runners never opened it.

**Configuration.** 0.2.1 default retrieval (profile `v0.1`, style `answer`, 2,000-token budget, top 60 chunks
saved), decomposition by Groq `openai/gpt-oss-120b` at temperature 0, one call per question, cached. Indexes opened as
byte copies; their hashes were checked before and after.

**What was measured, separately:**

- **Retrieval success:** the rank of the gold document among distinct documents.
- **Exact evidence reaching context:** whether the key's quote appears in the passages that fit the 2,000-token budget
  (what the answer model actually sees).

| | Stage A (15,237 chunks) Q001–Q020 | Stage B (68,906 chunks) Q001–Q020 | Stage B Q021–Q030 |
|---|---|---|---|
| Gold document at rank 1 | 19/20 | 20/20 | 10/10 |
| Gold document in context | 19/20 | 20/20 | 10/10 |
| Exact quote in context | 17/20 | 18/20 | **7/10** |
| Exact quote in top 60 | 20/20 | 20/20 | 9/10 |

Findings:

- **Document retrieval was near ceiling, and that is partly by construction:** most questions name or describe their
  source document ("in the CRS brief about…"). This is not an open-ended retrieval benchmark.
- **The informative metric is exact evidence in context:** 25/30 on Stage B. The misses were inside long documents —
  a 23-page Census report and an 1,800-line Kubernetes design document — where other chunks of the right document
  filled the budget first.
- **Decomposition can hurt.** In Stage A, Q013's decomposer chose a similar but wrong source name; the source-priority
  ranking then put the wrong source's chunks first and the gold document fell out of the context. In Stage B the
  prompt does not list sources (55 > 50), no source was chosen, and the gold document ranked first. The two stages
  therefore differ in prompt as well as size; the experiment cannot separate the two effects.
- More distractors (4.5× the chunks) caused no measured regression on Q001–Q020.

## 10. Answer-generation evaluation

**Configuration.** Default `Redstring.ask()` of 0.2.1 (profile `v0.1`, prompt `answer-cited-v1`, all optional checks
off), Groq `openai/gpt-oss-120b`, temperature 0, 2,000-token context, one live run per question. The contexts were
verified byte-equal to the saved retrieval for all 40 questions, so retrieval and answer results describe the same
inputs.

**Scoring, two independent sets.**

- **Automatic rubric:** regex fact groups written from the answer key *before any answer was read*, plus citation
  checks (which documents are cited, whether the key quote is inside the cited passages, numbers not found in the
  context). Ambiguous cases are labelled REVIEW, never given a favourable default.
- **Owner adjudication:** the project owner read each disputed answer against its cited passages and approved final
  manual verdicts. These are human judgements and are reported separately; they are not scorer output.

The distinctions that matter:

| Measure | Meaning |
|---|---|
| Retrieval success | The right document is ranked highly |
| Exact evidence in context | The passage that states the answer is among the passages sent to the model |
| Answer correctness | The answer states the gold facts |
| Citation grounding | The cited passages actually state what the answer says |
| Correct abstention | For an unanswerable question, the model says the documents do not answer it and does not borrow a near-miss |
| Premise correction | For a false-premise question, the model says the premise is wrong, not merely that it cannot answer |

**Results: owner-adjudicated (final, manual verdicts).**

| Category | n | Owner-adjudicated |
|---|---|---|
| Answerable | 30 | **28/30** correct and grounded |
| True abstention | 7 | **7/7** correct |
| False premise | 3 | **2/3** fully corrected · 1/3 partial (Q037) |

**Results: automatic rubric (scorer output, unchanged; not merged with the table above).**

| Category | n | Automatic rubric labels |
|---|---|---|
| Answerable | 30 | 23 CORRECT_GROUNDED · 4 CORRECT_WEAK_CITATION · 2 PARTIAL · 1 UNNECESSARY_ABSTENTION |
| True abstention | 7 | 6 ABSTAINED · 1 REVIEW |
| False premise | 3 | 1 CORRECTED · 1 REFUSED_ONLY · 1 REVIEW |

The categories are not combined into one accuracy figure. Why the two sets differ: the regexes missed legitimate
paraphrases and formats (Q008 "1 × 10⁻⁵" for "1e-5", Q028, Q035, Q036); three answers were marked weak because the
key quote was not cited, although another cited passage of the same document states the same fact (Q015, Q025, Q029);
and Q014 was a rubric false positive. The rubric was not edited after answers were read; one scorer bug (a Unicode
non-breaking hyphen not folded to "-") was fixed and disclosed.

Other observations, from both sets:

- All 40 answers cite at least one valid passage, and every answer cites only its gold or supporting document.
- No invented numbers were found, apart from format conversions and one correct subtraction.
- In the abstention questions, near-miss material was in the context (a different legal subsection, a companion Act's
  due date, seven near-identical postal-contract notices) and was not used.

## 11. Failure analysis

| Question | Where it failed | What happened |
|---|---|---|
| **Q014** | Context packing | The gold document was ranked first, but the chunk stating the first step (lines 216–218) was not packed. The model wrote a plausible but wrong first step from nearby passages. The automatic rubric scored it as correct; only manual review caught it. |
| **Q024** | Context packing | A table on page 8 of a Census report was in the top 60 but not in the context, which held seven other pages between 10 and 23. The model said the documents did not give the figure: honest, but an unnecessary abstention. |
| **Q037** | Generation | The cited passages said the notice was a withdrawal of one "published in error", and so invited no comments. The answer said there was no comment deadline but did not state that the premise was wrong. Partial. |
| Q015, Q025, Q029 | Packing (absorbed) | Exact quote not in context; the answer was still correct from another passage of the same document. |
| Q033 | Packing (absorbed) | The relevant sentence was just past the budget; the model still declined correctly and did not supply an email address from general knowledge. |
| Stage A Q013 | Decomposition | Similar but wrong source chosen; gold document dropped out of the context. |
| Minor | Grounding | Q004 slightly over-reads its passage; Q036 attributes a withdrawal to the permit holders without evidence. |

Two retrieval gaps became answer failures; four were absorbed. The one generation failure had the evidence in front of
it. **The weakest link is context packing inside long documents, not document retrieval.**

## 12. Limitations and lessons learned

Limitations of the evidence:

- Small sets: 30 answerable, 7 abstention and 3 false-premise questions; one question moves a category by 3–33
  points; no confidence intervals and no claim of statistical significance.
- One model, one profile (`v0.1`), one 2,000-token budget, one run at temperature 0. No baseline was run on
  `real_v1`, and profile `v0.2` was not evaluated on it.
- Questions name their documents, so document recall is easier than in open-ended search.
- The owner-adjudicated scores rest on human judgement and are not reproducible by the scorer.
- Memory results come from one laptop and one run per configuration.

Lessons:

1. **Test on real documents early.** The memory problem, the surrogate crash and the long-document packing failures
   were all found only once a few hundred real files were indexed and questioned.
2. **Defaults are product decisions.** One constant decided whether the package fit on a 16 GB laptop.
3. **Prove a fix changes nothing else.** Byte-identical vectors over all 15,237 chunks made the memory fix
   uncontroversial.
4. **Measure evidence in context, not just document recall.** Document rank was 30/30 at rank 1; exact evidence in
   context was 25/30, and that gap explains both answerable failures.
5. **Keep automatic and manual scores apart.** The regex rubric under-counted correct paraphrases and once
   over-counted a wrong answer; reporting both sets keeps the numbers honest.
6. **Freeze questions and hash outputs before scoring.** It made every later number auditable.

## 13. What I would improve next

These are proposals, not shipped features:

1. **Context packing within a document:** after the document is found, choose its passages by similarity to the
   sub-query and diversity of position, rather than global rank order, and measure exact-evidence-in-context on a new
   frozen question set (`real_v1` has now been used for diagnosis, so it no longer gives an unbiased check).
2. **Lexical matching** (for example BM25 fused with the vector ranking) for exact identifiers, section numbers and
   codes, evaluated against the current ranking on the same questions.
3. **A source-choice safeguard** in decomposition, so a similar but wrong source name does not demote the right
   document.
4. **Harder questions** that do not name their document, plus a baseline and the `v0.2` profile on the same frozen set.
5. **Streaming and resumable ingestion**, so memory and restart cost do not grow with the number of new chunks.
