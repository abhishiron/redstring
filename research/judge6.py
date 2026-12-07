"""Phase 5 Part 2 Step 6: independent LLM judge (design docs/phase5_part2_steps67_design.md section 1).

python -m research.judge6 labelfile    40 Re-DocRED claims for human labelling (no gold label, no judge output)
"""
import argparse
import json
import random
from pathlib import Path

OUT = Path("results/judge6")
CLAIMS = Path("results/redocred_test50_wandb_extract-v4_medium_2pass_final.json")
LABEL_SEED, LABEL_N = 6, 40


def label_sample(claims: list[dict]) -> list[int]:
    """Indices into the 506 claims: half gold-matched, half not, drawn by seed, then shuffled together."""
    rng = random.Random(LABEL_SEED)
    yes = [i for i, c in enumerate(claims) if c["correct"]]
    no = [i for i, c in enumerate(claims) if not c["correct"]]
    pick = rng.sample(yes, LABEL_N // 2) + rng.sample(no, LABEL_N // 2)
    rng.shuffle(pick)
    return pick


def cmd_labelfile():
    from redstring.schema import load_schema
    from research.data import load_redocred
    from research.redocred import doc_text, eval_docs
    claims = json.loads(CLAIMS.read_text(encoding="utf-8"))["claims"]
    docs = {d["title"]: d for d in eval_docs(load_redocred("test"))}
    rels = load_schema("redocred").relations
    items = []
    for n, i in enumerate(label_sample(claims), 1):
        c = claims[i]
        ev = c["evidence"]
        items.append({"item": n, "claim_index": i, "document_title": ev["doc_id"],
                      "document_text": doc_text(docs[ev["doc_id"]]),
                      "subject": c["subject"]["name"], "relation": c["relation"],
                      "relation_description": rels[c["relation"]].description, "object": c["object"]["name"],
                      "properties": c["properties"], "evidence_span": ev["text"], "label": None, "note": ""})
    OUT.mkdir(parents=True, exist_ok=True)
    about = ("Label each claim 'correct' or 'incorrect': is the claim (subject, relation as described, object) true "
             "according to the document text? Fill 'label' (and 'note' if useful). No gold label or judge output "
             "is in this file.")
    (OUT / "redocred_label_me.json").write_text(json.dumps({"about": about, "seed": LABEL_SEED, "items": items},
                                                           indent=1, ensure_ascii=False), encoding="utf-8")
    md = [f"# Re-DocRED claims to label ({len(items)})\n", about, ""]
    for x in items:
        md += [f"## {x['item']}. {x['subject']} — {x['relation']} — {x['object']}", "",
               f"- Relation: {x['relation_description']}",
               *([f"- Properties: {x['properties']}"] if x["properties"] else []),
               f"- Evidence span: \"{x['evidence_span']}\"", f"- Document ({x['document_title']}): {x['document_text']}",
               "- Label: ", ""]
    (OUT / "redocred_label_me.md").write_text("\n".join(md), encoding="utf-8")
    print(f"{len(items)} items -> {OUT / 'redocred_label_me.json'} (+ .md)")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("labelfile")
    a = ap.parse_args()
    if a.cmd == "labelfile":
        cmd_labelfile()


if __name__ == "__main__":
    main()
