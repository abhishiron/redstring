"""Phase 6 Step B.5 (option b): the 4,081 Phase 2 claims in a copy of the MultiHop package index, and a descriptive
look at the per-claim confidence levels. No LLM calls.

python -m research.phase6_load_claims load [--force]   copy the index, import the claims (hard span check first)
python -m research.phase6_load_claims describe         confidence levels over all claims + cross-tab with the 40
                                                       Phase 2 precision labels (descriptive only; n = 40)

The original index (data/multihop_md/.redstring/redstring.db, used by the frozen-200 repro) is only read, through a
read-only connection and the SQLite backup API.
"""
import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path

from redstring.claims import Claim, text_hash
from redstring.extract_folder import insert_claim
from redstring.ingest import file_text, fingerprint, load_sidecar
from redstring.retrieval import norm
from redstring.store import Store, now

MD_DIR = Path("data/multihop_md")
SRC_DB = MD_DIR / ".redstring" / "redstring.db"
DST_DB = Path("data/phase6/multihop_claims.db")
CLAIMS_FILE = Path("results/phase2_claims_all_wandb_extract-v4.json")
PRECISION_FILE = Path("results/phase2_precision40.json")
LOAD_OUT = Path("results/phase6_load_claims.json")
DESCRIBE_OUT = Path("results/phase6_confidence.json")
EXPECTED = 4081


def path_of(article: int | str) -> str:
    """Phase 2 doc_id / article index i -> the exported file (research.phase4_repro.export_markdown: corpus order)."""
    return f"{int(article):04d}.md"


def copy_index(force: bool):
    if DST_DB.exists() and not force:
        sys.exit(f"{DST_DB} exists; pass --force to rebuild it")
    DST_DB.parent.mkdir(parents=True, exist_ok=True)
    for suffix in ("", "-wal", "-shm"):
        Path(str(DST_DB) + suffix).unlink(missing_ok=True)
    src = sqlite3.connect(f"file:{SRC_DB.resolve().as_posix()}?mode=ro", uri=True)
    dst = sqlite3.connect(DST_DB)
    src.backup(dst)
    src.close()
    dst.close()


def load(force: bool = False) -> int:
    rows = json.loads(CLAIMS_FILE.read_text(encoding="utf-8"))["rows"]
    claims = [(r["article"], Claim.model_validate(c)) for r in rows for c in r["claims"]]
    articles = sorted({r["article"] for r in rows})
    assert len(claims) == EXPECTED, len(claims)
    copy_index(force)
    store = Store(DST_DB)
    docs = {r["path"]: dict(r) for r in store.db.execute("SELECT id, path, sha256, body_offset FROM documents")}
    sidecar = load_sidecar(MD_DIR)

    # hard check before any insert: every span's text and sha256 equal the file text at the mapped offsets
    texts, bad, ok = {}, [], 0
    for a in articles:
        p = path_of(a)
        f = MD_DIR / p
        raw = f.read_bytes()
        if p not in docs or fingerprint(f, raw, sidecar.get(p)) != docs[p]["sha256"]:
            bad.append({"article": a, "path": p, "why": "not in the index or changed since indexing"})
            continue
        texts[p] = file_text(f, raw)[0]
    for a, c in claims:
        p = path_of(a)
        if p not in texts:
            continue
        if c.evidence.doc_id != str(a):
            bad.append({"article": a, "why": f"evidence doc_id {c.evidence.doc_id} != article"})
            continue
        bo = docs[p]["body_offset"]
        span = texts[p][bo + c.evidence.start:bo + c.evidence.end]
        if span != c.evidence.text or text_hash(span) != c.evidence.sha256:
            bad.append({"article": a, "path": p, "start": c.evidence.start, "why": "span text/sha256 mismatch",
                        "expected": c.evidence.text[:80], "found": span[:80]})
        else:
            ok += 1
    print(f"span check: {ok}/{len(claims)} evidence spans match the file text at the mapped offsets; "
          f"problems: {len(bad)}")
    if bad:
        store.close()
        for suffix in ("", "-wal", "-shm"):
            Path(str(DST_DB) + suffix).unlink(missing_ok=True)
        for b in bad[:10]:
            print("  ", b)
        print("STOP: not all evidence spans match; nothing imported (copy deleted)")
        return 1

    with store.db:
        for a, c in claims:
            insert_claim(store, docs[path_of(a)], c)
        store.db.executemany("UPDATE documents SET extracted_at = ? WHERE path = ?",
                             [(now(), path_of(a)) for a in articles])
    n = store.db.execute("SELECT COUNT(*) FROM claims").fetchone()[0]
    stored = store.db.execute("SELECT c.evidence, c.evidence_start, c.evidence_end, d.path FROM claims c"
                              " JOIN documents d ON d.id = c.doc_id").fetchall()
    file_ok = sum(texts[r["path"]][r["evidence_start"]:r["evidence_end"]] == r["evidence"] for r in stored)
    out = {"source_claims": CLAIMS_FILE.as_posix(), "source_index": SRC_DB.as_posix(), "index": DST_DB.as_posix(),
           "claims_in_file": len(claims), "claims_stored": n, "stored_spans_matching_file_offsets": file_ok,
           "entities": store.db.execute("SELECT COUNT(*) FROM entities").fetchone()[0],
           "documents": len(docs), "extracted_documents": len(articles),
           "status": dict(Counter(c.status for _, c in claims)),
           "grounding_distance": dict(Counter(c.grounding_distance for _, c in claims))}
    store.close()
    assert n == EXPECTED and file_ok == EXPECTED, out
    LOAD_OUT.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=1))
    return 0


def describe() -> int:
    """Confidence level distribution over all stored claims and a cross-tab against the 40 Phase 2 precision labels.
    Descriptive only: no decision depends on it, and n = 40 (already seen) cannot validate the levels."""
    from redstring.tools import claim_confidence

    db = sqlite3.connect(f"file:{DST_DB.resolve().as_posix()}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    conf = claim_confidence(db)
    rows = db.execute("SELECT c.id, c.relation, c.evidence, c.status, c.grounding_distance, d.path, s.name AS subject,"
                      " o.name AS object FROM claims c JOIN documents d ON d.id = c.doc_id"
                      " JOIN entities s ON s.id = c.subject_id JOIN entities o ON o.id = c.object_id").fetchall()
    levels = Counter(conf[r["id"]]["level"] for r in rows)
    by_gd = Counter((r["grounding_distance"], conf[r["id"]]["level"]) for r in rows)
    support = Counter(min(conf[r["id"]]["supporting_documents"], 3) for r in rows)
    key = lambda path, s, rel, o, ev: (path, norm(s), rel, norm(o), ev)  # noqa: E731
    index = {}
    for r in rows:
        index.setdefault(key(r["path"], r["subject"], r["relation"], r["object"], r["evidence"]), []).append(r["id"])
    labels = json.loads(PRECISION_FILE.read_text(encoding="utf-8"))["claims"]
    cross, unmatched = Counter(), []
    for lab in labels:
        ids = index.get(key(path_of(lab["article"]), lab["subject"], lab["relation"], lab["object"], lab["evidence"]))
        if not ids:
            unmatched.append(lab["n"])
            continue
        cross[(conf[ids[0]]["level"], lab["grade"])] += 1
    grades = ("correct", "borderline", "wrong")
    out = {"note": "descriptive only; confidence is an uncalibrated ordinal label, not a probability. The 40 labels "
                   "were seen before (Phase 2) and n = 40 cannot validate anything.",
           "claims": len(rows), "levels": {k: levels[k] for k in ("high", "medium", "low")},
           "levels_by_grounding_distance": {gd: {lv: by_gd[(gd, lv)] for lv in ("high", "medium", "low")}
                                            for gd in ("same_sentence", "adjacent", "document")},
           "supporting_documents": {"1": support[1], "2": support[2], "3+": support[3]},
           "precision40_cross_tab": {lv: {g: cross[(lv, g)] for g in grades} for lv in ("high", "medium", "low")},
           "precision40_matched": len(labels) - len(unmatched), "precision40_unmatched": unmatched}
    DESCRIBE_OUT.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=1))
    return 0


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["load"]:
        return load(force="--force" in argv)
    if argv[:1] == ["describe"]:
        return describe()
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
