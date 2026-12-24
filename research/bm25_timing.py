"""BM25 backends at Stage B scale (68,906 chunks), on a COPY of the index (it adds a bm_fts table). No LLM calls.
in-memory: numpy CSR postings built at load; fts5: contentless FTS5 table inside the SQLite copy. v0.5.0 design A3.
python research/bm25_timing.py <copy of stage_B/redstring.db> results/bm25_timing.json"""
import gc, json, math, os, random, re, sqlite3, sys, time, unicodedata
from collections import Counter
import numpy as np, psutil

DB, OUT = sys.argv[1], sys.argv[2]
proc = psutil.Process()
rss = lambda: proc.memory_info().rss / 2**20

WORD = re.compile(r"\w+")
CODE = re.compile(r"\w+(?:[.\-/_:§]\w+)+")  # 4.2.1, ISO-27001, v0.4.1 also kept whole


def tok(s):
    s = unicodedata.normalize("NFKC", s).casefold()
    s = "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c))
    return WORD.findall(s) + CODE.findall(s)


db = sqlite3.connect(DB)
t = time.time()
rows = db.execute("SELECT c.id, coalesce(d.source,''), coalesce(d.title,''), c.text FROM chunks c "
                  "JOIN documents d ON d.id = c.doc_id ORDER BY c.id").fetchall()
texts = [f"{s} {ti} {tx}" for _, s, ti, tx in rows]
ids = [r[0] for r in rows]
N = len(texts)
print("chunks", N, "load s", round(time.time() - t, 2))

random.seed(0)
queries = []
for _ in range(40):  # 8-word windows from random chunks: realistic mix of rare and common words
    w = texts[random.randrange(N)].split()
    j = random.randrange(max(1, len(w) - 8))
    queries.append(" ".join(w[j:j + 8]))
queries += ["ISO 27001 section 4.2.1", "GDPR Article 17 right to erasure", "v0.4.1 release notes", "RFC 9110 HTTP semantics",
            "what does the design paper say about latency", "Größe der Datei", "données personnelles"]

# ---------- in-memory CSR ----------
gc.collect(); m0 = rss(); t = time.time()
vocab, term_ids, doc_ids, tfs, L = {}, [], [], [], np.zeros(N, np.float32)
for i, s in enumerate(texts):
    c = Counter(tok(s)); L[i] = sum(c.values())
    for w, n in c.items():
        term_ids.append(vocab.setdefault(w, len(vocab))); doc_ids.append(i); tfs.append(n)
term_ids = np.array(term_ids, np.int32); doc_ids = np.array(doc_ids, np.int32); tfs = np.array(tfs, np.float32)
order = np.argsort(term_ids, kind="stable")
doc_ids, tfs = doc_ids[order], tfs[order]
indptr = np.zeros(len(vocab) + 1, np.int64); np.add.at(indptr, term_ids + 1, 1); indptr = np.cumsum(indptr)
del term_ids, order; gc.collect()
build = time.time() - t; mem = rss() - m0
norm = 1.2 * (0.25 + 0.75 * L / L.mean())


def bm_mem(q, k=200):
    s = np.zeros(N, np.float32)
    for w in set(tok(q)):
        v = vocab.get(w)
        if v is None:
            continue
        a, b = indptr[v], indptr[v + 1]; d, f = doc_ids[a:b], tfs[a:b]
        s[d] += math.log(1 + (N - (b - a) + .5) / ((b - a) + .5)) * f * 2.2 / (f + norm[d])
    top = np.argpartition(-s, k)[:k]
    return [ids[i] for i in top[np.argsort(-s[top])] if s[i] > 0]


lat = []
for q in queries:
    t = time.time(); bm_mem(q); lat.append(time.time() - t)
pairs = len(doc_ids)
res = {"in_memory": {"build_s": round(build, 2), "rss_mb": round(mem, 1), "vocab": len(vocab), "postings": pairs,
                     "array_mb": round((doc_ids.nbytes + tfs.nbytes + indptr.nbytes + L.nbytes) / 2**20, 1),
                     "query_ms_median": round(1000 * np.median(lat), 1), "query_ms_p90": round(1000 * np.percentile(lat, 90), 1)}}

# ---------- FTS5 contentless ----------
size0 = os.path.getsize(DB)
db.execute("DROP TABLE IF EXISTS bm_fts")
t = time.time()
db.execute("CREATE VIRTUAL TABLE bm_fts USING fts5(body, content='', tokenize='unicode61 remove_diacritics 2')")
db.executemany("INSERT INTO bm_fts(rowid, body) VALUES (?, ?)", zip(ids, texts))
db.commit(); db.execute("INSERT INTO bm_fts(bm_fts) VALUES ('optimize')"); db.commit()
fbuild = time.time() - t
db.close(); gc.collect()
fsize = os.path.getsize(DB) - size0


def fq(q):
    toks = re.findall(r"\w+", q.casefold())
    return " OR ".join(f'"{w}"' for w in dict.fromkeys(toks))


m0 = rss(); t = time.time()
db = sqlite3.connect(DB)
db.execute("SELECT rowid FROM bm_fts WHERE bm_fts MATCH ? ORDER BY bm25(bm_fts) LIMIT 200", (fq(queries[0]),)).fetchall()
cold = time.time() - t
flat = []
for q in queries:
    t = time.time()
    db.execute("SELECT rowid FROM bm_fts WHERE bm_fts MATCH ? ORDER BY bm25(bm_fts) LIMIT 200", (fq(q),)).fetchall()
    flat.append(time.time() - t)
res["fts5"] = {"build_s": round(fbuild, 2), "db_growth_mb": round(fsize / 2**20, 1), "first_query_s": round(cold, 3),
               "rss_mb": round(rss() - m0, 1), "query_ms_median": round(1000 * np.median(flat), 1),
               "query_ms_p90": round(1000 * np.percentile(flat, 90), 1), "query_ms_max": round(1000 * max(flat), 1)}

# ---------- agreement of top 10 on the 40 sampled queries ----------
ov = []
for q in queries[:40]:
    a = bm_mem(q, 200)[:10]
    b = [r[0] for r in db.execute("SELECT rowid FROM bm_fts WHERE bm_fts MATCH ? ORDER BY bm25(bm_fts) LIMIT 10", (fq(q),))]
    ov.append(len(set(a) & set(b)) / 10)
res["top10_overlap_mean"] = round(float(np.mean(ov)), 3)

# ---------- tokenising examples ----------
ex = ["ISO-27001 §4.2.1", "v0.4.1", "GPT-4o", "Größe", "données", "東京都の人口", "Москва 2023"]
res["tokens_in_memory"] = {e: tok(e) for e in ex}
tdb = sqlite3.connect(":memory:")
tdb.execute("CREATE VIRTUAL TABLE t USING fts5(b, tokenize='unicode61 remove_diacritics 2')")
tdb.execute("CREATE VIRTUAL TABLE tv USING fts5vocab(t, 'row')")
res["tokens_fts5"] = {}
for e in ex:
    tdb.execute("DELETE FROM t"); tdb.execute("INSERT INTO t VALUES (?)", (e,))
    res["tokens_fts5"][e] = [r[0] for r in tdb.execute("SELECT term FROM tv")]
open(OUT, "w", encoding="utf-8").write(json.dumps(res, ensure_ascii=False, indent=1))
