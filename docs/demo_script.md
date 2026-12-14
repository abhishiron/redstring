# Redstring demo script (3–5 minutes)

A small, repeatable terminal demo of Redstring 0.2.1. It indexes the four example files in `examples/notes/` (seconds,
local) and asks a few questions (two LLM calls each). The 2,000-document corpus is **not** indexed live; its results
are shown from the README.

## Before the demo

- Python 3.11+, a terminal with a large font, this repository cloned.
- One LLM key, e.g. `GROQ_API_KEY`. Set it **before** screen sharing; never type or echo it on screen.
- Do a full rehearsal once. It downloads the embedding model (once) and fills the reply cache, so the
  live run is fast and gives the same answers.
- Optional, for a fully repeatable live run: after the rehearsal, set `REDSTRING_CACHE_ONLY=1`. Cached replies are
  replayed, and a changed question fails instead of calling the API.

Setup (rehearsal and live):

```bash
python -m venv .demo-venv
source .demo-venv/bin/activate            # Windows PowerShell: .demo-venv\Scripts\Activate.ps1
pip install redstring-kg
rm -rf demo-notes && cp -r examples/notes demo-notes   # PowerShell: Copy-Item -Recurse examples\notes demo-notes
```

`.demo-venv/` and `demo-notes/` are throwaway folders and are not git-ignored; delete them afterwards. For a rehearsal-cached live run, skip
the `rm -rf` / copy step on the day so that `demo-notes/.redstring/` (index and reply cache) is kept.

## 1. What Redstring does (30 s)

> "Redstring answers questions across a folder of your own documents. Every statement in the answer cites the file and
> line range, or PDF page, it came from. Indexing is local and free; answering uses an LLM endpoint you choose. It is
> a portfolio project: a small installable package plus the evaluation behind it."

```bash
redstring --version          # redstring 0.2.1
redstring --help             # four commands: index, ask, extract, inspect
```

## 2. Index a small folder (40 s)

```bash
ls -R demo-notes             # 4 documents (meeting note with front matter, dated budget review, ops log, handbook) + metadata.jsonl
redstring index demo-notes
```

Expected last line: `4 added, 0 updated, 0 removed, 0 unchanged, 0 skipped; … chunks in the index (words-v1)`.

> "Each file is split into 100-word chunks with their line positions and embedded on this machine. Titles, sources and
> dates come from front matter, a `metadata.jsonl` sidecar or the file name. No API calls so far."

```bash
cd demo-notes
redstring inspect            # documents, chunks, which files have a title / source / date, date range
redstring inspect docs
```

## 3. Ask a question that needs several files (60 s)

```bash
redstring ask "What did we decide about the Acme contract, and did Acme owe us anything later?" -v
```

Point out:

- the sub-queries printed by `-v` (the question split into searches, with any source or date it names);
- the `[n]` markers in the answer and the `Sources:` list: `meetings/vendor-call.md:…`, `2024-04-02 budget review.md:…`,
  `ops-log.txt:…`;
- the last line: provider, model, profile `v0.1`, `2 calls` and the cost, or `cached`.

The facts to expect (wording varies by model): two-year renewal at a 5% discount instead of three years; signed on
March 12; a 1,200 EUR service credit for April after three late shipments.

## 4. Show the evidence behind the answer (40 s)

```bash
redstring ask "What did we decide about the Acme contract, and did Acme owe us anything later?" --show-context
```

> "This is exactly what the model saw: numbered passages with file, line range, source and date, about 2,000 tokens
> at most. The answer may only use these, and each citation points back to one of them."

Optional: `redstring ask "…" --json` shows citations with character offsets, the sub-queries, token usage and latency.

## 5. A question the documents cannot answer (30 s)

```bash
redstring ask "What is Lena Brandt's phone number?"
```

Expected behaviour: the answer says the documents do not answer this (the prompt's wording is "The documents do not
answer this."), and may cite what they do say about Lena Brandt. It should not invent a number.

Optional false-premise question:

```bash
redstring ask "Why did we agree to a three-year renewal with Acme?"
```

Expected behaviour: it corrects the premise (Acme asked for three years; the agreement was two years). Model output is
not guaranteed; if it only declines, say so. That is the same weakness measured in Q037 below.

## 6. The memory fix (40 s, no live run)

Show the README section "Indexing memory: v0.2.0 → v0.2.1".

> "On real PDFs, chunks often hit the embedding model's 512-token limit. Embedding 256 texts per call pushed a
> 97-document index to 9.7 GB of RAM on a 16 GB laptop. I measured token lengths, isolated the embedding batch,
> and changed the default to 32. Same 15,237 chunks, byte-identical vectors, peak memory 1.7 GB instead of 9.7 GB."

```bash
redstring index --help       # shows --embed-batch-size N (default 32)
```

## 7. Real-world evaluation (40 s, no live run)

Show the README sections "Real-corpus scale" and "Retrieval and answers on real documents (Test 3)", or
[technical_case_study.md](technical_case_study.md) §9–11.

> "I collected 2,000 public documents and indexed 487 of them: 68,906 chunks, about 5.5 million words. On 40 frozen
> questions, the gold document ranked first for all 30 answerable ones, but the exact evidence reached the 2,000-token
> context for only 25. After my manual review, 28 of 30 answers were correct and grounded, all 7 unanswerable
> questions were declined, and 2 of 3 false premises were fully corrected. Both answer failures, Q014 and Q024, came
> from context packing inside long documents, not from finding the document. The questions mostly name their
> document, so this is not an open-ended retrieval benchmark, and it is one model and 40 questions."

## Close (10 s)

> "So: a small local index, a two-call ask path with citations, a measured memory fix, and an honest picture of where it
> fails: packing the right passage from long documents."

## After the demo

```bash
cd ..
rm -rf demo-notes .demo-venv          # PowerShell: Remove-Item -Recurse -Force demo-notes, .demo-venv
```
