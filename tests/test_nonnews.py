"""research.nonnews: the v0.5.0 non-news question checker and the quote rule (no index, no search, no model)."""
import copy

import pytest

from research.nonnews import GROUPS, check, extracted_text, reached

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
            if group == "two_document":
                q["gold"].append({"file": "b.txt", "quote": "The retention period is 90 days"})
            if group == "named_document":
                q["by_file_name_only"] = j < 2
            if group == "unanswerable":
                q["gold"], q["answer"] = [], "Insufficient information."
            out.append(q)
    return out


def test_a_good_file_passes_and_front_matter_is_not_text(corpus):
    assert check(good(), corpus) == []
    assert extracted_text(corpus / "a.md").startswith("Section 4.2.1")


@pytest.mark.parametrize("break_it, expect", [
    (lambda qs: qs.pop(), "29 questions"),
    (lambda qs: qs[0].update(group="paraphrase"), "expected id N01 in group exact_term"),
    (lambda qs: qs[0]["gold"][0].update(quote="requires a weekly backup"), "quote not found"),
    (lambda qs: qs[0]["gold"][0].update(quote=" ".join(["word"] * 21)), "21 words"),
    (lambda qs: qs[0]["gold"][0].update(file="missing.md"), "no file 'missing.md'"),
    (lambda qs: qs[0]["gold"][0].update(file="../a.md"), "no file '../a.md'"),
    (lambda qs: qs[16]["gold"][1].update(file="a.md"), "two different files"),
    (lambda qs: qs[16]["gold"].pop(), "1 gold entries, expected 2"),
    (lambda qs: qs[26]["gold"].append({"file": "a.md", "quote": "x"}), "has no gold"),
    (lambda qs: qs[26].update(answer="Yes"), "Insufficient information"),
    (lambda qs: qs[1].update(answer="Insufficient information."), "cannot have"),
    (lambda qs: qs[22].update(by_file_name_only=True), "3 named-document questions"),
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


def test_two_document_question_needs_both_quotes_in_context():
    q = good()[16]
    a, b = "x requires a nightly backup of every database y", "the retention period is 90 days for logs"
    assert reached(q, [a, b]) and not reached(q, [a]) and not reached(q, [b])
    assert reached({"gold": []}, [a]) is None
