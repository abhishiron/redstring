"""Optional claim extraction over an indexed folder (Phase 2 extract-v4, single pass, news schema by default).

Costs tokens, so estimate() comes first: packs are built locally and their prompts counted with tiktoken; completion
tokens are estimated from the Phase 2 ratio. Only documents not yet extracted (or changed and re-indexed) are sent.
"""
import json
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import openai

from redstring.answer import PRICE
from redstring.chunking import chunk_text, n_tokens, pack, skip_reason
from redstring.extract import extract_pack, number_sentences, system_prompt
from redstring.grounding import join_wrapped_lines
from redstring import loaders
from redstring.ingest import file_text, fingerprint, load_sidecar
from redstring.normalizers import abbreviations
from redstring.retrieval import norm
from redstring.schema import load_schema
from redstring.store import Store, now

COMPLETION_RATIO = 2_529_691 / 2_676_902  # Phase 2, 609 news articles: completion / prompt tokens
PHASE2_REFERENCE = "Phase 2 reference: 609 news articles, 1,563 packs, $1.92 on W&B gpt-oss-120b"
DOMAIN = "news articles"  # the validated extract-v4 prompt text


@dataclass
class Estimate:
    documents: int
    packs: int
    prompt_tokens: int
    completion_tokens: int  # estimated
    cost_usd: float | None  # None when the model's price is unknown
    model: str
    skipped: list[tuple[str, str]] = field(default_factory=list)  # (path, reason)
    chunks: int = 0  # extraction chunks in those documents (PDF / DOCX included)


@dataclass
class ExtractReport:
    documents: int
    packs: int
    failed_packs: int
    claims: int
    rejected: int
    prompt_tokens: int
    completion_tokens: int
    cost_usd: float | None
    skipped: list[tuple[str, str]] = field(default_factory=list)
    rejections: dict[str, int] = field(default_factory=dict)  # reason -> claims rejected for it, most first


def _jobs(store: Store, folder: Path, unwrap: bool = False) -> tuple[list[dict], list[tuple[str, str]]]:
    """Documents to extract, each with its body (re-read from disk) and packs; files changed since indexing are
    skipped (the stored chunks would no longer match). unwrap (custom schemas): a PDF line that wraps inside a
    sentence is joined to the next (same length, so offsets are unchanged); built-in schemas read PDFs as in Phase 2."""
    sidecar = load_sidecar(folder)
    docs, skipped = [], []
    for d in store.db.execute("SELECT id, path, sha256, title, source, date, body_offset FROM documents "
                              "WHERE extracted_at IS NULL ORDER BY path"):
        f = folder / d["path"]
        if not f.exists():
            skipped.append((d["path"], "file missing; run redstring index"))
            continue
        raw = f.read_bytes()
        side = sidecar.get(d["path"])
        if fingerprint(f, raw, side) != d["sha256"]:
            skipped.append((d["path"], "changed since indexing; run redstring index"))
            continue
        try:
            body = file_text(f, raw)[0][d["body_offset"]:]  # PDF / DOCX: the extracted text, as indexed
            if unwrap and f.suffix.lower() == ".pdf":
                body = join_wrapped_lines(body)
        except (loaders.MissingExtra, loaders.Unreadable) as e:
            skipped.append((d["path"], str(e)))
            continue
        key = str(d["id"])
        chunks = [c for c in chunk_text(key, body) if skip_reason(c["text"]) is None]
        meta = {k: v for k, v in (("source", d["source"]), ("published", (d["date"] or "")[:10])) if v}
        docs.append({**dict(d), "key": key, "body": body, "meta": meta, "packs": pack(chunks), "n_chunks": len(chunks)})
    return docs, skipped


def _price(model: str, p: int, c: int) -> float | None:
    if model not in PRICE:
        return None
    return round((p * PRICE[model][0] + c * PRICE[model][1]) / 1e6, 4)


def estimate(store: Store, folder: Path, model: str, schema: str = "news") -> Estimate:
    sch = load_schema(schema)
    docs, skipped = _jobs(store, folder, unwrap=not sch.builtin)
    system_tokens = n_tokens(system_prompt(sch, DOMAIN))
    prompt = sum(system_tokens + n_tokens(number_sentences(p, {d["key"]: d["body"]}, {d["key"]: d["meta"]})[0])
                 for d in docs for p in d["packs"])
    completion = round(prompt * COMPLETION_RATIO)
    return Estimate(documents=len(docs), packs=sum(len(d["packs"]) for d in docs), prompt_tokens=prompt,
                    completion_tokens=completion, cost_usd=_price(model, prompt, completion), model=model,
                    skipped=skipped, chunks=sum(d["n_chunks"] for d in docs))


def _with_429_wait(fn, *a, **kw):
    for _ in range(30):
        try:
            return fn(*a, **kw)
        except openai.RateLimitError:  # W&B: concurrency limit; the SDK's own retries were not enough
            time.sleep(10)
    raise RuntimeError("Still rate limited after 30 waits; rerun later (finished packs are cached)")


def defined_names(body: str) -> dict[str, tuple[str, str]]:
    """For each "Long name (ABC)" or "ABC (Long name)" the document defines: the norm of "ABC", of "Long name" and of both written together
    -> (key, name) of the one entity they become, named "Long name (ABC)" so either form finds it. No other names
    are merged."""
    out = {}
    for short, long in abbreviations(body).items():
        key = norm(long)
        for k in (norm(short), key, norm(f"{long} {short}")):
            out.setdefault(k, (key, f"{long} ({short})"))
    return out


def _entity_id(store: Store, e: dict, defined: dict | None = None) -> int:
    key, name = norm(e["name"]) or e["name"].lower(), e["name"]
    if defined and key in defined:
        key, name = defined[key]
        store.db.execute("UPDATE entities SET name = ? WHERE norm = ?", (name, key))  # an earlier "Long name" too
    store.db.execute("INSERT OR IGNORE INTO entities (name, norm, type) VALUES (?, ?, ?)", (name, key, e["type"]))
    return store.db.execute("SELECT id FROM entities WHERE norm = ?", (key,)).fetchone()[0]


def insert_claim(store: Store, doc, c, defined: dict | None = None):
    """Store one Claim of document `doc` (a documents row: id, body_offset); evidence offsets become file offsets.
    defined: the document's defined_names. Also used by research/phase6_load_claims.py (without it), so imported
    claims are stored exactly as extracted ones."""
    cd = c.model_dump()
    store.db.execute(
        "INSERT INTO claims (doc_id, subject_id, relation, object_id, object_text, status, evidence,"
        " evidence_start, evidence_end, grounding_distance, properties, prompt_version, model)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (doc["id"], _entity_id(store, cd["subject"], defined), c.relation, _entity_id(store, cd["object"], defined),
         c.object.normalized or c.object.name, c.status, c.evidence.text,
         doc["body_offset"] + c.evidence.start, doc["body_offset"] + c.evidence.end,  # file offsets
         c.grounding_distance, json.dumps(c.properties), c.prompt_version, c.model))


def run(store: Store, folder: Path, provider: str, model: str, schema: str = "news", workers: int = 4,
        cache_dir=None, progress=None) -> ExtractReport:
    sch = load_schema(schema)
    docs, skipped = _jobs(store, folder, unwrap=not sch.builtin)
    jobs = [(d, p) for d in docs for p in d["packs"]]
    done = [0]

    def one(job):
        d, p = job
        out = _with_429_wait(extract_pack, p, {d["key"]: d["body"]}, {d["key"]: d["meta"]}, sch, provider=provider,
                             model=model, cache_dir=cache_dir)
        done[0] += 1
        if progress:
            progress(done[0], len(jobs))
        return d, out

    with ThreadPoolExecutor(workers) as ex:
        results = list(ex.map(one, jobs))
    tokens = [0, 0]  # new calls only; cached replies cost nothing now
    claims = rejected = failed = 0
    reasons = Counter()
    for d in docs:
        outs = [out for dd, out in results if dd is d]
        defined = defined_names(d["body"])
        store.db.execute("DELETE FROM claims WHERE doc_id = ?", (d["id"],))  # a resumed document is written afresh
        for out in outs:
            failed += out["failed"]
            rejected += len(out["rejected"])
            reasons.update(r["reason"] for r in out["rejected"])
            for c in out["calls"]:
                u = (c["usage"] or {}) if not c["cached"] else {}
                tokens[0] += u.get("prompt_tokens", 0)
                tokens[1] += u.get("completion_tokens", 0)
            for c in out["claims"]:
                insert_claim(store, d, c, defined)
                claims += 1
        if not any(out["failed"] for out in outs):  # a document with a failed pack stays pending; rerun resumes from cache
            store.db.execute("UPDATE documents SET extracted_at = ? WHERE id = ?", (now(), d["id"]))
    store.commit()
    return ExtractReport(documents=len(docs), packs=len(jobs), failed_packs=failed, claims=claims, rejected=rejected,
                         prompt_tokens=tokens[0], completion_tokens=tokens[1],
                         cost_usd=_price(model, *tokens), skipped=skipped, rejections=dict(reasons.most_common()))
