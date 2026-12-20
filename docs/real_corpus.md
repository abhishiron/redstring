# Real-corpus test and indexing memory

This page summarises the measurements on real documents and the 0.2.1 memory fix, with links to the full tables in
the technical case study. Back to the [README](../README.md).

The real-corpus experiments were run in a separate experiment workspace that is not part of this repository. Every
table lives in [technical_case_study.md](technical_case_study.md); the sections below link to them.

## Indexing memory: v0.2.0 → v0.2.1

On the same 100-file slice ("Stage A"), peak memory fell from **9,719 MB** (0.2.0, 256 texts per embedding call) to
**1,741 MB** (0.2.1, 32 per call), with a byte-identical index. Problem, diagnosis and before/after table:
[§4 Ingestion memory problem](technical_case_study.md#4-ingestion-memory-problem),
[§5 Diagnosing](technical_case_study.md#5-diagnosing-the-high-memory-behaviour),
[§6 Reducing embedding batch size](technical_case_study.md#6-reducing-embedding-batch-size),
[§7 v0.2.1 measured results](technical_case_study.md#7-v021-measured-results).

## Real-corpus scale

2,000 public documents collected; a cumulative subset, **"Stage B": 487 documents / 68,906 chunks**, was indexed on
one laptop. Nothing claims the full 2,000 were indexed. Table:
[§8 Real-world corpus experiment](technical_case_study.md#8-real-world-corpus-experiment). How indexing behaves at
this size: [indexing.md](indexing.md).

## Retrieval and answers on real documents (Test 3)

40 frozen questions against Stage B, owner-adjudicated: **28/30** answerable questions correct and grounded, **7/7**
correctly declined, **2/3** false premises fully corrected. Retrieval and answer tables, both scoring sets and the
failure analysis: [§9 Retrieval](technical_case_study.md#9-retrieval-benchmark-methodology-and-results),
[§10 Answer generation](technical_case_study.md#10-answer-generation-evaluation),
[§11 Failure analysis](technical_case_study.md#11-failure-analysis). Limitations drawn from it:
[limitations.md](limitations.md).
