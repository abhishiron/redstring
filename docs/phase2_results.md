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

### Stability: the test run repeated

The same r3 setting run twice more on the 50 test documents, each with an empty cache directory
(`REDSTRING_CACHE`), nothing else changed. 0 failed documents in each run; $0.35 for the two reruns.

| Run | P | R | F1 | Evidence-backed P / R / F1 | Cost |
|---|---|---|---|---|---|
| 1 | 0.515 | 0.154 | 0.237 | 0.405 / 0.220 / 0.285 | $0.165 |
| 2 | 0.529 | 0.152 | 0.236 | 0.411 / 0.211 / 0.279 | $0.164 |
| 3 | 0.541 | 0.156 | 0.242 | 0.421 / 0.216 / 0.286 | $0.185 |
| **Mean (range)** | 0.528 | 0.154 | **0.238 (0.236–0.242)** | 0.412 / 0.216 / **0.283 (0.279–0.286)** | |

Temperature 0 does not give the same output twice, but the score moves by less than one F1 point.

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
| **Redstring, gpt-oss-120b, two-pass (this work)** | **no entities given; 9+8 relation hints tuned on dev** | **23.8 (23.6–24.2, 3 runs)** |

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

## 5. Precision on the full corpus

40 kept claims from the 609-article extraction, allocated to relations in proportion to their counts (largest
remainder; `random.Random(0)` within each relation), graded against the evidence sentence with the 5-article rules:
correct = the sentence states it and the relation fits; borderline = defensible but weak (odd object, stretched
relation, the fact relies on list layout or a property outside the sentence); wrong = not stated or misread.
Grades and notes: `results/phase2_precision40.json`.

| | Count | Rate | 95% CI (Wilson) |
|---|---|---|---|
| Correct | 29 | **72.5%** | 57.2–83.9% |
| Correct or borderline | 39 | 97.5% | 87.1–99.6% |
| Wrong | 1 | 2.5% | 0.4–12.9% |

Main error types:
- **Evidence line lacks one entity** (4 of 11 non-correct): list and deal layouts ("Rentable on Amazon, Vudu,
  YouTube", "$310 at Amazon") where the film or product title sits in the line above. The extract-v4 grounding
  (second entity anywhere in the document) lets these through; they are right only if the layout is read right.
- **Relation stretched** (3): a sale price as `has_record`, a game venue as the team's `located_in`, former
  teammates as `partnered_with` (the one wrong claim).
- **Weak object** (3): a generic noun ("partnership"), a clause ("head overseas", which should also be `planned`),
  a catalogue synopsis as announcement content.
- **Property outside the sentence** (1): a 23-20 result not in the evidence (`result` is not a grounded property).

Weakest relations in the sample (small n): `available_on` (2 correct of 5), `announced` (1 of 3), `partnered_with`
(1 of 2, 1 wrong), `plans` (0 of 1). Strongest: `stated` (6 of 6), `works_for` (4 of 4), `has_record` (3 of 4),
`offers` (3 of 4).

## 6. reported_by_other enforced in code

`extract.mark_reported` (run after extraction, in `build_claims`): if the evidence credits a source ("per X",
"according to X", "reported by X", "X reports") and X is not the claim's subject, an `asserted` claim becomes
`reported_by_other`. Other statuses (planned, denied, ...) are kept as the more specific fact. Tests use the
"per The Information" and "according to the Baltimore Banner" sentences. Applied to the stored 609-article output
without LLM calls (`scripts/phase2_mark_reported.py`):

- **34 of 4,081 claims** changed asserted -> reported_by_other (stated 12, has_record 7, paid 3, works_for 3,
  partnered_with 2, reported 2, others 1 each). reported_by_other claims: 21 -> 55.
- 3 credited claims kept their status (planned 2, denied 1).
- A first version took "First" in "First reported by The Wall Street Journal" as the source; sentence starters are
  now excluded and "reported by X" is its own cue.

## 7. Articles with no kept claims

43 of 609 articles (7%). 23 got an empty reply from the model; 20 had every returned claim rejected. Most are
betting and fantasy explainers or tables, game guides, gift guides and listicles, opinion essays and reviews, and
football and cricket match reports or live blogs. The match reports are a real gap: `competed_against` fits them, yet the model
returned nothing for 5 of them.

**30 of the 43 hold gold evidence for dev questions:** 72 of the 677 dev questions with evidence (81 facts), 18
of them among the 200 Phase 1 questions. The betting explainer "Line Shopping in Sports Betting" alone is cited
by 16 dev questions. These questions cannot be covered by claims at all.

| # | Source | Title | Reason | Dev questions with evidence here |
|---|---|---|---|---|
| 5 | Sporting News | UTSA vs. Marshall odds, props, predictions: Roadrunners lay big spread… | betting odds and props preview; 1 claim returned, rejected (object not a name) | 0 |
| 13 | The Guardian | Manchester United face Galatasaray with high hopes but bad memories | match preview; model returned none | 2 |
| 16 | Polygon | How to choose the best class for you in Baldur’s Gate 3 | game class guide; 8 'stated' claims without a named speaker | 2 |
| 17 | Polygon | The best Warlock subclass, feats, and build in Baldur’s Gate 3 | game build guide; model returned none | 2 |
| 18 | The Independent - Life and Style | A timeline of Will Smith and Jada Pinkett Smith’s relationship amid se… | relationship timeline; 9 malformed items (AttributeError), the rest failed attribution | 3 |
| 20 | The Age | At 37, Alexandra found herself broke, heartbroken and living with her … | personal-finance human-interest story; 1 claim, rejected | 1 |
| 39 | TechCrunch | Amazon’s iRobot purchase sucks up formal competition concerns in EU | EU competition news; 2 claims rejected (amount not in sentence, no entity in evidence) | 4 |
| 45 | The Independent - Life and Style | Travis Kelce says he tried to delete his ‘nonsense’ tweets before they… | celebrity quotes; 5 claims rejected (attribution, entity not in document) | 2 |
| 56 | Sporting News | FanDuel Picks Week 15: Best NFL DFS lineup advice for daily fantasy fo… | fantasy-football lineup advice; model returned none | 2 |
| 60 | Sporting News | Line Shopping in Sports Betting - How to Find the Best Odds | betting explainer; 4 claims with unnamed objects | 16 |
| 64 | The Guardian | West Indies v England: fifth and deciding men’s T20 cricket internatio… | cricket live blog; model returned none | 2 |
| 79 | Sporting News | Michigan sign-stealing scandal winners and losers, from Jim Harbaugh t… | scandal 'winners and losers' list; 6 claims rejected (types, attribution, role) | 2 |
| 107 | TechCrunch | Norway seeks to extend ban on Meta’s consentless tracking ads across t… | regulatory news; 2 claims with clause objects | 1 |
| 123 | Polygon | The best Barbarian builds and skills in Diablo 4 | game build guide; 18 claims rejected (mostly 'stated' without speaker) | 1 |
| 201 | Sporting News | Prop Betting - What is a Prop Bet? | betting explainer; 3 claims with unnamed objects | 5 |
| 206 | The Guardian | England choose survival over oblivion and a chance of summer trip to F… | match report; model returned none | 1 |
| 242 | The Guardian | Ten Hag’s gamble pays off against Chelsea as McTominay steals show / J… | match report; model returned none | 1 |
| 254 | The Independent - Life and Style | Bride defended after asking mother to walk her down the aisle instead … | advice-column story with unnamed people; 7 claims rejected | 0 |
| 270 | FOX News - Lifestyle | Christmas proves that love triumphs over hate — even amid war, sufferi… | opinion essay; 1 claim, rejected | 0 |
| 279 | Polygon | Thanksgiving is Spider-Man’s holiday | pop-culture essay; model returned none | 1 |
| 292 | Polygon | 6 games to play first on your new Nintendo Switch | games listicle; model returned none | 1 |
| 317 | Sporting News | Fantasy Football RB PPR Rankings Week 14: Who to start, best sleepers … | fantasy rankings table; model returned none | 2 |
| 329 | The Verge | Castlevania: Nocturne is a revolutionary epic that does the franchise’… | TV review; model returned none | 1 |
| 343 | CBSSports.com | Prisco's Week 12 NFL picks: Jaguars beat Texans in AFC South battle, S… | weekly picks list; model returned none | 0 |
| 347 | The Guardian | Shayda director Noora Niasari on family violence, Iranian liberation a… | director interview; model returned none | 2 |
| 359 | Sporting News | Point Spread Betting - What is a Point Spread Bet? | betting explainer; model returned none | 3 |
| 365 | TechCrunch | 8 predictions for AI in 2024 | predictions listicle; model returned none | 8 |
| 395 | Sporting News | VAR apology list in Premier League: Updated list of PGMOL apologies fo… | VAR apology list; model returned none | 0 |
| 424 | The Verge | The Verge’s 2023 holiday gift guide for kids | gift guide; model returned none | 0 |
| 453 | Polygon | The best surprise vampires in things you did not expect to see vampire… | listicle; model returned none | 2 |
| 454 | Polygon | The best gifts to level up a home theater | gift guide; model returned none | 0 |
| 478 | Sport Grill | Tottenham’s Unbeaten Run Ends With 4-1 Home Loss to Chelsea | match report; 2 claims rejected (date, entity not in document) | 1 |
| 481 | Essentially Sports | “We Sell More F-150s to NASCAR Fans” – Ford Insider Reveals Insane Mus… | interview quotes; 2 claims rejected (speaker, role) | 0 |
| 496 | TechCrunch | A provocative role for technologists in product innovation | opinion essay; model returned none | 2 |
| 497 | Sporting News | NBA Prop Bets - Best Team and Player Props 2023/24 Season | prop-bet picks; model returned none | 2 |
| 503 | Fortune | Economists, central bankers are rethinking the quantitative easing str… | economics feature; 11 claims with unnamed objects | 0 |
| 544 | Sporting News | NFL DFS picks Week 15: Best sleepers, value players for FanDuel, Draft… | fantasy picks list; model returned none | 2 |
| 546 | The Independent - Sports | Manchester United out of Europe after defeat to Bayern Munich | match report; model returned none | 2 |
| 552 | Sporting News | Fantasy Football TE PPR Rankings Week 14: Who to start, best sleepers … | fantasy rankings table; 31 claims with roles not in the sentence | 0 |
| 553 | Sporting News | Fantasy Football QB Rankings Week 14: Who to start, best sleepers at q… | fantasy rankings table; 7 claims with roles not in the sentence | 0 |
| 554 | Sporting News | Totals Betting - What is an Over/Under Bet? | betting explainer; 8 claims with unnamed subjects | 2 |
| 592 | Polygon | Rogue Trader’s role-playing embraces the brutality and freedom of Warh… | game review; model returned none | 0 |
| 599 | TechCrunch | Consistent policy is key to unlocking the climate tech boom, but the U… | opinion piece; 2 claims rejected (clause, unnamed) | 0 |

## 8. Strict grounding for news: a recorded experiment (no LLM calls)

**Outcome: news stays loose.** Strict grounding dropped 13% of the claims, lowered coverage and did not raise
precision, so `news.yaml` is back to `grounding: loose`; strict stays available as an option, and the distance it
used is now recorded on every claim instead (section 9). The stored corpus output is the loose one (4,081 claims).

Grounding strictness is set per schema in its YAML (`grounding: strict | loose`, `Schema.grounding`):

- **strict** (news): subject and object, by name or alias, both appear in the evidence sentence(s) or the sentence
  just before or after (`subject_not_in_context` / `object_not_in_context`).
- **loose** (Re-DocRED): one entity in the evidence, the other anywhere in the document (extract-v4 rule).

Applied to the stored 609-article output as an experiment (`scripts/phase2_reground.py`; dropped claims move to
`rejected` with `"stage": "reground"`; the result was not kept):

| | Before | After |
|---|---|---|
| Claims kept | 4,081 | **3,553** (528 dropped, 12.9%) |
| Claims per article | 6.70 | **5.83** |
| Articles with no claims | 43 | **55** |
| Fact coverage, Phase 1 questions | 14.5% | **13.8%** |
| Questions with every fact covered, Phase 1 | 0.7% | 0.0% |
| Fact coverage, all dev | 13.5% | 13.1% |

Dropped: subject not in the window 306, object not in the window 222. By relation (dropped / before):
available_on 127 / 475 (27%), has_record 69 / 442 (16%), offers 57 / 366 (16%), works_for 56 / 438 (13%),
stated 53 / 644 (8%), announced 36 / 286 (13%), released 20 / 181 (11%), partnered_with 18 / 187 (10%),
plans 17 / 124 (14%), invested_in 14 / 124 (11%), located_in 13 / 256 (5%), competed_against 11 / 159 (7%),
ceo_of 11 / 63 (17%), acquired 10 / 143 (7%), paid 5 / 36 (14%), accused_of 4 / 26 (15%), reported 3 / 70 (4%),
testified_in 2 / 11, pleaded 1 / 5, sued 1 / 32.

**The 4 "entity missing from the evidence line" claims of the spot check: only 1 is now rejected** (#5, the
"Rentable on Amazon, Vudu, YouTube" line two lines below its film title). In the other 3 (#6, #7 and #21, "$310 at
Amazon") the title is on the line directly above, which is inside the ±1-sentence window, so they pass. Strict
grounding also drops 2 claims graded correct (#13 Kynan Brown's disposals, #40 Shea Ili, where the text says
"Melbourne", not "Melbourne United"). On the 37 sample claims left: 27 correct (73.0%, 95% CI 57.0–84.6%),
9 borderline, 1 wrong. Precision is unchanged within the noise; list lines with the title one line up would need
the evidence sentence itself to name both entities.

Re-DocRED unchanged: rescoring the stored test predictions gives F1 0.237 / 0.236 / 0.242 (mean 0.238), equal to
the stored scores, and none of the 1,477 stored claims is rejected when re-checked under the loose rule.

## 9. grounding_distance on every claim

Every kept claim now records where its entities were found (`Claim.grounding_distance`, computed in code after
grounding, no LLM calls; `scripts/phase2_distance.py` added it to all stored news and Re-DocRED claims):

- **same_sentence**: both entities named in the evidence;
- **adjacent**: one of them only in the sentence just before or after;
- **document**: one of them only elsewhere in the document.

Summary: `results/phase2_grounding_distance.json`.

### News, 609 articles (4,081 claims)

| Distance | Claims | Share |
|---|---|---|
| same_sentence | 2,902 | 71.1% |
| adjacent | 651 | 16.0% |
| document | 528 | 12.9% |

The 528 `document` claims are exactly the ones strict grounding dropped in section 8.

| Relation | Claims | same_sentence | adjacent | document |
|---|---|---|---|---|
| stated | 644 | 85% | 7% | 8% |
| available_on | 475 | 54% | 19% | 27% |
| has_record | 442 | 66% | 18% | 16% |
| works_for | 438 | 77% | 10% | 13% |
| offers | 366 | 55% | 29% | 16% |
| announced | 286 | 64% | 24% | 13% |
| located_in | 256 | 85% | 10% | 5% |
| partnered_with | 187 | 72% | 19% | 10% |
| released | 181 | 78% | 11% | 11% |
| competed_against | 159 | 86% | 8% | 7% |
| acquired | 143 | 70% | 23% | 7% |
| invested_in | 124 | 60% | 29% | 11% |
| plans | 124 | 66% | 20% | 14% |
| reported | 70 | 87% | 9% | 4% |
| ceo_of | 63 | 73% | 10% | 17% |
| paid | 36 | 78% | 8% | 14% |
| sued | 32 | 78% | 19% | 3% |
| accused_of | 26 | 73% | 12% | 15% |
| charged_with | 13 | 92% | 8% | 0% |
| testified_in | 11 | 45% | 36% | 18% |
| pleaded | 5 | 40% | 40% | 20% |

### Re-DocRED test (three runs of the r3 setting)

| Run | Claims | same_sentence | adjacent | document |
|---|---|---|---|---|
| 1 | 506 | 55.7% | 22.1% | 22.1% |
| 2 | 487 | 53.8% | 23.8% | 22.4% |
| 3 | 484 | 52.9% | 23.8% | 23.3% |

Per relation (run 1, top 10 by claims): date_of_birth and date_of_death 100% same_sentence; located_in_admin 76% /
9% / 15%; country 51% / 13% / 36%; part_of 50% / 21% / 29%; cast_member 19% / 58% / 23%; position_held 17% / 61% /
22% (the person is named in the previous sentence and referred to as "he" or "she"); has_part_s 46% / 15% / 38%.

### Precision by distance

News, the graded 40-claim sample (counts are small):

| Distance | n | Correct | Borderline | Wrong | Correct rate |
|---|---|---|---|---|---|
| same_sentence | 29 | 22 | 6 | 1 | 76% |
| adjacent | 8 | 5 | 3 | 0 | 62% |
| document | 3 | 2 | 1 | 0 | 67% |

Re-DocRED test, against the gold labels (unique predicted triples, three runs pooled; a triple takes the distance
of its first claim):

| Distance | Correct / predicted | Precision |
|---|---|---|
| same_sentence | 488 / 791 | 0.617 |
| adjacent | 138 / 337 | 0.409 |
| document | 143 / 328 | 0.436 |

Same-sentence claims are the most reliable in both sets; adjacent and document claims are about 20 points less
precise on Re-DocRED but still carry a third of its correct triples, so they are kept and the distance goes into
the Phase 3 confidence score instead of a hard filter.
