# Phase 2 results: extraction quality and coverage (2026-12-04)

All runs: W&B Inference, `openai/gpt-oss-120b`, temperature 0, `reasoning_effort=medium`, prompt `extract-v4`
unless stated. Prices: $0.15 in / $0.60 out per 1M tokens. Design: `docs/phase2_extraction_design.md`.

## 1. Re-DocRED

End to end: the model reads the whole Wikipedia introduction and must find the entities itself; no gold entities
or mention markers are given. Scoring: micro P/R/F1 over unique (document, head, relation, tail) triples, names
matched to the gold entity set (design doc section 8). "Evidence-backed" keeps only gold labels with at least one
evidence sentence (38–45% of labels); predictions matching an evidence-less label are left out.

### Tuning on dev (50 dev documents, seed 0; the 50 test documents untouched until the final run)

All three rounds use the extract-v4 grounding: one entity in the evidence sentence, the other anywhere in the
document, spaces around punctuation ignored when matching.

| Round | Setting | P | R | F1 | Evidence-backed P / R / F1 | Unique triples / doc | Cost | Tokens / doc |
|---|---|---|---|---|---|---|---|---|
| r1 | single pass, 9 relation hints (publisher, record_label, member_of, position_held, owned_by, location, cast_member, author, notable_work) | 0.467 | 0.067 | 0.116 | 0.326 / 0.095 / 0.147 | 4.6 | $0.062 | 2,848 |
| r2 | r1 + two-pass (entity list, then exhaustive extraction) | 0.377 | 0.087 | 0.141 | 0.238 / 0.116 / 0.156 | 7.4 | $0.156 | 6,454 |
| r3 | r2 + 8 hints (country, country_of_citizenship, located_in / contains, part_of / has_part, participant / participant_in) and type examples | 0.463 | 0.132 | **0.205** | 0.332 / 0.197 / **0.247** | 9.2 | $0.171 | 7,106 |

Dev gold: 1,608 labels, 620 evidence-backed. r2 showed `country` (P17, 238 gold) was never predicted and inverse
labels were never right; r3 targeted those.

### Test (50 fixed test documents, run once with r3)

| Run | P | R | F1 | Evidence-backed P / R / F1 | Cost | Tokens / doc |
|---|---|---|---|---|---|---|
| extract-v3 (previous) | 0.494 | 0.052 | 0.094 | — | $0.063 | 2,730 |
| **extract-v4, two-pass, r3 hints** | **0.515** | **0.154** | **0.237** | **0.405 / 0.220 / 0.285** | **$0.165** | **6,843** |

Test gold: 1,667 labels, 744 evidence-backed. 0 failed documents. Recall by gold evidence: one sentence 28.6%,
several sentences 15.4%, no evidence 10.0%. Macro F1 0.168.

Top relations by gold count on test:

| Relation | Gold | Pred | P | R | F1 |
|---|---|---|---|---|---|
| P131 located_in_admin_entity | 424 | 88 | 0.58 | 0.12 | 0.20 |
| P17 country | 324 | 65 | 0.88 | 0.18 | 0.29 |
| P27 country_of_citizenship | 72 | 11 | 1.00 | 0.15 | 0.27 |
| P150 contains_admin_entity | 59 | 6 | 0.00 | 0.00 | 0.00 |
| P527 has_part | 40 | 13 | 0.00 | 0.00 | 0.00 |
| P800 notable_work | 40 | 1 | 0.00 | 0.00 | 0.00 |
| P264 record_label | 38 | 11 | 1.00 | 0.29 | 0.45 |
| P361 part_of | 35 | 28 | 0.29 | 0.23 | 0.25 |
| P577 publication_date | 29 | 9 | 1.00 | 0.31 | 0.47 |
| P1001 applies_to_jurisdiction | 28 | 0 | 0.00 | 0.00 | 0.00 |

Caveat: the hints were chosen from dev errors, and several (country, inverse pairs) target Re-DocRED's labelling
conventions. The test run is a single run at temperature 0, which is not bit-for-bit reproducible.

### Published zero-shot results for context

| System | Setting | Re-DocRED test F1 |
|---|---|---|
| GPT-3.5 (Li, Jia & Zheng, arXiv 2311.07314, Table 2) | entities given, relation types not in prompt | 4.68 (P 13.12, R 2.85) |
| same + NLI relation mapping | entities given | 9.74 |
| GPT-3.5 Turbo (Xue et al. 2024, AutoRE, ACL 2024 demos; via GLiDRE Table 4) | entity mentions marked | 6.68 |
| Mistral-Small 24B (Armingaud & Besançon, GLiDRE, arXiv 2508.00757 v2, Table 4) | entity mentions marked | 14.38 |
| Llama 3.3 70B (same table) | entity mentions marked | 15.81 |
| Qwen2.5-72B (same table) | entity mentions marked | 18.00 |
| Mistral-Large 123B (same table) | entity mentions marked | 18.61 |
| **Redstring, gpt-oss-120b, two-pass (this work)** | **no entities given; 9+8 relation hints tuned on dev** | **23.7** |

The settings differ: the published runs get the entities (easier), ours does not but has relation hints tuned on
50 dev documents (a mild advantage). The AutoRE title and venue come from GLiDRE's citation; the paper itself was
not checked.

## 2. News: two-pass on the 5 articles

| Config | Packs | Calls | Returned | Kept | Per article | Correct / borderline / wrong (manual) | Cost | All 609 articles |
|---|---|---|---|---|---|---|---|---|
| single pass (extract-v4) | 8 | 8 | 33 | 29 (88%) | 5.8 | 20 / 9 / 0 of all 29 | $0.009 | ~$1.76 |
| two-pass | 8 | 18 | 78 | 64 (82%) | 12.8 | 12 / 8 / 5 of 25 sampled | $0.044 | ~$8.40 |

Two-pass more than doubles the claims, but about one in five sampled claims is wrong: wrong objects (Jada Pinkett
Smith *stated* Hoda Kotb, the interviewer), numbers not in the sentence (Kentucky "5-0", Alabama "2-0", Ray Davis
"200-yard mark" for 280 yards), spouse as `partnered_with`. Single pass had none wrong. **Two-pass stays off for
news.**

10 two-pass sample claims (manual verdict):

| # | Claim | Verdict |
|---|---|---|
| 1 | Sundar Pichai —ceo_of→ Google (role CEO) | correct |
| 2 | Sundar Pichai —testified_in→ antitrust trial (date Monday) | correct |
| 3 | Brady Cook —has_record→ 11 touchdowns | correct |
| 4 | Mozilla —released→ @Pocket_Recommends@mozilla.social | correct |
| 5 | Will Smith —stated→ Jada Pinkett Smith ("her positive relationship with Zampino allowed their children to grow up together") | correct |
| 6 | Google —has_record→ $26.3 billion (2021) | borderline: a spend, not a record |
| 7 | Brave —accused_of→ Google | borderline: hypothetical ("make when they accuse") |
| 8 | Jada Pinkett Smith —stated→ Hoda Kotb | wrong object |
| 9 | Kentucky —has_record→ 5-0 | wrong: not in the sentence |
| 10 | Will Smith —partnered_with→ Jada Pinkett Smith | wrong relation (marriage) |

News name fixes (single pass, extract-v4): "billionaire Elon Musk" -> Elon Musk; "Mozilla Senior Director of
Content Carolyn O’Hara" -> Carolyn O’Hara with role "Senior Director of Content"; "The DOJ" / "The FTC" -> DOJ / FTC;
"Microsoft’s Bing" -> Bing. The "per The Information" sentence now passes the attribution check, but the model
still marks Nadella's claim `asserted`, not `reported_by_other`.

## 3. Full MultiHop-RAG corpus (609 articles, single pass, extract-v4)

| | |
|---|---|
| Packs | 1,563 (0 failed) |
| Claims kept | 4,081 (6.7 per article; 43 articles with none) |
| Claims rejected | 3,012 (42%) |
| Tokens | 2,676,902 prompt + 2,529,691 completion |
| Cost | $1.92 |

Top rejections: `entity_not_named:object` 561, `speaker_not_in_evidence` 338, `property_not_in_evidence:role` 300
(model-invented roles such as "celebrity"), `object_not_in_document` 282, `no_entity_in_evidence` 235,
`no_attribution_cue` 175. File: `results/phase2_claims_all_wandb_extract-v4.json`.

## 4. Gold-evidence coverage (design doc section 9)

A gold fact is covered when a kept claim from its article has evidence overlapping at least half of the fact (or
lying inside it). All 1,844 dev facts were located in their articles. Null questions have no evidence and are
left out, so the 200 Phase 1 questions give 150 scored questions.

| Question type | Phase 1 questions | Facts | Facts covered | Questions with every fact covered | All dev: facts covered | All dev: questions fully covered |
|---|---|---|---|---|---|---|
| comparison | 50 | 111 | 9.9% | 0.0% | 10.8% (574 facts) | 0.4% (257 q) |
| inference | 50 | 170 | 16.5% | 0.0% | 15.1% (843) | 0.0% (245) |
| temporal | 50 | 125 | 16.0% | 2.0% | 14.1% (427) | 1.7% (175) |
| **all** | **150** | **406** | **14.5%** | **0.7%** | **13.5% (1,844)** | **0.6% (677)** |

Coverage is low: at 6.7 claims per article the claims touch a small share of each article's sentences, and
MultiHop-RAG's evidence facts are often background sentences that fit no relation in the news schema (opinions,
statistics, descriptions). A graph built only from these claims would hold the evidence for under 1% of
questions; Phase 3 retrieval cannot rely on claims alone and must keep the text chunks next to the graph.
File: `results/phase2_coverage_wandb_extract-v4.json`.
