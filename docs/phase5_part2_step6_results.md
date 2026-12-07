# Phase 5 Part 2, Step 6 results: an LLM judge from another model family

Date 2026-12-07. Design: `docs/phase5_part2_steps67_design.md` section 1 (approved with changes, d0a1a38; amendment
A1, 1d12d45). Code: `research/judge6.py`; scoring code fixed before any validation call (2bddd87). Results:
`results/judge6/`.

**Outcome: the judge is not usable for Phase 7.** Against your 40 human labels, Cohen's κ = **0.328**, 95% CI
**[−0.057, 0.658]**; the gate (κ ≥ 0.60 and CI lower bound ≥ 0.30) is not met. Step 6 closes here.

## 1. Setup and amendment A1

- **Judge:** `google/gemma-4-31b-it` (Google Gemma 4, 31B dense), temperature 0, `max_tokens` 4000, one call per
  Re-DocRED document, every call cached. Prompt `judge6-redocred-v1`, written once before any validation call.
- **Amendment A1 (route change, committed before any score was computed or viewed).** The design pinned the free
  route `google/gemma-4-31b-it:free`. Its shared upstream pool returned 429 for ~3 hours (2 of 27 documents judged)
  while the key's own daily quota stayed 50/50. A1 moved to the paid route of the same model, pinned to one provider
  with OpenRouter routing `{"order": ["open-inference/bf16"], "allow_fallbacks": false}` (OpenInference, the only
  non-quantised bf16 endpoint listed on 2026-12-07), and set a $1 spend cap. The 2 free-route documents were
  re-judged; their free-route outputs are kept in `redocred_judge_free_route.json` and the cache and used in no number.
- **One setup for every number:** all 50 calls were served by OpenInference (`served_by` recorded per call), model
  `google/gemma-4-31b-it`. Spend $0.009 (own count; OpenRouter reports less).
- **Format check** (before validation): 2 Re-DocRED dev documents, free route, every reply parsed. No parse fix was
  needed; no validation reply had an unparsed claim.
- **Your labels** were read verbatim from `results/judge6/redocred_label_me_completed.md` (the blank
  `redocred_label_me.md` is the generated template) into `redocred_labels_human.json`: 31 correct, 9 incorrect,
  5 marked borderline. Neither file was changed.

## 2. Headline: judge vs your 40 labels

| measure | value |
|---|---|
| Cohen's κ (bootstrap over claims, 10,000, seed 0) | **0.328**, 95% CI [-0.057, 0.657] |
| gate κ ≥ 0.60 and CI lower ≥ 0.30 | **not met** |
| raw agreement | 77.5% (31 of 40) |
| you correct / judge correct | 27 |
| you correct / judge incorrect | 4 |
| you incorrect / judge correct | 5 |
| you incorrect / judge incorrect | 4 |
| κ without your 5 borderline items (n = 35) | 0.397 |
| your labels vs Re-DocRED gold (n = 40) | κ 0.35, agreement 67.5% |

The judge says "correct" more often than you (32 vs 31 overall, but on different claims): it accepted 5 of the 9
claims you rejected.

### The 9 disagreements

| # | claim | you | judge | gold | your note |
|---|---|---|---|---|---|
| 3 | 2006 European Athletics Championships -> located_in_the_administrative_territorial_entity -> Gothenburg | incorrect | correct | incorrect | The passage places the championship in Gothenburg, but the supplied relation guidance says to use P276 for events; this is the wrong relation type. |
| 10 | Stavanger -> country -> Norway | correct | incorrect | correct | borderline: Stavanger is linked to the Norwegian national railway context (Norwegian State Railways, Jæren Line, and the proposed route to Oslo); the country is implied rather than stated directly for Stavanger. |
| 14 | Platit AG -> located_in_the_administrative_territorial_entity -> Chicago | incorrect | correct | incorrect | The passage says Platit’s subsidiaries are located in Chicago; it does not say Platit AG itself is located there. Its headquarters are stated to be in Selzach, Switzerland. |
| 19 | Philip Lodewijk Jacob Frederik Sadée -> location -> Belgium | incorrect | correct | incorrect | borderline: The passage says Sadée travelled in Belgium; it does not establish Belgium as the location of the person under this relation. Travel through a place is not enough to support an unqualified location claim. |
| 22 | Philip Lodewijk Jacob Frederik Sadée -> location -> Italy | incorrect | correct | incorrect | borderline: The passage says Sadée travelled in Italy; it does not establish Italy as the location of the person under this relation. Travel through a place is not enough to support an unqualified location claim. |
| 30 | Kamalapur Railway Station -> country -> Bangladesh | correct | incorrect | correct | — |
| 35 | General Post Office -> country -> Bangladesh | correct | incorrect | correct | — |
| 37 | Delaware General Assembly -> legislative_body -> Delaware | incorrect | correct | incorrect | The passage says Delaware General Assembly is the legislature of Delaware. The relation is directed from the governed territory to its legislative body; this claim reverses that direction. |
| 40 | Mehdi Karroubi -> member_of -> Expediency Discernment Council | correct | incorrect | incorrect | — |

### Per-claim results (all 40)

| # | claim | you | judge | gold | borderline | agree |
|---|---|---|---|---|---|---|
| 1 | Jæren Line -> country -> Norway | correct | correct | correct | yes | yes |
| 2 | BCI Group -> country -> Switzerland | correct | correct | correct |  | yes |
| 3 | 2006 European Athletics Championships -> located_in_the_administrative_territorial_entity -> Gothenburg | incorrect | correct | incorrect |  | **no** |
| 4 | Little Mahantango Creek -> located_in_the_administrative_territorial_entity -> Pennsylvania | correct | correct | correct |  | yes |
| 5 | Scala Santa -> located_in_the_administrative_territorial_entity -> San Giovanni Laterano | incorrect | incorrect | correct |  | yes |
| 6 | Pettigrew State Park -> located_in_the_administrative_territorial_entity -> North Carolina | correct | correct | correct |  | yes |
| 7 | Delphine "Delphi" Greenlaw -> part_of_the_series -> Shortland Street | correct | correct | incorrect |  | yes |
| 8 | Ernst Anton Nicolai -> employer -> University of Jena | correct | correct | correct |  | yes |
| 9 | Cornelis or Cornelius Ketel -> date_of_death -> 8 August 1616 | correct | correct | incorrect |  | yes |
| 10 | Stavanger -> country -> Norway | correct | incorrect | correct | yes | **no** |
| 11 | Celtic Football Club -> member_of -> Scottish Premier League | correct | correct | incorrect |  | yes |
| 12 | Film City -> located_in_the_administrative_territorial_entity -> Mumbai | correct | correct | correct |  | yes |
| 13 | Celtic Football Club -> member_of -> Scottish Professional Football League | correct | correct | incorrect |  | yes |
| 14 | Platit AG -> located_in_the_administrative_territorial_entity -> Chicago | incorrect | correct | incorrect |  | **no** |
| 15 | Ernst Anton Nicolai -> influenced_by -> Gottfried Leibniz | correct | correct | incorrect |  | yes |
| 16 | Game -> has_part_s -> rule book | correct | correct | incorrect |  | yes |
| 17 | Appenzell -> instance_of -> statistic town | correct | correct | incorrect |  | yes |
| 18 | Delaware General Assembly -> location -> Legislative Hall | correct | correct | incorrect |  | yes |
| 19 | Philip Lodewijk Jacob Frederik Sadée -> location -> Belgium | incorrect | correct | incorrect | yes | **no** |
| 20 | Golden Girls -> cast_member -> Joseph Whipp | correct | correct | correct |  | yes |
| 21 | Laurence Massillon Keitt -> date_of_birth -> October 4, 1824 | correct | correct | correct |  | yes |
| 22 | Philip Lodewijk Jacob Frederik Sadée -> location -> Italy | incorrect | correct | incorrect | yes | **no** |
| 23 | What a Time to Be Alive -> record_label -> OVO Sound | correct | correct | correct |  | yes |
| 24 | Pettigrew State Park -> contains_the_administrative_territorial_entity -> Somerset Place | incorrect | incorrect | incorrect |  | yes |
| 25 | Bone Machine -> member_of -> Best Albums of the 1990s | incorrect | incorrect | incorrect |  | yes |
| 26 | Orange Business Services India -> located_in_the_administrative_territorial_entity -> India | correct | correct | correct |  | yes |
| 27 | Gurgaon -> country -> India | correct | correct | correct |  | yes |
| 28 | Army Air Corps -> inception -> 1957 | correct | correct | correct |  | yes |
| 29 | Perdono -> publication_date -> May 26, 2001 | correct | correct | correct |  | yes |
| 30 | Kamalapur Railway Station -> country -> Bangladesh | correct | incorrect | correct |  | **no** |
| 31 | Game -> creator -> Reinhold Wittig | correct | correct | correct |  | yes |
| 32 | Bloomberg L.P. -> product_or_material_produced -> Bloomberg Professional Service | correct | correct | incorrect |  | yes |
| 33 | Shortland Street -> cast_member -> Emmeline Hawthorne | correct | correct | correct |  | yes |
| 34 | Joseph Alexander Cooper -> location -> Kansas | correct | correct | incorrect |  | yes |
| 35 | General Post Office -> country -> Bangladesh | correct | incorrect | correct |  | **no** |
| 36 | Wedding Dance -> location -> England | incorrect | incorrect | incorrect | yes | yes |
| 37 | Delaware General Assembly -> legislative_body -> Delaware | incorrect | correct | incorrect |  | **no** |
| 38 | Bone Machine -> record_label -> Island Records | correct | correct | correct |  | yes |
| 39 | Andrea Lilio -> instance_of -> painter | correct | correct | incorrect |  | yes |
| 40 | Mehdi Karroubi -> member_of -> Expediency Discernment Council | correct | incorrect | incorrect |  | **no** |

## 3. Secondary: judge vs Re-DocRED gold (all 50 documents, 506 claims)

| measure | value |
|---|---|
| Cohen's κ (bootstrap over documents) | 0.098, 95% CI [0.006, 0.194] |
| raw agreement | 55.7% |
| gold correct / judge correct | 231 |
| gold correct / judge incorrect | 29 |
| gold incorrect / judge correct | 195 |
| gold incorrect / judge incorrect | 51 |

### Gold-gap review (20 of the 224 disagreements, `random.Random(0)`)

Reviewer: Claude (self-labelled, not gold). "Gold gap": the document supports the claim under the relation
definition and the gold misses it. Disclosed beside the gold κ; it does not change that number.

**8 gold gaps, 8 judge errors, 4 unclear**
(gold gaps 40%, Wilson 95% CI ≈ 22–61%). All 8 gold gaps are claims the judge accepted and gold missed. Of the 8
judge errors, 2 are rejections of claims the document clearly implies (country of a Dhaka building, of an Iranian
council: #11, #14) and 6 are acceptances against the relation definition or the entity (#3, 9, 10, 16, 18, 19). Part of the low gold κ is gold
incompleteness, but not most of it.

| n | claim | judge | gold | verdict | reason |
|---|---|---|---|---|---|
| 1 | Bangladesh Bank Building -> located_in_the_administrative_territorial_entity -> Motijheel | correct | incorrect | gold gap | Motijheel is a thana (administrative division); 'Bangladesh Bank Building [is] in this area' = Motijheel. |
| 2 | Platit AG -> founder -> Blösch group | correct | incorrect | gold gap | 'Platit was founded by the Blösch group in 1992.' |
| 3 | Gun Wharf -> located_in_the_administrative_territorial_entity -> Woolwich Dockyard | correct | incorrect | judge error | Woolwich Dockyard is a site, not an administrative entity; the definition says use P276 (location). |
| 4 | Boulevard des Italiens -> part_of -> grands boulevards | correct | incorrect | gold gap | The chain of grands boulevards 'also includes ... Boulevard des Italiens'. |
| 5 | Game -> has_part_s -> 281 dice | correct | incorrect | unclear | The Game contains 281 dice; '281 dice' as an entity is a quantity mention, not an item. |
| 6 | Dante Alighieri Society -> located_in_the_administrative_territorial_entity -> Italy | incorrect | correct | unclear | Gold correct, judge incorrect: 'formed in Italy' and present in 60+ countries; current location not stated. |
| 7 | Galusha Grow -> position_held -> United States House of Representatives | correct | incorrect | unclear | Grow was a Representative, but the object is the body, not the position (member of the House). |
| 8 | London Calling -> genre -> hard rock | correct | incorrect | gold gap | 'incorporates a range of styles, including ... hard rock'. |
| 9 | Platit AG -> located_in_the_administrative_territorial_entity -> Roskilde | correct | incorrect | judge error | Subsidiaries are in Roskilde, not Platit AG (headquarters Selzach). |
| 10 | Distant Earth -> publisher -> Kontor Records | correct | incorrect | judge error | Kontor Records released the album: record_label (in the schema), not publisher. |
| 11 | General Post Office -> country -> Bangladesh | incorrect | correct | judge error | Gold correct, judge incorrect: GPO is the zero point of Dhaka, Dhaka, Bangladesh; country clearly implied. |
| 12 | Legend of Zelda: The Minish Cap -> part_of_the_series -> Legend of Zelda series | correct | incorrect | gold gap | 'the twelfth entry in The Legend of Zelda series'. |
| 13 | London Calling -> genre -> pop | correct | incorrect | gold gap | 'including ... pop'. |
| 14 | Expediency Discernment Council -> country -> Iran | incorrect | correct | judge error | Gold correct, judge incorrect: Council appointed by Iran's Supreme Leader; country clearly implied. |
| 15 | Andrea Lilio -> creator -> Archangel Michael driving fallen angels from Heaven | correct | incorrect | gold gap | 'he painted The Archangel Michael driving fallen angels from Heaven'. |
| 16 | Philip Lodewijk Jacob Frederik Sadée -> location -> Rotterdam | correct | incorrect | judge error | Exhibiting in Rotterdam is not the location (P276) of a person; P276 is for objects, structures, events. |
| 17 | Preston Brooks -> position_held -> United States House of Representatives | correct | incorrect | unclear | Same as 7: Representative Preston Brooks; object is the body, not the position. |
| 18 | Microserfs -> publisher -> Wired magazine | correct | incorrect | judge error | The novel was published by HarperCollins; Wired ran the earlier short story. |
| 19 | Delphine "Delphi" Greenlaw -> participant_in -> high profile storyline | correct | incorrect | judge error | 'a hugely high profile storyline' is not an event entity. |
| 20 | Woolwich Warren -> owned_by -> Board of Ordnance | correct | incorrect | gold gap | The Board of Ordnance 'purchased the Warren'. |

## 4. Observed pattern (untested explanation, not a fix)

All 5 claims the judge accepted and you rejected are claims whose facts are roughly true in the world of the
document but fail the relation as written. By your notes, 4 turn on the relation definition: wrong relation type
(#3, an event's place under the administrative-entity relation), reversed direction (#37), travel read as
location (#19, #22); 1 on the wrong entity (#14, a subsidiary's city given for the parent). The same shape shows in
the gold-gap review (judge errors 3, 9, 10, 16, 18, 19). **The judge seems to judge factual truth rather than the
relation definition.** This is an explanation of 5 + 5 cases, not tested (no prompt variant was run), and no fix is
proposed: changing the prompt after seeing these results would need a new validation set.

## 5. Not run, by decision

- **Northstar rubric agreement** (primary check vs the Claude grader) and the **secondary sets** (Step 1 sentence
  tags, Step 2 conflict flags with D1–D7): not run. Their prompts and scoring code were not yet written when the
  headline was seen, so writing them now would be after seeing the result; and no decision depends on them,
  because the Re-DocRED gate alone already decides "not usable for Phase 7". The Step 1 self-labels were not
  transcribed to `step1_labels.json`.

## 6. Consequence

No validated LLM judge exists for Phase 7. Steps 1–3 stay closed as decided; this result does not reopen them.
