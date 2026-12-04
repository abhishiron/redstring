"""Scorer on 3 real Re-DocRED dev documents (tests/fixtures, MIT licence) with hand-made predictions."""
import json
from pathlib import Path

import pytest

from redstring.claims import Claim, Entity
from redstring.grounding import evidence_at
from redstring.redocred import doc_text, norm_name, score, triples_from_claims
from redstring.schema import load_schema

DOCS = json.loads((Path(__file__).parent / "fixtures" / "redocred_dev_sample.json").read_text(encoding="utf-8"))
STEEL, SNOOPY = "Anthony Steel (actor)", "Snoopy and His Friends"


def p(title, h, r, t):
    return {"title": title, "h": h if isinstance(h, list) else [h], "r": r, "t": t if isinstance(t, list) else [t]}


PREDS = [
    p(STEEL, "Anthony Maitland Steel", "P569", "21 May 1920"),  # correct
    p(STEEL, "Steel", "P570", "21 March 2001"),  # correct via another mention of the same entity
    p(STEEL, "steel", "P27", "English"),  # correct; case and the alias "English" for entity {British, English}
    p(STEEL, "Wooden Horse", "P577", "1950"),  # correct; leading "The" ignored
    p(STEEL, "The Wooden Horse", "P57", "Anthony Maitland Steel"),  # wrong relation
    p(STEEL, "Steel", "P569", "21 May 1920"),  # duplicate of the first: counted once
    p(STEEL, "Anthony Steel", "P106", "actor"),  # entities not in the gold set: wrong
    p(SNOOPY, 'Snoopy vs. the Red Baron', "P175", "The Royal Guardsmen"),  # correct
    p(SNOOPY, "The Royal Guardsmen", "P175", "Snoopy vs. the Red Baron"),  # reversed direction: wrong
    p("Not In The Set", "a", "P17", "b"),  # documents outside the scored set are ignored
]


def test_relation_scores():
    s = score(DOCS, PREDS)
    n_gold = len({(d["title"], x["r"], x["h"], x["t"]) for d in DOCS for x in d["labels"]})
    rel = s["relations"]
    assert (rel["tp"], rel["pred"], rel["gold"]) == (5, 8, n_gold)
    assert rel["precision"] == pytest.approx(5 / 8) and rel["recall"] == pytest.approx(5 / n_gold)
    assert rel["f1"] == pytest.approx(2 * (5 / 8) * (5 / n_gold) / (5 / 8 + 5 / n_gold))
    p175 = s["per_relation"]["P175"]
    assert (p175["tp"], p175["pred"], p175["precision"]) == (1, 2, 0.5)
    assert s["per_relation"]["P57"]["tp"] == 0 and s["per_relation"]["P57"]["gold"] == 0
    assert s["per_relation"]["P569"] == {"tp": 1, "pred": 1, "gold": 1, "precision": 1.0, "recall": 1.0, "f1": 1.0}


def test_evidence_backed_scores_drop_labels_without_evidence():
    gold = {(d["title"], x["r"], x["h"], x["t"]): bool(x["evidence"]) for d in DOCS for x in d["labels"]}
    perfect = [p(d["title"], d["vertexSet"][x["h"]][0]["name"], x["r"], d["vertexSet"][x["t"]][0]["name"])
               for d in DOCS for x in d["labels"]]
    rel = score(DOCS, perfect, evidence_only=True)["relations"]
    # predictions of evidence-less labels are left out, not counted wrong
    assert rel["gold"] == rel["pred"] == rel["tp"] == sum(gold.values()) < len(gold)
    wrong = score(DOCS, perfect + [p(STEEL, "Anthony Steel", "P106", "actor")], evidence_only=True)["relations"]
    assert wrong["pred"] == rel["pred"] + 1


def test_entity_scores():
    e = score(DOCS, PREDS)["entities"]
    assert e["gold"] == sum(len(d["vertexSet"]) for d in DOCS) == 44
    # 11 distinct predicted names; "anthony steel" and "actor" match nothing
    assert e["pred"] == 11 and e["precision"] == pytest.approx(9 / 11)
    assert e["recall"] == pytest.approx(8 / 44)  # Steel doc entities 0,1,2,3,5,6; Snoopy doc 3,4


def test_empty_and_perfect_predictions():
    assert score(DOCS, [])["relations"]["f1"] == 0.0
    perfect = [p(d["title"], d["vertexSet"][x["h"]][0]["name"], x["r"], d["vertexSet"][x["t"]][0]["name"])
               for d in DOCS for x in d["labels"]]
    s = score(DOCS, perfect)
    assert s["relations"]["precision"] == s["relations"]["recall"] == 1.0 and s["macro_f1"] == 1.0


def test_claims_map_to_p_ids_through_the_schema():
    schema, d = load_schema("redocred"), next(x for x in DOCS if x["title"] == STEEL)
    text = doc_text(d)
    c = Claim(subject=Entity(name="Anthony Maitland Steel", type="person"), relation="date_of_birth",
              object=Entity(name="21 May 1920", type="date"),
              evidence=evidence_at(STEEL, text, text.index("Anthony Maitland Steel"), text.index("1920") + 4),
              confidence=0.9, prompt_version="v", model="m")
    triples = triples_from_claims([c], schema)
    assert triples == [p(STEEL, "Anthony Maitland Steel", "P569", "21 May 1920")]
    assert score(DOCS, triples)["relations"]["tp"] == 1


def test_norm_name():
    assert norm_name("The  Royal Guardsmen") == "royal guardsmen" == norm_name("royal guardsmen.")
    assert norm_name("Snoopy 's Christmas") == norm_name("Snoopy's Christmas".replace("'", " '"))
