"""Lexical citation check (research/citecheck.py) and the Northstar harness's Round 2 parsing: no network."""
from research.citecheck import check_answer, corpus_names, key_items, spearman
from research.northstar import RAW_R2, gold_in_context, load_questions, parse_raw, part_files

PARTS = ["[1] a.md lines 1-3 | decision log | 2026-02-06 | Feb\nPoll every 60 seconds. Owner: Omar.",
         "[2] b.md lines 1-2 | metrics | 2026-05-05 | May\nStatus coverage: 74%. Stale rate: 18%.",
         "[3] c.md lines 4-6 | review | 2026-08-11 | Aug\nStatus coverage 82%. Stale rate fell to 12%."]


def test_supported_unsupported_and_recite():
    r = check_answer("Omar chose 60-second polling [1]. Coverage was 74% [1].", PARTS)
    s1, s2 = r["sentences"]
    assert s1["status"] == "supported"
    assert s2["status"] == "unsupported" and s2["missing"] == ["number:74"] and s2["recite"] == [2]


def test_derived_numbers_are_not_flagged():
    r = check_answer("Coverage rose from 74% to 82%, +8 percentage points or 10.8% (0.108) relative [2][3]. "
                     "Stale rate fell 6 pp, about 33% [2][3].", PARTS)
    assert [s["status"] for s in r["sentences"]] == ["supported", "supported"]
    assert set(r["sentences"][0]["derived"]) == {"8", "10.8", "0.108"}


def test_citation_at_paragraph_end_covers_the_paragraph():
    r = check_answer("It is owned by Omar. The interval is 60 seconds [1].\nAnother line without citations.", PARTS)
    assert [s["status"] for s in r["sentences"]] == ["supported", "supported", "uncited"]
    assert r["sentences"][0]["inherited"] is True


def test_weak_citation_and_header_date():
    r = check_answer("The February 6 log set 60 seconds [1][2].", PARTS)
    s = r["sentences"][0]
    assert s["status"] == "supported" and s["weak"] == [2]


def test_key_items_skip_sentence_start_words_and_lowercase_may():
    items = key_items("Customer SMS may proceed in May with Harborline.", names={"harborline"})
    assert items["names"] == ["sms", "may", "harborline"]


def test_corpus_names_excludes_common_nouns():
    assert corpus_names(["We met Harborline. The plan by Product was fine. The product works."]) == {"harborline"}


def test_spearman():
    assert abs(spearman([1, 2, 3], [3, 2, 1]) + 1) < 1e-9
    assert abs(spearman([1, 1, 2], [1, 2, 3]) - 0.866) < 1e-3  # ties get average ranks


def test_round2_raw_outputs_parse_and_match_the_questions():
    qs = {q["id"]: q for q in load_questions()}
    assert len(qs) == 26 and sorted(q["round"] for q in qs.values()).count(1) == 11
    for i in range(12, 27):
        r = parse_raw(RAW_R2 / f"t{i}.txt")
        assert r["question"] == qs[i]["question"]
        assert r["answer"] and "Sources:" not in r["answer"] and "ΓÇ" not in r["answer"]
        files = part_files(r["context"])
        assert gold_in_context(qs[i]["gold_files"], files) == qs[i]["observed"]["gold_evidence_in_context"]
