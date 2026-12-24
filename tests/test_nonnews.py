"""research.nonnews: the v0.5.0 non-news question checker and the quote rule (no index, no search, no model)."""
import copy

import pytest

from research.nonnews import GROUPS, check, extracted_text, reached, require_corpus

TEXT = {"a.md": "---\ntitle: A\n---\nSection 4.2.1 requires a nightly backup\nof every database.\n",
        "b.txt": "The retention period is 90 days for logs.\n"}


@pytest.fixture
def corpus(tmp_path):
    for name, text in TEXT.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    return tmp_path


def good() -> list[dict]:
    out, n = [], 0
    for group, k in GROUPS:
        for j in range(k):
            n += 1
            q = {"id": f"N{n:02d}", "group": group, "question": f"question {n}?", "answer": "Yes", "accepted": [],
                 "gold": [{"file": "a.md", "quote": "requires a nightly backup of every database"}]}
            if group == "named_document":
                q["by_file_name_only"] = j < 1
            if group == "unanswerable":
                q["gold"], q["answer"] = [], "Insufficient information."
            out.append(q)
    return out


def test_a_good_file_passes_and_front_matter_is_not_text(corpus):
    assert check(good(), corpus) == []
    assert extracted_text(corpus / "a.md").startswith("Section 4.2.1")


@pytest.mark.parametrize("break_it, expect", [
    (lambda qs: qs.pop(), "11 questions"),
    (lambda qs: qs[0].update(group="paraphrase"), "expected id N01 in group exact_term"),
    (lambda qs: qs[0]["gold"][0].update(quote="requires a weekly backup"), "quote not found"),
    (lambda qs: qs[0]["gold"][0].update(quote=" ".join(["word"] * 21)), "21 words"),
    (lambda qs: qs[0]["gold"][0].update(file="missing.md"), "no file 'missing.md'"),
    (lambda qs: qs[0]["gold"][0].update(file="../a.md"), "no file '../a.md'"),
    (lambda qs: qs[0]["gold"].append({"file": "b.txt", "quote": "The retention period is 90 days"}),
     "2 gold entries, expected 1"),
    (lambda qs: qs[11]["gold"].append({"file": "a.md", "quote": "x"}), "has no gold"),
    (lambda qs: qs[11].update(answer="Yes"), "Insufficient information"),
    (lambda qs: qs[1].update(answer="Insufficient information."), "cannot have"),
    (lambda qs: qs[10].update(by_file_name_only=True), "2 named-document questions"),
    (lambda qs: qs[3].update(question=" "), "empty question"),
    (lambda qs: qs[3].update(accepted="Yes"), "accepted must be a list"),
])
def test_each_problem_is_reported(corpus, break_it, expect):
    qs = copy.deepcopy(good())
    break_it(qs)
    errs = check(qs, corpus)
    assert any(expect in e for e in errs), errs


def test_whitespace_runs_collapse_and_case_matters_only_in_the_checker(corpus):
    qs = good()
    qs[0]["gold"][0]["quote"] = "nightly   backup\n of every"  # spans the file's line break
    assert check(qs, corpus) == []
    qs[0]["gold"][0]["quote"] = "NIGHTLY backup"
    assert any("quote not found" in e for e in check(qs, corpus))


def test_groups_are_the_12_question_set():
    assert GROUPS == [("exact_term", 4), ("paraphrase", 5), ("named_document", 2), ("unanswerable", 1)]
    assert [q["id"] for q in good()] == [f"N{n:02d}" for n in range(1, 13)]


def test_reached_is_the_quote_in_a_passage_sent():
    q = good()[0]
    assert reached(q, ["x requires a NIGHTLY backup\nof every database y"]) and not reached(q, ["90 days"])
    assert reached({"gold": []}, ["anything"]) is None


def test_require_corpus_names_the_problem_and_ignores_file_names(tmp_path):
    import hashlib
    src = tmp_path / "SOURCES.csv"
    src.write_text("file,sha256\n(withheld),%s\n" % hashlib.sha256(b"x").hexdigest(), encoding="utf-8")
    with pytest.raises(SystemExit, match="1 of 1 files missing or changed .* not in the repository"):
        require_corpus(tmp_path / "corpus", src)
    (tmp_path / "corpus").mkdir()
    (tmp_path / "corpus" / "any-name.txt").write_bytes(b"x")
    require_corpus(tmp_path / "corpus", src)
