"""Re-DocRED: document text for extraction, and precision/recall/F1 of predicted triples against the human labels.

Matching: a predicted entity name (or alias) matches a gold entity if it equals one of that entity's mention names
after normalisation (case, punctuation, spacing, leading 'the'). A triple is correct when subject and object match
the gold head and tail and the relation id is exactly the gold one (direction matters). Duplicates are removed per
(document, head, relation, tail), as in the official script."""
import random
import re
from collections import Counter

from redstring.claims import Claim
from redstring.schema import Schema


EVAL_N, EVAL_SEED = 50, 0


def eval_docs(test_docs: list[dict], n: int = EVAL_N, seed: int = EVAL_SEED) -> list[dict]:
    """The fixed Re-DocRED evaluation set: n test documents drawn by seed, in file order."""
    return [test_docs[i] for i in sorted(random.Random(seed).sample(range(len(test_docs)), n))]


def doc_text(doc: dict) -> str:
    """Re-DocRED tokens joined with single spaces: the text the extractor reads and quotes from."""
    return " ".join(" ".join(sent) for sent in doc["sents"])


def norm_name(name: str) -> str:
    s = re.sub(r"[^\w\s]", " ", name.casefold())
    s = re.sub(r"\s+", " ", s).strip()
    return re.sub(r"^the ", "", s)


def triples_from_claims(claims: list[Claim], schema: Schema) -> list[dict]:
    """Claims (evidence.doc_id = Re-DocRED title) to scorer input; relation keys mapped to their P-ids."""
    return [{"title": c.evidence.doc_id, "h": c.subject.names(), "r": schema.relations[c.relation].id,
             "t": c.object.names()} for c in claims if c.relation in schema.relations]


def _prf(tp: int, n_pred: int, n_gold: int) -> dict:
    p = tp / n_pred if n_pred else 0.0
    r = tp / n_gold if n_gold else 0.0
    return {"tp": tp, "pred": n_pred, "gold": n_gold, "precision": p, "recall": r,
            "f1": 2 * p * r / (p + r) if p + r else 0.0}


def gold_set(docs: list[dict], evidence_only: bool = False) -> set[tuple]:
    """(title, P-id, h, t) of every label; evidence_only: only labels with at least one evidence sentence."""
    return {(d["title"], lab["r"], lab["h"], lab["t"]) for d in docs for lab in d["labels"]
            if lab["evidence"] or not evidence_only}


def resolve(docs: list[dict], preds: list[dict]) -> list[tuple | None]:
    """Each prediction as (title, P-id, h, t): h/t are gold entity indices when the names match one (preferring a
    pair that makes the triple correct), else the normalised names. None for documents outside the scored set."""
    by_title = {d["title"]: d for d in docs}
    lookup = {t: [{norm_name(m["name"]) for m in v} for v in d["vertexSet"]] for t, d in by_title.items()}
    gold = gold_set(docs)

    def candidates(title: str, names: list[str]) -> list[int]:
        keys = {norm_name(n) for n in names}
        return [i for i, ms in enumerate(lookup.get(title, [])) if ms & keys]

    out = []
    for p in preds:
        if p["title"] not in by_title:
            out.append(None)  # only documents in the scored set count
            continue
        hc, tc = candidates(p["title"], p["h"]), candidates(p["title"], p["t"])
        pairs = [(h, t) for h in hc for t in tc if (p["title"], p["r"], h, t) in gold]
        if pairs:
            h, t = pairs[0]
        elif hc and tc:
            h, t = hc[0], tc[0]
        else:  # an entity matches no gold entity: a wrong triple, kept distinct by its names
            h, t = norm_name(p["h"][0]), norm_name(p["t"][0])
        out.append((p["title"], p["r"], h, t))
    return out


def score(docs: list[dict], preds: list[dict], evidence_only: bool = False) -> dict:
    """preds: {'title', 'h': [names], 'r': P-id, 't': [names]}. Relation scores overall (micro), macro over gold
    relations, per relation; entity scores from the names used in predictions.
    evidence_only: gold is the labels with evidence sentences; a prediction matching a label without evidence is
    left out (neither right nor wrong), every other prediction counts as before."""
    by_title = {d["title"]: d for d in docs}
    lookup = {t: [{norm_name(m["name"]) for m in v} for v in d["vertexSet"]] for t, d in by_title.items()}
    gold = gold_set(docs, evidence_only)
    resolved = {k for k in resolve(docs, preds) if k is not None} - (gold_set(docs) - gold)
    ent_pred, ent_hit = set(), set()
    for p in preds:
        if p["title"] not in by_title:
            continue
        for names in (p["h"], p["t"]):
            keys = {norm_name(n) for n in names}
            ent_pred.add((p["title"], norm_name(names[0])))
            ent_hit.update((p["title"], i) for i, ms in enumerate(lookup[p["title"]]) if ms & keys)

    tp = resolved & gold
    rels = sorted({g[1] for g in gold} | {r[1] for r in resolved}, key=lambda r: int(r[1:]) if r[1:].isdigit() else 0)
    n_pred, n_gold, n_tp = (Counter(x[1] for x in s) for s in (resolved, gold, tp))
    per_rel = {r: _prf(n_tp[r], n_pred[r], n_gold[r]) for r in rels}
    gold_rels = [r for r in rels if n_gold[r]]
    n_ent_gold = sum(len(v) for v in lookup.values())
    ent_matched_pred = sum(1 for title, n in ent_pred if any(n in ms for ms in lookup[title]))
    return {
        "relations": _prf(len(tp), len(resolved), len(gold)),
        "macro_f1": sum(per_rel[r]["f1"] for r in gold_rels) / len(gold_rels) if gold_rels else 0.0,
        "per_relation": per_rel,
        "entities": {"precision": ent_matched_pred / len(ent_pred) if ent_pred else 0.0,
                     "recall": len(ent_hit) / n_ent_gold if n_ent_gold else 0.0,
                     "pred": len(ent_pred), "gold": n_ent_gold},
    }
