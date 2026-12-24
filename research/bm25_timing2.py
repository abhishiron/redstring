"""Follow-up to bm25_timing.py (run it first, on the same copy): in-memory build with an ASCII fast path; FTS5 size
after a WAL checkpoint (then drops bm_fts and vacuums). The blob figures are wrong (fixed-width strings); not used.
python research/bm25_timing2.py <same copy> results/bm25_timing2.json"""
import io, json, os, re, sqlite3, sys, time, unicodedata
from collections import Counter
import numpy as np

DB, OUT = sys.argv[1], sys.argv[2]
WORD, CODE = re.compile(r"\w+"), re.compile(r"\w+(?:[.\-/_:§]\w+)+")


def tok(s):
    s = s.lower() if s.isascii() else "".join(
        c for c in unicodedata.normalize("NFD", unicodedata.normalize("NFKC", s).casefold()) if not unicodedata.combining(c))
    return WORD.findall(s) + CODE.findall(s)


db = sqlite3.connect(DB)
db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
with_fts = os.path.getsize(DB)
rows = db.execute("SELECT c.id, coalesce(d.source,''), coalesce(d.title,''), c.text FROM chunks c "
                  "JOIN documents d ON d.id = c.doc_id ORDER BY c.id").fetchall()
texts = [f"{s} {ti} {tx}" for _, s, ti, tx in rows]
t = time.time()
vocab, tid, did, tf = {}, [], [], []
for i, s in enumerate(texts):
    c = Counter(tok(s))
    tid.extend(vocab.setdefault(w, len(vocab)) for w in c); tf.extend(c.values()); did.extend([i] * len(c))
tid = np.array(tid, np.int32); order = np.argsort(tid, kind="stable")
did = np.array(did, np.int32)[order]; tf = np.array(tf, np.uint16)[order]
indptr = np.searchsorted(tid[order], np.arange(len(vocab) + 1)).astype(np.int64)
build = time.time() - t
ascii_share = sum(s.isascii() for s in texts) / len(texts)
# persist: arrays + vocab as one blob
t = time.time(); buf = io.BytesIO()
np.savez(buf, did=did, tf=tf, indptr=indptr, vocab=np.array(list(vocab), dtype=object).astype(str))
blob = buf.getvalue(); save = time.time() - t
t = time.time(); z = np.load(io.BytesIO(blob)); v2 = {w: i for i, w in enumerate(z["vocab"].tolist())}; _ = z["did"], z["tf"]
load = time.time() - t
db.execute("DROP TABLE bm_fts"); db.commit(); db.execute("PRAGMA wal_checkpoint(TRUNCATE)"); db.execute("VACUUM")
without = os.path.getsize(DB)
open(OUT, "w").write(json.dumps({
    "build_s_ascii_fast_path": round(build, 2), "ascii_chunk_share": round(ascii_share, 3),
    "blob_mb": round(len(blob) / 2**20, 1), "blob_save_s": round(save, 2), "blob_load_s": round(load, 2),
    "fts5_growth_mb": round((with_fts - without) / 2**20, 1), "db_mb_without_fts": round(without / 2**20, 1)}, indent=1))
